import os
import smtplib
from email.message import EmailMessage

def send_incident_email(incident):
    """Send an alert if SMTP is configured; incidents remain stored if email fails."""
    host = os.getenv("SMTP_HOST")
    port = int(os.getenv("SMTP_PORT", "587"))
    username = os.getenv("SMTP_USERNAME")
    password = os.getenv("SMTP_PASSWORD")
    sender = os.getenv("EMAIL_FROM")
    recipient = os.getenv("EMAIL_TO")
    if not all([host, username, password, sender, recipient]):
        return False

    message = EmailMessage()
    message["Subject"] = f"[SecureHome] {incident['severity'].upper()}: {incident['title']}"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        "SecureHome detected a security incident.\n\n"
        f"Incident ID: {incident['id']}\n"
        f"Event: {incident['title']}\n"
        f"Device: {incident['device_id']}\n"
        f"Severity: {incident['severity']}\n"
        f"Time (UTC): {incident['occurred_at']}\n"
        f"Details: {incident['description']}\n"
    )
    try:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.starttls()
            server.login(username, password)
            server.send_message(message)
        return True
    except Exception as exc:
        print(f"[EMAIL ERROR] {exc}", flush=True)
        return False
