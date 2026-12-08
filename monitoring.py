"""Monitoring for the distributed data center.

For each DBMS reports:
  * status
  * managed data   -> row counts, data size, index size per table
  * workload       -> queries processed, uptime, connections
  * fragmentation  -> where each fragment is stored + predicate
"""

import mariadb
from database import get_connection

# Logical fragment -> predicate for each physical replica
FRAGMENTATION = {
    "user": {
        "dbms1": "region = 'Beijing'",
        "dbms2": "region = 'Hong Kong'",
    },
    "article": {
        "dbms1": "category = 'science'",
        "dbms2": "category = 'science' OR category = 'technology'",
    },
    "user_read": {
        "dbms1": "users with region = 'Beijing'",
        "dbms2": "users with region = 'Hong Kong'",
    },
    "be_read": {
        "dbms1": "category = 'science'",
        "dbms2": "category = 'science' OR category = 'technology'",
    },
    "popular_rank": {
        "dbms1": "temporalGranularity = 'daily'",
        "dbms2": "temporalGranularity = 'weekly' OR temporalGranularity = 'monthly'",
    },
}


def _snapshot(dbms):
    snap = {
        "dbms": dbms,
        "status": "unknown",
        "tables": {},
        "workload": {},
    }
    conn = None
    try:
        conn = get_connection(dbms)
        cur = conn.cursor()

        # 1. Liveness
        cur.execute("SELECT 1")
        cur.fetchone()
        snap["status"] = "healthy"

        # 2. Managed data: row counts + sizes
        cur.execute(
            """
            SELECT table_name, table_rows, data_length, index_length
            FROM information_schema.tables
            WHERE table_schema = DATABASE()
            ORDER BY table_name
            """
        )
        for name, rows, dlen, ilen in cur.fetchall():
            snap["tables"][name] = {
                "rows":        int(rows  or 0),
                "data_bytes":  int(dlen  or 0),
                "index_bytes": int(ilen  or 0),
            }

        # 3. Workload
        cur.execute("SHOW GLOBAL STATUS LIKE 'Questions'")
        row = cur.fetchone()
        snap["workload"]["queries_processed"] = int(row[1]) if row else 0

        cur.execute("SHOW GLOBAL STATUS LIKE 'Uptime'")
        row = cur.fetchone()
        snap["workload"]["uptime_seconds"] = int(row[1]) if row else 0

        cur.execute("SHOW GLOBAL STATUS LIKE 'Threads_connected'")
        row = cur.fetchone()
        snap["workload"]["connections"] = int(row[1]) if row else 0

        cur.close()
    except mariadb.Error as e:
        snap["status"] = f"unhealthy: {e}"
    finally:
        if conn:
            conn.close()
    return snap


def get_monitoring():
    servers = {dbms: _snapshot(dbms) for dbms in ("dbms1", "dbms2")}

    # Compose fragmentation -> location + amount
    fragmentation = {}
    for table, mapping in FRAGMENTATION.items():
        fragmentation[table] = {
            dbms: {
                "predicate":  predicate,
                "rows":       servers[dbms]["tables"].get(table, {}).get("rows", 0),
                "data_bytes": servers[dbms]["tables"].get(table, {}).get("data_bytes", 0),
                "index_bytes": servers[dbms]["tables"].get(table, {}).get("index_bytes", 0),
            }
            for dbms, predicate in mapping.items()
        }

    return {"servers": servers, "fragmentation": fragmentation}
