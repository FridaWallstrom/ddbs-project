from database import get_connection
from fragmentation import get_popular_rank_frag

DBMS_NAMES = ("dbms1", "dbms2")

WINDOWS_MS = {
    "daily": 24 * 60 * 60 * 1000,
    "weekly": 7 * 24 * 60 * 60 * 1000,
    "monthly": 30 * 24 * 60 * 60 * 1000,
}

GRANULARITIES = tuple(WINDOWS_MS)

READ_COUNTS_SQL = """
SELECT
    aid,
    COUNT(*) AS readNum
FROM user_read
WHERE CAST(timestamp AS UNSIGNED) >= %s
GROUP BY aid
"""

ARTICLE_DETAILS_SQL = """
SELECT
    b.aid,
    b.readNum,
    a.title,
    a.category,
    a.text,
    a.image,
    a.video
FROM be_read b
JOIN article a ON a.aid = b.aid
WHERE b.aid IN ({placeholders})
"""


def latest_read_timestamp():
    latest = []

    for dbms in DBMS_NAMES:
        conn = get_connection(dbms)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT MAX(CAST(timestamp AS UNSIGNED)) FROM user_read")
            row = cursor.fetchone()
            if row and row[0] is not None:
                latest.append(int(row[0]))
        finally:
            conn.close()

    if not latest:
        raise RuntimeError("user_read is empty")

    return max(latest)


def read_counts_in_window(start_timestamp):
    merged = {}

    for dbms in DBMS_NAMES:
        conn = get_connection(dbms)
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(READ_COUNTS_SQL, (start_timestamp,))
            rows = cursor.fetchall()
        finally:
            conn.close()

        for row in rows:
            aid = row["aid"]
            merged[aid] = merged.get(aid, 0) + int(row["readNum"] or 0)

    return merged


def save_popular_rank(granularity, aids, timestamp):
    target = get_popular_rank_frag({"temporalGranularity": granularity})
    if target not in DBMS_NAMES:
        raise RuntimeError(f"Unknown target for {granularity!r}")

    conn = get_connection(target)
    try:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM popular_rank WHERE temporalGranularity = %s",
            (granularity,),
        )
        cursor.execute(
            """
            INSERT INTO popular_rank
                (id, timestamp, temporalGranularity, articleAidList)
            VALUES (%s, %s, %s, %s)
            """,
            (granularity, timestamp, granularity, ",".join(aids)),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def populate_popular_rank():
    latest = latest_read_timestamp()

    for granularity, window_ms in WINDOWS_MS.items():
        counts = read_counts_in_window(latest - window_ms)
        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        aids = [aid for aid, _ in ranked[:5]]
        save_popular_rank(granularity, aids, latest)


def load_article_details(aids):
    if not aids:
        return {}

    placeholders = ", ".join(["%s"] * len(aids))
    sql = ARTICLE_DETAILS_SQL.format(placeholders=placeholders)

    conn = get_connection("dbms2")
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, tuple(aids))
        return {row["aid"]: row for row in cursor.fetchall()}
    finally:
        conn.close()


def article_file_paths(aid, row):
    base = f"/media/articles/article{aid}"

    text_name = row.get("text") or None
    image_names = [
        name for name in (row.get("image") or "").split(",") if name
    ]
    video_name = row.get("video") or None

    return {
        "text": f"{base}/{text_name}" if text_name else None,
        "images": [f"{base}/{name}" for name in image_names],
        "video": f"{base}/{video_name}" if video_name else None,
    }


def get_top_articles(granularity):
    target = get_popular_rank_frag({"temporalGranularity": granularity})
    conn = get_connection(target)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT timestamp, articleAidList
            FROM popular_rank
            WHERE temporalGranularity = %s
            ORDER BY timestamp DESC
            LIMIT 1
            """,
            (granularity,),
        )
        rank = cursor.fetchone()
    finally:
        conn.close()

    if rank is None:
        return {
            "granularity": granularity,
            "timestamp": None,
            "articles": [],
        }

    timestamp, aid_list = rank
    aids = [aid for aid in (aid_list or "").split(",") if aid][:5]
    details = load_article_details(aids)

    articles = []
    for aid in aids:
        row = details.get(aid)
        if row is None:
            continue

        articles.append({
            "aid": aid,
            "title": row.get("title"),
            "category": row.get("category"),
            "totalReadNum": int(row["readNum"] or 0),
            "files": article_file_paths(aid, row),
        })

    return {
        "granularity": granularity,
        "timestamp": int(timestamp),
        "articles": articles,
    }
