import hmac
import os
from datetime import datetime, timezone
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from notifications import send_incident_email
from database import init_db, get_db, log_audit, create_incident
from nextcloud_storage import upload_incident

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "replace-this-secret")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "false").lower() == "true",
)

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
DEVICE_API_KEY = os.getenv("DEVICE_API_KEY", "")

EVENTS = {
    "motion_detected": ("Motion detected", "medium"),
    "door_opened": ("Door opened", "high"),
    "window_opened": ("Window opened", "high"),
    "device_offline": ("Device disconnected", "medium"),
    "tamper_detected": ("Possible sensor tampering", "critical"),
}

def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "admin" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

def api_key_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        supplied = request.headers.get("X-Device-Key", "")
        if not DEVICE_API_KEY or not hmac.compare_digest(supplied, DEVICE_API_KEY):
            return jsonify({"error": "Unauthorized device"}), 401
        return view(*args, **kwargs)
    return wrapped

@app.before_request
def ensure_database():
    init_db()

@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "securehome-backend"})

@app.route("/")
def index():
    return redirect(url_for("dashboard" if "admin" in session else "login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if ADMIN_PASSWORD and hmac.compare_digest(username, ADMIN_USERNAME) and hmac.compare_digest(password, ADMIN_PASSWORD):
            session.clear()
            session["admin"] = username
            log_audit("admin_login", f"Administrator {username} logged in")
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    log_audit("admin_logout", f"Administrator {session['admin']} logged out")
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", username=session["admin"])

@app.route("/api/status")
@login_required
def api_status():
    db = get_db()
    total = db.execute("SELECT COUNT(*) AS n FROM incidents").fetchone()["n"]
    unresolved = db.execute("SELECT COUNT(*) AS n FROM incidents WHERE status != 'resolved'").fetchone()["n"]
    critical = db.execute("SELECT COUNT(*) AS n FROM incidents WHERE severity IN ('high','critical') AND status != 'resolved'").fetchone()["n"]
    armed = db.execute("SELECT value FROM settings WHERE key='armed'").fetchone()["value"] == "1"
    db.close()
    return jsonify({"total": total, "unresolved": unresolved, "critical": critical, "armed": armed})

@app.route("/api/incidents")
@login_required
def api_incidents():
    db = get_db()
    rows = db.execute("""
        SELECT id, device_id, event_type, title, severity, description,
               occurred_at, status, acknowledged_by, resolution_notes
        FROM incidents ORDER BY id DESC LIMIT 100
    """).fetchall()
    db.close()
    return jsonify([dict(row) for row in rows])

@app.route("/api/incident/<int:incident_id>/resolve", methods=["POST"])
@login_required
def resolve_incident(incident_id):
    payload = request.get_json(silent=True) or {}
    notes = str(payload.get("notes", ""))[:1000]
    db = get_db()
    cur = db.execute("""
        UPDATE incidents SET status='resolved', acknowledged_by=?,
        resolution_notes=?, resolved_at=? WHERE id=? AND status != 'resolved'
    """, (session["admin"], notes, utc_now(), incident_id))
    db.commit()
    changed = cur.rowcount
    db.close()
    if changed:
        log_audit("incident_resolved", f"Incident #{incident_id} resolved")
        return jsonify({"ok": True})
    return jsonify({"error": "Incident not found or already resolved"}), 404

@app.route("/api/arm", methods=["POST"])
@login_required
def toggle_arm():
    db = get_db()
    row = db.execute("SELECT value FROM settings WHERE key='armed'").fetchone()
    new_value = "0" if row["value"] == "1" else "1"
    db.execute("UPDATE settings SET value=? WHERE key='armed'", (new_value,))
    db.commit()
    db.close()
    log_audit("system_armed" if new_value == "1" else "system_disarmed",
              f"Security system {'armed' if new_value == '1' else 'disarmed'}")
    return jsonify({"armed": new_value == "1"})

@app.route("/api/event", methods=["POST"])
@api_key_required
def receive_event():
    payload = request.get_json(silent=True) or {}
    event_type = payload.get("event_type")
    device_id = str(payload.get("device_id", "unknown"))[:80]
    description = str(payload.get("description", ""))[:500]
    if event_type not in EVENTS:
        return jsonify({"error": "Unsupported event_type"}), 400

    db = get_db()
    armed = db.execute("SELECT value FROM settings WHERE key='armed'").fetchone()["value"] == "1"
    db.close()

    should_create = armed or event_type in ("device_offline", "tamper_detected")
    if not should_create:
        log_audit("event_ignored_disarmed", f"{event_type} from {device_id} while disarmed")
        return jsonify({"ok": True, "incident_created": False, "reason": "System disarmed"})

    title, severity = EVENTS[event_type]
    occurred_at = utc_now()
    incident_id = create_incident(device_id, event_type, title, severity, description or title, occurred_at)
    log_audit("incident_created", f"Incident #{incident_id}: {title} from {device_id}")

    incident = {
        "id": incident_id, "device_id": device_id, "event_type": event_type,
        "title": title, "severity": severity, "description": description or title,
        "occurred_at": occurred_at
    }
    email_sent = send_incident_email(incident)
    nextcloud_uploaded, nextcloud_message = upload_incident(incident)
    return jsonify({
        "ok": True,
        "incident_created": True,
        "incident_id": incident_id,
        "email_sent": email_sent,
        "nextcloud_uploaded": nextcloud_uploaded,
        "nextcloud_message": nextcloud_message,
    })

@app.route("/api/audit")
@login_required
def api_audit():
    db = get_db()
    rows = db.execute(
        "SELECT id, action, details, created_at FROM audit_logs ORDER BY id DESC LIMIT 100"
    ).fetchall()
    db.close()
    return jsonify([dict(row) for row in rows])

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=False)
