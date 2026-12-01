# Discussion Room Enhancement System

A smart discussion room booking system for UPM students.

- **Web application** – students sign in with their UPM email, book discussion rooms and pay a deposit via Touch 'n Go.
- **IoT (Raspberry Pi)** – a camera at the room door recognises the student's face and unlocks the door if they have a valid booking.

## Tech Stack

| Part     | Technology                                           |
| -------- | ---------------------------------------------------- |
| Backend  | Python, Django 5.2, Django REST Framework            |
| Frontend | React (Vite), Axios, React Router                    |
| Database | MySQL                                                |
| IoT      | Raspberry Pi, Python, PyTorch / ONNX Runtime, OpenCV |
| Payment  | Touch 'n Go eWallet (via payment gateway sandbox)    |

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
└── iot/                # Raspberry Pi code (coming soon)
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
- `DB_PASSWORD` – the password you set for `dr_user` in Step 3.

> ⚠️ **Never commit `.env` to GitHub.** It is already listed in `.gitignore`.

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

---

## 5. Set Up the Frontend (React)

Open a **second terminal** (keep Django running in the first one):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. ✅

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
