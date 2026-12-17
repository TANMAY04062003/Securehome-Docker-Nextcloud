import json
import os
from urllib.parse import quote

import requests

def upload_incident(incident):
    """
    Upload one JSON incident report to a pre-created Nextcloud WebDAV folder.
    Configure NEXTCLOUD_WEBDAV_URL as the full folder URL ending in '/'.
    A failed cloud upload never prevents local incident recording.
    """
    folder_url = os.getenv("NEXTCLOUD_WEBDAV_URL", "").strip()
    username = os.getenv("NEXTCLOUD_USERNAME", "").strip()
    password = os.getenv("NEXTCLOUD_APP_PASSWORD", "").strip()
    if not all([folder_url, username, password]):
        return False, "Nextcloud not configured"

    if not folder_url.endswith("/"):
        folder_url += "/"

    filename = f"incident_{incident['id']}.json"
    target_url = folder_url + quote(filename)
    try:
        response = requests.put(
            target_url,
            auth=(username, password),
            data=json.dumps(incident, indent=2).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            timeout=15,
        )
        if response.status_code in (200, 201, 204):
            return True, "Uploaded to Nextcloud"
        return False, f"Nextcloud returned HTTP {response.status_code}"
    except requests.RequestException as exc:
        print(f"[NEXTCLOUD ERROR] {exc}", flush=True)
        return False, "Nextcloud connection failed; incident remains in local database"
