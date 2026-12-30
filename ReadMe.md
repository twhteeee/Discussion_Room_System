# Discussion Room Enhancement System

A smart discussion room booking system for UPM students.

- **Web application** – students sign in with their UPM email, book discussion rooms and pay a deposit with GrabPay.
- **IoT (Raspberry Pi)** – a camera at the room door recognises the student's face and unlocks the door if they have a valid booking.

## Tech Stack

| Part     | Technology                                           |
| -------- | ---------------------------------------------------- |
| Backend  | Python, Django 5.2, Django REST Framework            |
| Frontend | React (Vite), Axios, React Router                    |
| Database | MySQL                                                |
| IoT      | Raspberry Pi CM4, Python, OpenCV, MQTT (EMQX Cloud)  |
| Payment  | GrabPay through Stripe (sandbox, no real money)      |

## Project Structure

```
Discussion_Room_System/
├── backend/            # Django project
│   ├── config/         # Project settings and URLs
│   ├── accounts/       # Users, login, face enrolment
│   ├── rooms/          # Rooms and IoT devices
│   ├── bookings/       # Bookings and access logs
│   ├── payments/       # Deposits and payment gateway
│   ├── .env.example    # Template for environment variables
│   └── requirements.txt
├── frontend/           # React (Vite) app
├── iot/
│   ├── pi_admin/       # Raspberry Pi: door service and local admin page
│   └── mosquitto/      # Settings for your own MQTT broker (optional)
└── ml/                 # Training of the rubbish detector
```

---

## 1. Prerequisites

Install these first:

| Tool                  | Version       | Download                                                                     |
| --------------------- | ------------- | ---------------------------------------------------------------------------- |
| Python                | 3.12 or newer | https://www.python.org/downloads/ (tick **"Add Python to PATH"** on Windows) |
| Node.js               | LTS           | https://nodejs.org/                                                          |
| MySQL Server          | 8.4 or newer  | https://dev.mysql.com/downloads/mysql/                                       |
| Git                   | latest        | https://git-scm.com/                                                         |
| VS Code (recommended) | latest        | https://code.visualstudio.com/                                               |

Check that they are installed:

```bash
python --version
node --version
npm --version
git --version
mysql --version
```

> **Windows: `mysql` command not found?** Add the MySQL `bin` folder to your PATH, e.g.
> `C:\Program Files\MySQL\MySQL Server <version>\bin`
> (Start → "Edit the system environment variables" → Environment Variables → System variables → Path → Edit → New). Then reopen the terminal.

---

## 2. Clone the Repository

```bash
git clone https://github.com/twhteeee/Discussion_Room_System.git
cd Discussion_Room_System
```

---

## 3. Set Up the MySQL Database

Log in to MySQL as root:

```bash
mysql -u root -p -h 127.0.0.1
```

Run the following (choose your own password):

```sql
CREATE DATABASE discussion_room_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER 'dr_user'@'localhost' IDENTIFIED BY 'your_password_here';
GRANT ALL PRIVILEGES ON discussion_room_db.* TO 'dr_user'@'localhost';
GRANT ALL PRIVILEGES ON test_discussion_room_db.* TO 'dr_user'@'localhost';
exit
```

---

## 4. Set Up the Backend (Django)

### 4.1 Create and activate the virtual environment

```bash
cd backend
python -m venv venv
```

Activate it (**do this every time you open a new terminal**):

| OS / Terminal            | Command                     |
| ------------------------ | --------------------------- |
| Windows (PowerShell)     | `venv\Scripts\Activate.ps1` |
| Windows (Command Prompt) | `venv\Scripts\activate`     |
| macOS / Linux            | `source venv/bin/activate`  |

You should see `(venv)` at the start of the terminal line.

> **PowerShell blocks the script?** Run this once, then try again:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### 4.2 Install Python packages

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4.3 Create your `.env` file

Copy the template:

```bash
# Windows
copy .env.example .env

# macOS / Linux
cp .env.example .env
```

Open `backend/.env` and fill in your own values:

- `DJANGO_SECRET_KEY` – generate one with:
  ```bash
  python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
  ```
  Paste it inside quotes, e.g. `DJANGO_SECRET_KEY="paste-here"`.
