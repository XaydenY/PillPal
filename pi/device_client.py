import os
import time
import threading
from datetime import datetime, timezone
import requests
import RPi.GPIO as GPIO
from dotenv import load_dotenv

load_dotenv()

FIREBASE_URL = os.getenv("FIREBASE_URL", "").rstrip("/")
DEVICE_CODE = os.getenv("DEVICE_CODE", "CC-4821").strip().upper()
BUTTON_PIN = int(os.getenv("BUTTON_PIN", "23"))

if not FIREBASE_URL:
    raise ValueError("Missing FIREBASE_URL in .env")

BASE_URL = f"{FIREBASE_URL}/devices/{DEVICE_CODE}"
DEVICE_ENDPOINT = f"{BASE_URL}.json"
LOGS_ENDPOINT = f"{BASE_URL}/logs.json"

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
POLL_INTERVAL = 1.5

GPIO.setmode(GPIO.BCM)
for pin in PINS:
    GPIO.setup(pin, GPIO.OUT)
    GPIO.output(pin, 0)

GPIO.setup(BUTTON_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)

lock = threading.Lock()
seq_index = 0
exact_step_pos = 0.0
current_slot = 1
schedule_enabled = False
schedule_times = []
last_triggered_minute = ""
last_button_press = 0.0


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


def compute_next_dose(enabled, times):
    if not enabled or not times:
        return "Manual"
    now_str = datetime.now().strftime("%H:%M")
    sorted_times = sorted(times)
    for t in sorted_times:
        if t > now_str:
            return t
    return sorted_times[0]


def push_log(source, message):
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "message": message,
    }
    try:
        requests.post(LOGS_ENDPOINT, json=payload, timeout=5)
    except Exception as e:
        print("Log error:", e)


def handle_dispense(source, label, clear_command=False):
    with lock:
        rotate_one_slot()
        next_dose = compute_next_dose(schedule_enabled, schedule_times)
        patch = {
            "current_slot": current_slot,
            "next_dose": next_dose,
        }
        if clear_command:
            patch["command"] = "idle"
        try:
            requests.patch(DEVICE_ENDPOINT, json=patch, timeout=5)
        except Exception as e:
            print("State update error:", e)
        push_log(source, f"{label} — moved to slot {current_slot}/{SLOTS}")
        print(f"[{source}] Dispensed. Current slot: {current_slot}/{SLOTS}")


def on_button_press(channel):
    global last_button_press
    now = time.time()
    if now - last_button_press < 1.5:
        return
    last_button_press = now
    now_iso = datetime.now(timezone.utc).isoformat()
    with lock:
        try:
            requests.patch(
                DEVICE_ENDPOINT,
                json={"last_confirmed": now_iso},
                timeout=5,
            )
        except Exception as e:
            print("Confirm update error:", e)
        push_log("Confirmed", f"Slot {current_slot} dose confirmed taken via orange button")
        print(f"[Confirmed] Slot {current_slot} marked as taken")


def sync_initial_state():
    global current_slot, schedule_enabled, schedule_times
    try:
        res = requests.get(DEVICE_ENDPOINT, timeout=5)
        data = res.json()
        if data and "current_slot" in data:
            current_slot = int(data["current_slot"])
            sched = data.get("schedule") or {}
            schedule_enabled = bool(sched.get("enabled", False))
            schedule_times = list(sched.get("times") or [])
            print(f"Synced {DEVICE_CODE} at slot {current_slot}/{SLOTS}")
        else:
            starter = {
                "current_slot": 1,
                "command": "idle",
                "next_dose": "Manual",
                "last_confirmed": "",
                "schedule": {
                    "enabled": False,
                    "times": ["08:00", "20:00"],
                },
            }
            requests.put(DEVICE_ENDPOINT, json=starter, timeout=5)
            print(f"Initialized Firebase record for {DEVICE_CODE}")
    except Exception as e:
        print("Startup sync failed:", e)


def main():
    global schedule_enabled, schedule_times, last_triggered_minute
    sync_initial_state()
    GPIO.add_event_detect(
        BUTTON_PIN,
        GPIO.FALLING,
        callback=on_button_press,
        bouncetime=300,
    )
    print(f"PillPal {DEVICE_CODE} running (Button GPIO {BUTTON_PIN})")

    while True:
        try:
            res = requests.get(DEVICE_ENDPOINT, timeout=5)
            data = res.json() or {}

            sched = data.get("schedule") or {}
            schedule_enabled = bool(sched.get("enabled", False))
            schedule_times = list(sched.get("times") or [])

            if data.get("command") == "dispense":
                handle_dispense("Portal", "Remote dispense executed", clear_command=True)

            if schedule_enabled and schedule_times:
                now_hm = datetime.now().strftime("%H:%M")
                if now_hm in schedule_times and now_hm != last_triggered_minute:
                    last_triggered_minute = now_hm
                    handle_dispense("Schedule", f"Scheduled dose ({now_hm})", clear_command=False)
        except Exception as e:
            print("Polling error:", e)

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopping PillPal client.")
    finally:
        release_coils()
        GPIO.cleanup()