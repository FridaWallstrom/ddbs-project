
import os
import redis
import mariadb

from flask import Flask, jsonify
from database import get_connection

app = Flask(__name__)

# Redis connection
cache = redis.Redis(
    host=os.getenv("REDIS_HOST", "redis"),
    port=int(os.getenv("REDIS_PORT", "6379")),
    decode_responses=True
)


@app.route("/")
def hello():
    return "Hello world\n"


def check_redis():
    try:
        cache.ping()
        return "healthy"
    except redis.RedisError as e:
        return f"unhealthy: {e}"


def check_dbms(dbms):
    conn = None

    try:
        conn = get_connection(dbms)
        cursor = conn.cursor()

        cursor.execute("SELECT 1")
        cursor.fetchone()

        cursor.close()
        return "healthy"

    except mariadb.Error as e:
        return f"unhealthy: {e}"

    finally:
        if conn:
            conn.close()


@app.route("/health")
def health():

    status = {
        "redis": check_redis(),
        "dbms1": check_dbms("dbms1"),
        "dbms2": check_dbms("dbms2")
    }

    all_healthy = True

    for service, result in status.items():
        if result != "healthy":
            all_healthy = False
            break

    if all_healthy:
        http_status = 200
    else:
        http_status = 503

    return jsonify(status), http_status


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
