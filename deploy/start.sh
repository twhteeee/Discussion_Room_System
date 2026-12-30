#!/bin/sh
# Used by rooms@.service
case "$1" in
  web)  exec gunicorn -c ../deploy/gunicorn.conf.py config.wsgi ;;
  mqtt) exec python manage.py mqtt_listener ;;
  jobs) exec python manage.py process_bookings --loop ;;
  *)    echo "Use web, mqtt or jobs"; exit 1 ;;
esac
