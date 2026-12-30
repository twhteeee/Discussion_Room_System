"""Settings of the web server on the VPS. Start in backend/:  gunicorn -c ../deploy/gunicorn.conf.py config.wsgi"""
import multiprocessing
import os

bind = "127.0.0.1:8000"            # only Caddy, on the same machine, can reach it
workers = int(os.getenv("WEB_PROCESSES", min(multiprocessing.cpu_count() * 2, 12)))
threads = 8                        # workers x threads = most database connections: at most 96, MySQL allows 151
worker_class = "gthread"
backlog = 2048                     # visitors wait here while all threads are busy
timeout = 60
max_requests = 5000                # restart a process now and then, so memory cannot grow forever
max_requests_jitter = 500