- `FACE_KEY` – encrypts the face data in MySQL. Generate one with:
  ```bash
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
  Keep a backup of this key outside Git. Without it, every student must scan their face again.
- `DB_PASSWORD` – the password you set for `dr_user` in Step 3.

> ⚠️ **Never commit `.env` to GitHub.** It is already listed in `.gitignore`.

Download the face recognition model once (from the project folder):

```bash
python iot/pi_admin/download_models.py
```

### 4.4 Create the database tables and an admin account

```bash
python manage.py migrate
python manage.py createsuperuser
```

### 4.5 Run the backend

```bash
python manage.py runserver
```

Open http://127.0.0.1:8000/admin and log in with the superuser email and password. ✅

New students must verify their email. While `EMAIL_HOST` is empty, the link is printed in this terminal.

### 4.6 Run the background jobs

Two more programs must keep running, each in its own terminal (with the venv active):

```bash
python manage.py process_bookings --loop   # checks payments, expires unpaid bookings, closes sessions, sends refunds
python manage.py mqtt_listener             # saves the door scans of the Pis (needs 4.7)
```

### 4.7 MQTT broker (EMQX Cloud)

The Pis send door scans to the website through this broker, and the website asks a Pi for its admin page through it.
A Pi only connects outwards, so nothing on it is open to the Internet.

1. Create a free account and a **Serverless** deployment on https://cloud.emqx.com (free, no installation).
2. In the deployment, open **Access Control > Authentication** and add two users: one for the website, one for the Pi.
3. Put the address from the **Overview** page (without `https://` and port) and the first login in `backend/.env`, and the same
   address with the second login in `.env` on the Pi: `MQTT_HOST`, `MQTT_PORT=8883`, `MQTT_USERNAME`, `MQTT_PASSWORD`.
4. Restart Django, `mqtt_listener` and `door_service.py`. Both programs print "Connected to the MQTT broker".

Every message is encrypted with the `DEVICE_KEY` of the Pi, so EMQX cannot read names or faces.
To open the admin page of a Pi: website > **Admin** > **Rooms** > **Open Pi admin**.

### 4.8 Add a room and its Raspberry Pi

1. Add the room in http://127.0.0.1:8000/admin. Its **code** (e.g. `ROOM-A`) must match `ROOM_ID` on the Pi.
2. Run `python manage.py register_pi ROOM-A` and copy the two printed lines to the `.env` file on the Pi.
3. Follow [iot/pi_admin/README.md](iot/pi_admin/README.md).

### 4.9 Run the tests

```bash
python manage.py test
```

Without MySQL rights for a test database, use SQLite: `$env:DB_ENGINE="sqlite"; python manage.py test`.
This skips the tests where people book at the same moment, because they need MySQL.

---

## 5. Set Up the Frontend (React)

Open a **second terminal** (keep Django running in the first one):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. ✅

### Test with a phone

Phones only allow the camera on HTTPS, and the phone must be on the same Wi-Fi:

1. Add your laptop's IP to `DJANGO_ALLOWED_HOSTS` and set `FRONTEND_URL=https://<laptop-ip>:5173` in `backend/.env`.
2. Run `npm run dev:phone` and open `https://<laptop-ip>:5173` on the phone.
3. Accept the certificate warning (the certificate is made by your own laptop).

---

## How a booking works

1. The student verifies their UPM email, scans their face once, books a room and pays the deposit within 10 minutes.
2. The door opens from 10 minutes before the start, if the face matches, the student blinks, and the last session is over.
3. The room camera takes one photo just before the first entry and one 2 minutes after the end.
4. Clean: the deposit is refunded. New rubbish: it is kept. Unsure: an admin decides on the **Admin** page.
5. No check-in before the end: the deposit is not refundable. Only cancelling before the start returns it.
   If the Pi was offline, the booking also appears under Room checks, where an admin can still return the deposit.

### Many users and security

- **One slot, one student:** `create_booking` runs in a transaction that locks the student and the room before it checks the
  slot. Django admin uses the same locks. The others get "already booked".
