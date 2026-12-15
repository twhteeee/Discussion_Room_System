# Pi Admin Page – Face Scan Log

A small web page that runs on the Raspberry Pi and shows every face the camera scanned:
**room ID, face snapshot, date, time, matched person, confidence and status (successful / failed).**

```
pi_admin/
├── admin_app.py        # the web page (Flask)
├── scan_logger.py      # log_scan() – call this from the face recognition script
├── config.py           # settings (reads .env)
├── templates/          # HTML pages
├── .env.example        # copy to .env and fill in
├── requirements.txt
└── data/               # created automatically: scans.db + snapshots/ (do not commit)
```

## 1. Install (on the Pi)

```bash
sudo apt install -y python3-opencv python3-venv
cd ~/Discussion_Room_System/iot/pi_admin
python3 -m venv --system-site-packages venv
source venv/bin/activate
pip install -r requirements.txt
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

## 4. Log real scans from the face recognition script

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

## Notes

- Add `data/` and `.env` to `.gitignore` – face snapshots are personal data (PDPA).
- Use only on your private network; do not expose port 5000 to the internet.
- This log stays on the Pi. Later, the same records can also be sent to the Django `AccessLog` API so they appear in the main system.
