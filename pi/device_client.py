import time
import requests
import RPi.GPIO as GPIO
import os
from dotenv import load_dotenv

load_dotenv()

FIREBASE_URL = os.getenv("FIREBASE_URL")
DEVICE_CODE = os.getenv("DEVICE_CODE", "CC-4821")

if not FIREBASE_URL:
    raise ValueError("Missing FIREBASE_URL in .env file")

DEVICE_ENDPOINT = f"{FIREBASE_URL.rstrip('/')}/devices/{DEVICE_CODE}.json"
# --- Motor Config (BCM pins wired to ULN2003 IN1–IN4) ---
PINS = [17, 18, 27, 22]
HALF_STEP_SEQ = [
    [1, 0, 0, 0],
    [1, 1, 0, 0],
    [0, 1, 0, 0],
    [0, 1, 1, 0],
    [0, 0, 1, 0],
    [0, 0, 1, 1],
    [0, 0, 0, 1],
    [1, 0, 0, 1],
]

SLOTS = 14
STEPS_PER_REV = 4096
STEP_DELAY = 0.0015
POLL_INTERVAL = 1.5  # seconds

GPIO.setmode(GPIO.BCM)
for pin in PINS:
    GPIO.setup(pin, GPIO.OUT)
    GPIO.output(pin, 0)

seq_index = 0
exact_step_pos = 0.0
current_slot = 1

def move_steps(steps, direction=1):
    global seq_index
    for _ in range(steps):
        seq_index = (seq_index + direction) % len(HALF_STEP_SEQ)
        for pin, val in zip(PINS, HALF_STEP_SEQ[seq_index]):
            GPIO.output(pin, val)
        time.sleep(STEP_DELAY)

def release_coils():
    for pin in PINS:
        GPIO.output(pin, 0)

def rotate_one_slot():
    global exact_step_pos, current_slot
    target = exact_step_pos + (STEPS_PER_REV / SLOTS)
    steps_to_move = round(target) - round(exact_step_pos)
    exact_step_pos = target
    move_steps(abs(steps_to_move), direction=1)
    release_coils()
    current_slot = (current_slot % SLOTS) + 1

def sync_initial_state():
    """Read current slot from Firebase on startup (or initialize if missing)."""
    global current_slot
    try:
        res = requests.get(DEVICE_ENDPOINT, timeout=5)
        data = res.json()
        if data and "current_slot" in data:
            current_slot = int(data["current_slot"])
            print(f"Synced from Firebase. Current slot: {current_slot}")
        else:
            starter = {
                "current_slot": 1,
                "command": "idle",
                "next_dose": "8:00 PM"
            }
            requests.put(DEVICE_ENDPOINT, json=starter, timeout=5)
            print("Initialized starter record in Firebase for", DEVICE_CODE)
    except Exception as e:
        print("Startup sync failed:", e)

def main():
    sync_initial_state()
    print(f"Listening for commands on {DEVICE_CODE}... (Ctrl+C to stop)")

    while True:
        try:
            res = requests.get(DEVICE_ENDPOINT, timeout=5)
            data = res.json() or {}

            if data.get("command") == "dispense":
                print("Dispense command received! Rotating 1 slot...")
                rotate_one_slot()
                # Update slot and reset command back to idle
                requests.patch(DEVICE_ENDPOINT, json={
                    "current_slot": current_slot,
                    "command": "idle"
                }, timeout=5)
                print(f"Done. Now on slot {current_slot}/14.")
        except Exception as e:
            print("Polling error:", e)

        time.sleep(POLL_INTERVAL)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopping device client.")
    finally:
        release_coils()
        GPIO.cleanup()