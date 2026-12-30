# Raspberry Pi – Door Service and Admin Page

`door_service.py` recognises faces, opens the door and reports to the website. `admin_app.py` is the local
page described below. The online admin page is on the main website.

A small web page that runs on the Raspberry Pi and shows every face the camera scanned:
**room ID, face snapshot, date, time, matched person, confidence and status (successful / failed).**

```
pi_admin/
├── admin_app.py        # the web page (Flask)
├── door_service.py     # the main program: cameras, door, reports
├── access_rules.py     # may this face open the door now?
├── door_lock.py        # relay on a GPIO pin
├── room_camera.py      # photos before and after a session
├── remote_admin.py     # answers the Pi admin page of the website (MQTT)
├── secure.py           # encrypts all MQTT messages with DEVICE_KEY
├── outbox.py           # sends scans (MQTT) and photos (HTTPS), waits while offline
├── download_models.py  # gets the AI models
├── test_door.py        # python -m unittest test_door
├── scan_logger.py      # log_scan() – used by door_service.py
├── config.py           # settings (reads .env)
├── templates/          # HTML pages
├── .env.example        # copy to .env and fill in
├── requirements.txt
└── data/               # created automatically: scans.db + snapshots/ (do not commit)
```

## 1. Install (on the Pi)

```bash
sudo apt install -y python3-opencv python3-venv python3-gpiozero python3-lgpio
cd ~/Discussion_Room_System/iot/pi_admin
python3 -m venv --system-site-packages venv
source venv/bin/activate
pip install -r requirements.txt
python download_models.py
```

## 2. Configure

```bash
cp .env.example .env
```

Generate the admin password hash and secret key, then paste them into `.env`:

```bash
python -c "from werkzeug.security import generate_password_hash as g; print(g(input('Password: ')))"
python -c "import secrets; print(secrets.token_hex(32))"
```

Set `ROOM_ID` to the room this Pi is installed at (e.g. `ROOM-A`).

Make sure the Pi's time zone is correct (scan times use it):

```bash
sudo timedatectl set-timezone Asia/Kuala_Lumpur
```

## 3. Try it with demo data

```bash
python scan_logger.py --demo     # adds 25 fake scans
python admin_app.py
```

Open **http://<pi-hostname>.local:5000** on your laptop (same Wi-Fi/hotspot) and log in.

To clear the demo data: stop the app, then `rm -rf data`.

## 4. Run the door service

Fill in the second half of `.env`: `ROOM_ID` and `DEVICE_KEY` come from `python manage.py register_pi ROOM-A`
on the website. Start with `LOCK_DRIVER=mock`, which only prints "door open".

```bash
python door_service.py
```

- Stand in front of the door camera and **blink**. A printed photo cannot blink, so it is refused after 6 seconds.
  Blink not detected? Run `python door_service.py --debug` and watch the eye values: about 1 when open, 0 when closed.
- Relay: signal wire to GPIO 17 (`LOCK_PIN`). Give the lock its **own power supply** through the relay contacts, never
  from the Pi. If the door is open when it should be locked, change `LOCK_ACTIVE_HIGH`.
- `face_stream.py` and `door_service.py` cannot use the camera at the same time.
- Too many strangers accepted: raise `MATCH_THRESHOLD`. Students refused: lower it (not below 0.363).

## 4b. Log scans from your own script

```python
from scan_logger import log_scan

# after each recognition attempt:
log_scan(
    face_img=face_crop,              # OpenCV image of the face (or the whole frame)
    status="SUCCESS",                # or "FAILED"
    person="Ali (A123456)",          # None if the face is unknown
    confidence=0.87,                 # match score 0–1
    reason="Booking confirmed",      # e.g. "Face not recognised", "No active booking"
)
```

Log **once per attempt**, not every camera frame — e.g. skip logging the same person again within 10 seconds.

## 5. Start automatically on boot (optional)

```bash
sudo nano /etc/systemd/system/pi-admin.service
```

```ini
[Unit]
Description=Discussion Room Pi Admin Page
After=network-online.target

[Service]
User=zenitho21
WorkingDirectory=/home/zenitho21/Discussion_Room_System/iot/pi_admin
ExecStart=/home/zenitho21/Discussion_Room_System/iot/pi_admin/venv/bin/python admin_app.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now pi-admin
sudo systemctl status pi-admin
```

Do the same for the door: copy the file to `door-service.service` and change `admin_app.py` to `door_service.py`.

## Notes

- Add `data/` and `.env` to `.gitignore` – face snapshots are personal data (PDPA).
- Use only on your private network; do not expose port 5000 to the internet. From anywhere else, use the website: Admin > Rooms > Open Pi admin.
  It asks this Pi over MQTT, so `door_service.py` must be running.
- Snapshots are deleted after 30 days. The same scans are sent to the main website.
