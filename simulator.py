import os
import requests
from dotenv import load_dotenv

load_dotenv()
BASE_URL = os.getenv("SECUREHOME_URL", "http://127.0.0.1:5000").rstrip("/")
API_KEY = os.getenv("DEVICE_API_KEY", "")

def send(device_id, event_type, description):
    response = requests.post(
        f"{BASE_URL}/api/event",
        headers={"X-Device-Key": API_KEY},
        json={"device_id": device_id, "event_type": event_type, "description": description},
        timeout=30,
    )
    try:
        print(response.status_code, response.json())
    except ValueError:
        print(response.status_code, response.text)

if __name__ == "__main__":
    print("SecureHome IoT simulator")
    print("1. Motion detected\n2. Front door opened\n3. Window opened")
    print("4. Sensor tamper detected\n5. Device disconnected\nCtrl+C to exit")
    choices = {
        "1": ("living-room-pir", "motion_detected", "Movement detected in living room"),
        "2": ("front-door-sensor", "door_opened", "Front door contact opened"),
        "3": ("bedroom-window-sensor", "window_opened", "Bedroom window contact opened"),
        "4": ("front-door-sensor", "tamper_detected", "Sensor enclosure may have been opened"),
        "5": ("living-room-pir", "device_offline", "Device stopped sending heartbeat"),
    }
    while True:
        choice = input("\nChoose event (1-5): ").strip()
        if choice in choices:
            send(*choices[choice])
        else:
            print("Choose a number from 1 to 5.")
