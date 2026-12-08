import time

from database import get_connection
from fragmentation import get_be_read_frag

DBMS_LIST = ("dbms1", "dbms2")

AGGREGATE_SQL = """
SELECT
    aid,
    COUNT(*) AS readNum,
    GROUP_CONCAT(DISTINCT uid) AS readUidList,
    SUM(commentOrNot = '1') AS commentNum,
    GROUP_CONCAT(DISTINCT CASE WHEN commentOrNot = '1' THEN uid END) AS commentUidList,
    SUM(agreeOrNot = '1') AS agreeNum,
    GROUP_CONCAT(DISTINCT CASE WHEN agreeOrNot = '1' THEN uid END) AS agreeUidList,
    SUM(shareOrNot = '1') AS shareNum,
    GROUP_CONCAT(DISTINCT CASE WHEN shareOrNot = '1' THEN uid END) AS shareUidList
FROM user_read
GROUP BY aid
"""

INSERT_SQL = """
INSERT INTO be_read (
    id, timestamp, aid,
    readNum, readUidList,
    commentNum, commentUidList,
    agreeNum, agreeUidList,
    shareNum, shareUidList
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


def fetch_partial_aggregates(dbms):
    conn = get_connection(dbms)
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SET SESSION group_concat_max_len = 16777216")
        cursor.execute(AGGREGATE_SQL)
        return cursor.fetchall()
    finally:
        conn.close()


def merge_partial_aggregates(partials):
    merged = {}

    for rows in partials:
        for row in rows:
            aid = row["aid"]
            record = merged.get(aid)
            if record is None:
                record = merged[aid] = {
                    "readNum": 0,
                    "readUidList": [],
                    "commentNum": 0,
                    "commentUidList": [],
                    "agreeNum": 0,
                    "agreeUidList": [],
                    "shareNum": 0,
                    "shareUidList": [],
                }

            record["readNum"] += int(row["readNum"] or 0)
            record["commentNum"] += int(row["commentNum"] or 0)
            record["agreeNum"] += int(row["agreeNum"] or 0)
            record["shareNum"] += int(row["shareNum"] or 0)

            for field in ("read", "comment", "agree", "share"):
                value = row.get(f"{field}UidList")
                if value:
                    record[f"{field}UidList"].extend(str(value).split(","))

    return merged


def load_article_categories():
    conn = get_connection("dbms2")
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT aid, category FROM article")
        return {aid: category for aid, category in cursor.fetchall()}
    finally:
        conn.close()


def build_rows(merged, categories, timestamp):
    rows_by_dbms = {dbms: [] for dbms in DBMS_LIST}

    for aid, record in merged.items():
        if aid not in categories:
            raise ValueError(f"Missing category for article {aid}")

        targets = get_be_read_frag({"aid": aid}, categories)
        if not targets:
            raise ValueError(f"Unknown category for article {aid}")

        row = (
            f"b{aid}",
            timestamp,
            aid,
            record["readNum"],
            ",".join(record["readUidList"]),
            record["commentNum"],
            ",".join(record["commentUidList"]),
            record["agreeNum"],
            ",".join(record["agreeUidList"]),
            record["shareNum"],
            ",".join(record["shareUidList"]),
        )

        for target in targets:
            rows_by_dbms[target].append(row)

    return rows_by_dbms


def replace_be_read(dbms, rows):
    conn = get_connection(dbms)
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM be_read")
        for start in range(0, len(rows), 1000):
            cursor.executemany(INSERT_SQL, rows[start:start + 1000])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def populate_be_read():
    timestamp = int(time.time() * 1000)

    partials = [
        fetch_partial_aggregates(dbms)
        for dbms in DBMS_LIST
    ]
    merged = merge_partial_aggregates(partials)
    categories = load_article_categories()
    rows_by_dbms = build_rows(merged, categories, timestamp)

    for dbms in DBMS_LIST:
        replace_be_read(dbms, rows_by_dbms[dbms])
