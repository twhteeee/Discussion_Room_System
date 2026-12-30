# Put the system on a VPS

For Ubuntu or Debian with a domain name that points to the VPS. HTTPS is required: phones only allow the camera on HTTPS.

```
phone / browser / Pi --HTTPS--> Caddy --> Gunicorn (several Django processes) --> MySQL
```

> These files were written before we had the VPS, so Caddy, Gunicorn and systemd are not tested yet.

## 1. Install

```bash
sudo apt install -y mysql-server caddy git python3-venv python3-dev build-essential pkg-config default-libmysqlclient-dev nodejs npm
sudo useradd --system --create-home --home-dir /srv/rooms rooms
sudo -u rooms git clone <repository-url> /tmp/rooms && sudo cp -rT /tmp/rooms /srv/rooms && sudo chown -R rooms: /srv/rooms
sudo chmod 755 /srv/rooms          # Caddy must be able to read the website
```

The website needs Node 20.19 or newer (`node -v`). If the VPS has an older one, run `npm run build` on your laptop and copy
`frontend/dist`. Run the next steps as the user `rooms` (`sudo -u rooms -s`), in `/srv/rooms`.

## 2. Database

Create the database and user as in part 3 of the main ReadMe. Then load the time zones. **Without them the
"today" numbers on the Admin page stay 0:**

```bash
mysql_tzinfo_to_sql /usr/share/zoneinfo | sudo mysql mysql
```

## 3. `backend/.env`

Copy `.env.example`, `chmod 600 .env`, and set these for the VPS:

```
DJANGO_SECRET_KEY=<a new one>
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=rooms.example.com
DJANGO_ADMIN_URL=django-admin/
FRONTEND_URL=https://rooms.example.com
DB_CONN_MAX_AGE=60
FACE_KEY=<the same as on the laptop if you move the database, otherwise a new one>
EMAIL_HOST=<needed, or students never get the verification email>
```

`DJANGO_DEBUG=False` also makes the cookies HTTPS-only.

## 4. Build and start

```bash
cd /srv/rooms/backend
python3 -m venv venv && venv/bin/pip install -r requirements.txt
venv/bin/python manage.py migrate && venv/bin/python manage.py collectstatic --noinput
venv/bin/python ../iot/pi_admin/download_models.py
cd ../frontend && npm ci && npm run build
```

As root (`exit` first):

```bash
cp /srv/rooms/deploy/rooms@.service /etc/systemd/system/ && systemctl daemon-reload
systemctl enable --now rooms@web rooms@mqtt rooms@jobs
cp /srv/rooms/deploy/Caddyfile /etc/caddy/Caddyfile      # change the domain first
systemctl reload caddy
ufw allow OpenSSH && ufw allow 80,443/tcp && ufw enable  # MySQL and Gunicorn stay closed to the Internet
```

- Look for problems: `journalctl -u rooms@web -n 50`
- Django admin is at `/django-admin/`, because `/admin` is the admin page of the website.
- **Stripe:** add a webhook for `https://<domain>/api/payments/stripe/webhook/` in the Stripe dashboard, with the events listed in
  `payments/management/commands/stripe_listen.py`, and put its signing secret in `STRIPE_WEBHOOK_SECRET`. Do not run `stripe_listen`.
- **Each Pi:** set `SERVER_URL=https://<domain>` in its `.env` and restart `door_service.py`.

## 5. Test with 1000 students

Do this before real students use it. The made-up students go into a separate database. As MySQL root:
`CREATE DATABASE test_load CHARACTER SET utf8mb4; GRANT ALL ON test_load.* TO 'dr_user'@'localhost';`

```bash
sudo systemctl stop rooms@web
cd /srv/rooms/backend && sudo -u rooms -s
export DB_NAME=test_load PAYMENT_GATEWAY=mock DJANGO_ALLOWED_HOSTS=127.0.0.1
ulimit -n 4096
venv/bin/python manage.py migrate
venv/bin/gunicorn -c ../deploy/gunicorn.conf.py config.wsgi &
venv/bin/python manage.py load_test --users 1000 --logins
kill %1; exit
sudo systemctl start rooms@web
```

Goal: PASSED, no double bookings, 95% of the bookings within 5 seconds. Afterwards `DROP DATABASE test_load;`.
