import os
import redis
import mariadb

from flask import Flask, Response, abort, jsonify, request, stream_with_context
from database import get_connection
from hdfs import open_hdfs
from queries import query_users, query_articles, query_user_reads
from monitoring import get_monitoring

import be_read
import mutations
import popular_rank

app = Flask(__name__)

# Redis connection
cache = redis.Redis(
    host=os.getenv("REDIS_HOST", "redis"),
    port=int(os.getenv("REDIS_PORT", "6379")),
    decode_responses=True,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _record_workload(endpoint):
    """Track application-level workload in Redis for monitoring."""
    try:
        cache.incr(f"workload:{endpoint}")
    except redis.RedisError:
        pass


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
        cur = conn.cursor()
        cur.execute("SELECT 1")
        cur.fetchone()
        cur.close()
        return "healthy"
    except mariadb.Error as e:
        return f"unhealthy: {e}"
    finally:
        if conn:
            conn.close()


def _run_mutation(handler, *args, status=200):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "JSON object required"}), 400
    try:
        return jsonify(handler(data, *args)), status
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/")
def hello():
    return "Hello world\n"


@app.route("/health")
def health():
    status = {
        "redis": check_redis(),
        "dbms1": check_dbms("dbms1"),
        "dbms2": check_dbms("dbms2"),
    }
    ok = all(v == "healthy" for v in status.values())
    return jsonify(status), (200 if ok else 503)


# --- 1. Query users ---------------------------------------------------------
@app.route("/users")
def users():
    _record_workload("users")
    try:
        results = query_users(
            uid=request.args.get("uid"),
            region=request.args.get("region"),
            name=request.args.get("name"),
            gender=request.args.get("gender"),
            dept=request.args.get("dept"),
            language=request.args.get("language"),
            role=request.args.get("role"),
            limit=request.args.get("limit", type=int),
            offset=request.args.get("offset", type=int, default=0),
        )
        return jsonify({"count": len(results), "results": results})
    except mariadb.Error as e:
        return jsonify({"error": str(e)}), 500


# --- 2. Query articles ------------------------------------------------------
@app.route("/articles")
def articles():
    _record_workload("articles")
    try:
        results = query_articles(
            aid=request.args.get("aid"),
            category=request.args.get("category"),
            language=request.args.get("language"),
            author=request.args.get("author"),
            title=request.args.get("title"),
            limit=request.args.get("limit", type=int),
            offset=request.args.get("offset", type=int, default=0),
        )
        return jsonify({"count": len(results), "results": results})
    except mariadb.Error as e:
        return jsonify({"error": str(e)}), 500


# --- 3. Query users' read tables (join User ⋈ Article) ----------------------
@app.route("/users/<uid>/reads")
def user_reads(uid):
    _record_workload("user_reads")
    try:
        results = query_user_reads(
            uid=uid,
            aid=request.args.get("aid"),
            limit=request.args.get("limit", type=int),
            offset=request.args.get("offset", type=int, default=0),
        )
        return jsonify({"count": len(results), "results": results})
    except mariadb.Error as e:
        return jsonify({"error": str(e)}), 500


# hadoop 
@app.get("/media/<path:file_path>")
def media(file_path):
    if not file_path.startswith("articles/"):
        abort(404)

    try:
        upstream = open_hdfs(file_path)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502

    headers = {}
    length = upstream.headers.get("Content-Length")
    if length:
        headers["Content-Length"] = length

    return Response(
        stream_with_context(upstream),
        content_type=upstream.headers.get_content_type(),
        headers=headers,
    )


@app.post("/users")
def create_user():
    return _run_mutation(mutations.create_user, status=201)


@app.put("/users/<uid>")
def update_user(uid):
    return _run_mutation(mutations.update_user, uid)


@app.post("/articles")
def create_article():
    return _run_mutation(mutations.create_article, status=201)


@app.put("/articles/<aid>")
def update_article(aid):
    return _run_mutation(mutations.update_article, aid)


@app.post("/reads")
def create_read():
    return _run_mutation(mutations.create_read, status=201)


@app.put("/reads/<read_id>")
def update_read(read_id):
    return _run_mutation(mutations.update_read, read_id)


# --- 4. Monitoring ----------------------------------------------------------
@app.route("/monitor")
def monitor():
    _record_workload("monitor")
    try:
        result = get_monitoring()

        # App-level workload counters (from Redis)
        app_workload = {}
        try:
            for key in cache.scan_iter("workload:*"):
                app_workload[key.split(":", 1)[1]] = int(cache.get(key) or 0)
        except redis.RedisError:
            pass
        result["app_workload"] = app_workload

        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.post("/admin/derived")
def admin_derived():
    try:
        be_read.populate_be_read()
        popular_rank.populate_popular_rank()
        return jsonify({"status": "ok"})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.get("/popular/<granularity>")
def popular(granularity):
    if granularity not in popular_rank.GRANULARITIES:
        return jsonify({
            "error": "granularity must be daily, weekly or monthly"
        }), 400

    try:
        return jsonify(popular_rank.get_top_articles(granularity))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
