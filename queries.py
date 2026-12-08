"""Distributed query layer for the data center.

Fragmentation summary (see fragmentation.py / project spec):
- User       : region='Beijing'   -> dbms1
               region='Hong Kong' -> dbms2
- Article    : category='science'    -> dbms1 AND dbms2 (replicated)
               category='technology' -> dbms2
- user_read  : same allocation as User (follows the user's region, no replica)
- be_read    : same allocation as Article (replicated for science)
- popular_rank: daily -> dbms1, weekly|monthly -> dbms2
"""

import mariadb
from database import get_connection

DBMS_ALL = ["dbms1", "dbms2"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _rows_to_dicts(cursor):
    cols = [c[0] for c in cursor.description]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]


def _query_one_dbms(dbms, sql, params=None):
    """Run a parameterised query against one DBMS and return dicts."""
    params = params or []
    conn = get_connection(dbms)
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        rows = _rows_to_dicts(cur)
        cur.close()
        return rows
    finally:
        conn.close()


def _add_pagination(sql, limit, offset):
    if limit is not None:
        sql += " LIMIT %d OFFSET %d" % (int(limit), int(offset or 0))
    elif offset:
        # big number lets MySQL/MariaDB accept OFFSET without LIMIT
        sql += " LIMIT 18446744073709551615 OFFSET %d" % int(offset)
    return sql


# ---------------------------------------------------------------------------
# User queries (fragmented by region)
# ---------------------------------------------------------------------------
def _user_target_dbms(region):
    if region == "Beijing":
        return ["dbms1"]
    if region in ("Hong Kong", "HongKong", "HongKong"):
        return ["dbms2"]
    return DBMS_ALL


def query_users(uid=None, region=None, name=None, gender=None,
                dept=None, language=None, role=None,
                limit=None, offset=0):
    """Query users with/without conditions.

    If `region` is known we route to a single DBMS; otherwise both
    fragments are queried and merged.
    """
    targets = _user_target_dbms(region)
    results = []

    for dbms in targets:
        sql = "SELECT * FROM user WHERE 1=1"
        params = []
        if uid is not None:
            sql += " AND uid = ?";  params.append(str(uid))
        if region is not None:
            sql += " AND region = ?";  params.append(region)
        if name is not None:
            sql += " AND name = ?";  params.append(name)
        if gender is not None:
            sql += " AND gender = ?";  params.append(gender)
        if dept is not None:
            sql += " AND dept = ?";  params.append(dept)
        if language is not None:
            sql += " AND language = ?";  params.append(language)
        if role is not None:
            sql += " AND role = ?";  params.append(role)
        sql += " ORDER BY timestamp"
        sql = _add_pagination(sql, limit, offset)

        for row in _query_one_dbms(dbms, sql, params):
            row["_dbms"] = dbms          # where the fragment lives
            results.append(row)

    return results


# ---------------------------------------------------------------------------
# Article queries (fragmented + replicated)
# ---------------------------------------------------------------------------
def _article_target_dbms(category):
    if category == "technology":
        return ["dbms2"]                 # only lives on dbms2
    return DBMS_ALL                      # science lives on both; unknown -> both


def query_articles(aid=None, category=None, language=None,
                   author=None, title=None,
                   limit=None, offset=0):
    """Query articles with/without conditions.

    'science' articles are replicated on dbms1 AND dbms2, so results are
    deduplicated by `aid` before returning.
    """
    targets = _article_target_dbms(category)
    seen = set()
    results = []

    for dbms in targets:
        sql = "SELECT * FROM article WHERE 1=1"
        params = []
        if aid is not None:
            sql += " AND aid = ?";  params.append(str(aid))
        if category is not None:
            sql += " AND category = ?";  params.append(category)
        if language is not None:
            sql += " AND language = ?";  params.append(language)
        if author is not None:
            sql += " AND authors = ?";  params.append(author)
        if title is not None:
            sql += " AND title = ?";  params.append(title)
        sql += " ORDER BY timestamp"
        sql = _add_pagination(sql, limit, offset)

        for row in _query_one_dbms(dbms, sql, params):
            if row["aid"] in seen:       # drop the replica
                continue
            seen.add(row["aid"])
            row["_dbms"] = dbms
            results.append(row)

    return results


# ---------------------------------------------------------------------------
# User-Read join (User ⋈ Read ⋈ Article)
# ---------------------------------------------------------------------------
def _find_user(uid):
    """Locate a user. User is fragmented *without replica*, so it lives
    in exactly one DBMS."""
    for dbms in DBMS_ALL:
        rows = _query_one_dbms(
            dbms,
            "SELECT * FROM user WHERE uid = ? LIMIT 1",
            [str(uid)],
        )
        if rows:
            rows[0]["_dbms"] = dbms
            return rows[0]
    return None


def query_user_reads(uid, aid=None, limit=None, offset=0):
    """Return a user's reads joined with the user and article rows.

    Steps:
      1. Locate the user -> determines the DBMS holding the Read fragment.
      2. Fetch that user's Read records from the same DBMS.
      3. Fetch the referenced Article records from both DBMSs
         (science is replicated -> dedupe by aid).
      4. Join in the application layer and return.
    """
    user = _find_user(uid)
    if user is None:
        return []

    read_dbms = user["_dbms"]

    sql = "SELECT * FROM user_read WHERE uid = ?"
    params = [str(uid)]
    if aid is not None:
        sql += " AND aid = ?";  params.append(str(aid))
    sql += " ORDER BY timestamp"
    sql = _add_pagination(sql, limit, offset)

    reads = _query_one_dbms(read_dbms, sql, params)
    if not reads:
        return []

    aids = list({r["aid"] for r in reads})
    placeholders = ",".join(["?"] * len(aids))
    art_sql = f"SELECT * FROM article WHERE aid IN ({placeholders})"

    articles = {}
    for dbms in DBMS_ALL:                       # dedupe across replicas
        for row in _query_one_dbms(dbms, art_sql, aids):
            articles.setdefault(row["aid"], row)

    joined = []
    for r in reads:
        joined.append({
            "read":    r,
            "user":    user,
            "article": articles.get(r["aid"]),  # None if missing
        })
    return joined