- **Login:** the browser gets a random session ID in a cookie that JavaScript cannot read. The login ends after **1 hour without
  use**. The automatic refresh of a page is not use (`accounts/sessions.py`).
- **Limits:** 10 login tries per minute per account, 1200 per network address, because campus Wi-Fi can share one address
  (`TRY_LIMITS` in `settings.py`).
- **On the Pi:** the student's face is deleted soon after the booking. Without internet, the face and booking details are deleted
  24 hours after the end time. The door scans stay.
- **A real server for 1000 users:** see [deploy/README.md](deploy/README.md). `runserver` is only for development.

### Payment (GrabPay through Stripe)

With `PAYMENT_GATEWAY=mock` the website shows a pretend payment page, which also works offline.
With `PAYMENT_GATEWAY=stripe` the student goes to Stripe's GrabPay test page. No real money moves:

1. Put the test key of a Malaysian Stripe account in `STRIPE_SECRET` (`backend/.env`) and turn on GrabPay in
   Stripe under Settings > Payment methods.
2. Install the Stripe CLI (`winget install Stripe.StripeCli`). Run `python manage.py stripe_listen --print-secret` and put the
   `whsec_...` value in `STRIPE_WEBHOOK_SECRET`. It proves that a payment message really comes from Stripe.
3. Keep this running in its own terminal, from the `backend` folder with the venv active:
   `python manage.py stripe_listen`. It passes Stripe's messages to Django, because Stripe cannot reach `localhost`.

If a message is lost, `process_bookings` still finds the payment within 30 seconds.
GrabPay refunds can take up to 5 minutes. If GrabPay refuses one, the **Admin** page shows it.

### Rubbish detector

Until a model is trained, an admin checks every room. To train one, follow the notes at the top of
`ml/prepare_taco.py` and `ml/train_rubbish.py`, then set `RUBBISH_MODEL` in `backend/.env`.
YOLO from Ultralytics has the AGPL-3.0 licence, so name it in your report.

---

## 6. Daily Workflow

**Terminal 1 – Backend**

```bash
cd backend
venv\Scripts\Activate.ps1        # macOS/Linux: source venv/bin/activate
python manage.py runserver
```

**Terminal 2 – Frontend**

```bash
cd frontend
npm run dev
```

**After pulling new code from GitHub**, run these to stay up to date:

```bash
# in backend/ with (venv) active
pip install -r requirements.txt
python manage.py migrate

# in frontend/
npm install
```

**When you change a Django model:**

```bash
python manage.py makemigrations
python manage.py migrate
```

**When you install a new Python package:**

```bash
pip install <package-name>
pip freeze > requirements.txt
```

---

## 7. Git Workflow

```bash
git pull                          # get the latest changes first
git add .
git commit -m "Describe what you changed"
git push
```

Before committing, run `git status` and make sure these are **not** listed:
`backend/venv/`, `.env`, `frontend/node_modules/`.

---

## 8. Troubleshooting

| Problem                                                | Fix                                                                                                                                |
| ------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| `Can't open named pipe to host: .  pipe: MySQL`        | Connect via TCP: `mysql -u root -p -h 127.0.0.1 -P 3306`                                                                           |
| `Can't connect to MySQL server on '127.0.0.1' (10061)` | MySQL service is not running. Win + R → `services.msc` → start **MySQL…** and set Startup type to Automatic                        |
| `Access denied for user 'dr_user'@'localhost'`         | Password in `.env` does not match the MySQL user. Reset with `ALTER USER 'dr_user'@'localhost' IDENTIFIED BY 'new_password';`      |
| `mysqlclient` fails to install                         | Run `pip install pymysql`, then add `import pymysql` and `pymysql.install_as_MySQLdb()` to the top of `backend/config/__init__.py` |
| `ModuleNotFoundError: No module named 'django'`        | The venv is not activated – look for `(venv)` in the terminal                                                                      |
| VS Code uses the wrong Python                          | Ctrl + Shift + P → **Python: Select Interpreter** → choose `backend\venv\Scripts\python.exe`                                       |
| React page cannot reach the API (CORS error)           | Make sure Django is running on port 8000 and `CORS_ALLOWED_ORIGINS` in `settings.py` includes `http://localhost:5173`              |
