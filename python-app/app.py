import logging
import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor

from flask import Flask, jsonify, request

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

APP_MODE = os.getenv("APP_MODE", "server")
APP_VERSION = os.getenv("APP_VERSION", "1.0")
HOSTNAME = socket.gethostname()          # a Pod neve, dinamikusan
MAX_SECONDS = 15

app = Flask(__name__)

@app.route("/api/message")
def message():
    return jsonify(message="Hello from Python 2.0!", application="Kubernetes homework")

@app.route("/api/info")
def info():
    return jsonify(hostname=HOSTNAME, version=APP_VERSION)

def is_prime(n):
    if n < 2:
        return False
    i = 2
    while i * i <= n:
        if n % i == 0:
            return False
        i += 1
    return True

@app.route("/api/compute")
def compute():
    try:
        seconds = float(request.args.get("seconds", 5))
    except ValueError:
        return jsonify(error="seconds must be a number"), 400
    seconds = max(0.0, min(seconds, MAX_SECONDS))   # max. 15 mp

    start = time.time()
    n, count = 2, 0
    while time.time() - start < seconds:
        if is_prime(n):
            count += 1
        n += 1

    return jsonify(
        hostname=HOSTNAME,
        execution_time=round(time.time() - start, 2),
        calculation="prime numbers",
        result=count,
    )

@app.route("/health")
def health():
    return jsonify(status="ok"), 200

# ---------------- load-generator mód ----------------
def run_load_generator():
    import requests

    # Minden érték környezeti változóból (ConfigMap) jön, nincs beégetve.
    backend_url = os.environ["BACKEND_URL"].rstrip("/")
    interval = float(os.environ["REQUEST_INTERVAL"])
    duration = float(os.environ["COMPUTE_DURATION"])
    concurrency = int(os.environ["CONCURRENT_REQUESTS"])

    log.info("Load generator: url=%s interval=%s duration=%s concurrency=%s",
             backend_url, interval, duration, concurrency)

    def one_request(i):
        try:
            r = requests.get(f"{backend_url}/api/compute",
                             params={"seconds": duration}, timeout=duration + 30)
            data = r.json()
            log.info("req %d -> %s host=%s time=%s",
                     i, r.status_code, data.get("hostname"), data.get("execution_time"))
        except Exception as e:
            log.error("req %d failed: %s", i, e)

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        batch = 0
        while True:
            batch += 1
            log.info("batch %d start", batch)
            list(pool.map(one_request, range(concurrency)))
            time.sleep(interval)

if __name__ == "__main__":
    if APP_MODE == "load-generator":
        run_load_generator()
    elif APP_MODE == "server":
        # gunicorn: éles WSGI szerver, 8 szál, hogy párhuzamos kéréseket is kiszolgáljon
        os.execvp("gunicorn", ["gunicorn", "-b", "0.0.0.0:5000",
                               "--workers", "1", "--threads", "8",
                               "--timeout", "60", "app:app"])
    else:
        raise SystemExit(f"Unknown APP_MODE: {APP_MODE}")
