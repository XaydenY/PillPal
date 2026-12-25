# PillPal
For GenHacks

PillPal is a smart, IoT-connected 14-slot pill dispenser built for **GenHacks 2026**. It pairs a custom 3D-printed, Raspberry Pi 4–powered carousel with a real-time caregiver web portal—giving seniors simple automated dispensing and giving remote caregivers live confirmation when a dose is actually taken.

> **Live Dashboard:** [https://pill-pal-two.vercel.app/](https://pill-pal-two.vercel.app/)  
> **Demo Video (3 min):** [https://www.youtube.com/watch?v=Y8jLubCGIck](https://www.youtube.com/watch?v=Y8jLubCGIck)

---

## Features

- **14-Slot Automated Carousel:** Rotates smoothly to the next medication compartment on schedule or via remote trigger.
- **Physical Confirmation Loop:** Pressing the tactile **orange Confirm button** on the box logs a real-time `Confirmed` event—distinguishing between a dispensed pill and a taken dose.
- **Multi-Portal Caregiver Dashboard:** Manage one or multiple PillPal devices from a single browser using pairing codes (saved locally via `localStorage`).
- **14-Box Dose Sheet:** Spreadsheet-style tracker showing slot number, day, scheduled time, editable medication labels/notes, live status (`Taken`, `Active`, `Unconfirmed`, `Upcoming`), and confirmation timestamps.
- **Automated Missed-Dose Alerts:** Highlights a live warning banner if an active slot hasn't been confirmed within 30 minutes of dispensing.
- **Auto-Scheduling & Remote Override:** Sync daily dispense times straight to the hardware, trigger a remote **Dispense Now** command, or hit **Refill / Reset** to start a fresh 14-slot cycle.
- **One-Click CSV Export:** Download the complete 14-Box Dose Sheet as a spreadsheet-ready `.csv` file.

---

## System Architecture

```text
[Caregiver Dashboard]        [Cloud Relay]             [PillPal Hardware]
SvelteKit + Tailwind v4  ⇄   Firebase Realtime DB  ⇄   Raspberry Pi 4 (Python)
   (Hosted on Vercel)         (Commands, Schedules,      (RPi.GPIO: Stepper Motor
                               Logs & Slot Notes)         + Orange Confirm Button)