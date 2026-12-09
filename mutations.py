"""Insert and update operations with fragment-aware routing."""

import time
import uuid

from database import get_connection
from fragmentation import get_article_frag, get_read_frag, get_user_frag

DBMS_NAMES = ("dbms1", "dbms2")

USER_COLUMNS = [
    "timestamp", "id", "uid", "name", "gender", "email", "phone",
    "dept", "grade", "language", "region", "role", "preferTags",
    "obtainedCredits",
]
ARTICLE_COLUMNS = [
    "timestamp", "id", "aid", "title", "category", "abstract",
    "articleTags", "authors", "language", "text", "image", "video",
]
READ_COLUMNS = [
    "timestamp", "id", "uid", "aid", "readTimeLength",
    "agreeOrNot", "commentOrNot", "shareOrNot", "commentDetail",
]


def now():
    return str(int(time.time() * 1000))


def fetch_one(dbms, sql, params):
    conn = get_connection(dbms)
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, params)
        return cursor.fetchone()
    finally:
        conn.close()


def insert_row(dbms, table, columns, row):
    conn = get_connection(dbms)
    try:
        cursor = conn.cursor()
        names = ", ".join(f"`{column}`" for column in columns)
        marks = ", ".join(["?"] * len(columns))
        cursor.execute(
            f"INSERT INTO `{table}` ({names}) VALUES ({marks})",
            [row.get(column) for column in columns],
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def delete_rows(dbms, table, column, value):
    conn = get_connection(dbms)
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"DELETE FROM `{table}` WHERE `{column}` = ?", [value]
        )
        conn.commit()
    finally:
        conn.close()


def find_user(uid):
    for dbms in DBMS_NAMES:
        row = fetch_one(dbms, "SELECT * FROM user WHERE uid = ? LIMIT 1", [str(uid)])
        if row:
            return dbms, row
    return None, None


def find_article(aid):
    return fetch_one(
        "dbms2", "SELECT * FROM article WHERE aid = ? LIMIT 1", [str(aid)]
    )


def find_read(read_id):
    for dbms in DBMS_NAMES:
        row = fetch_one(
            dbms,
            "SELECT * FROM user_read WHERE id = ? LIMIT 1",
            [str(read_id)],
        )
        if row:
            return row
    return None


def user_region(uid):
    _, user = find_user(uid)
    if user is None:
        raise ValueError(f"user {uid} not found")
    return user["region"]


def merge_row(existing, data, columns):
    row = {column: (existing or {}).get(column) for column in columns}
    for column in columns:
        if column in data:
            row[column] = data[column]
    return row


def create_user(data):
    uid = data.get("uid")
    region = data.get("region")
    if uid is None or region is None:
        raise ValueError("uid and region are required")

    row = merge_row(None, data, USER_COLUMNS)
    row["uid"] = str(uid)
    row["region"] = region
    row["id"] = row["id"] or f"u{uid}"

    dbms = get_user_frag(row)
    if dbms not in DBMS_NAMES:
        raise ValueError("region must be Beijing or Hong Kong")

    insert_row(dbms, "user", USER_COLUMNS, row)
    return row


def update_user(data, uid):
    old_dbms, existing = find_user(uid)
    if existing is None:
        raise ValueError(f"user {uid} not found")

    row = merge_row(existing, data, USER_COLUMNS)
    row["uid"] = str(uid)
    row["id"] = row["id"] or f"u{uid}"

    dbms = get_user_frag(row)
    if dbms not in DBMS_NAMES:
        raise ValueError("region must be Beijing or Hong Kong")

    delete_rows(old_dbms, "user", "uid", str(uid))
    insert_row(dbms, "user", USER_COLUMNS, row)
    return row


def create_article(data):
    aid = data.get("aid")
    category = data.get("category")
    if aid is None or category is None:
        raise ValueError("aid and category are required")

    row = merge_row(None, data, ARTICLE_COLUMNS)
    row["aid"] = str(aid)
    row["category"] = category
    row["id"] = row["id"] or f"a{aid}"

    targets = get_article_frag(row)
    if not targets:
        raise ValueError("category must be science or technology")

    for dbms in targets:
        insert_row(dbms, "article", ARTICLE_COLUMNS, row)
    return row


def update_article(data, aid):
    existing = find_article(aid)
    if existing is None:
        raise ValueError(f"article {aid} not found")

    row = merge_row(existing, data, ARTICLE_COLUMNS)
    row["aid"] = str(aid)
    row["id"] = row["id"] or f"a{aid}"

    targets = get_article_frag(row)
    if not targets:
        raise ValueError("category must be science or technology")

    for dbms in DBMS_NAMES:
        delete_rows(dbms, "article", "aid", str(aid))
    for dbms in targets:
        insert_row(dbms, "article", ARTICLE_COLUMNS, row)
    return row


def create_read(data):
    uid = data.get("uid")
    aid = data.get("aid")
    if uid is None or aid is None:
        raise ValueError("uid and aid are required")

    uid = str(uid)
    aid = str(aid)
    region = user_region(uid)

    row = merge_row(None, data, READ_COLUMNS)
    row["uid"] = uid
    row["aid"] = aid
    row["id"] = row["id"] or f"x{uuid.uuid4().hex[:6]}"
    row["timestamp"] = row["timestamp"] or now()

    dbms = get_read_frag(row, {uid: region})
    if dbms not in DBMS_NAMES:
        raise ValueError("unknown user region")

    insert_row(dbms, "user_read", READ_COLUMNS, row)
    return row


def update_read(data, read_id):
    existing = find_read(read_id)
    if existing is None:
        raise ValueError(f"read {read_id} not found")

    row = merge_row(existing, data, READ_COLUMNS)
    row["id"] = str(read_id)
    row["uid"] = str(row["uid"])
    row["aid"] = str(row["aid"])
    row["timestamp"] = row["timestamp"] or now()

    region = user_region(row["uid"])
    dbms = get_read_frag(row, {row["uid"]: region})
    if dbms not in DBMS_NAMES:
        raise ValueError("unknown user region")

    for name in DBMS_NAMES:
        delete_rows(name, "user_read", "id", str(read_id))
    insert_row(dbms, "user_read", READ_COLUMNS, row)
    return row
