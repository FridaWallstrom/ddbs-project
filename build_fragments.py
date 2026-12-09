#!/usr/bin/env python3

import ast
import shutil
from pathlib import Path

from fragmentation import get_article_frag, get_read_frag, get_user_frag

ROOT = Path(__file__).resolve().parent
INIT = ROOT / "db" / "init"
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

TABLES = {
    "user": (USER_COLUMNS, "01_user.sql"),
    "article": (ARTICLE_COLUMNS, "02_article.sql"),
    "user_read": (READ_COLUMNS, "03_user_read.sql"),
}

DDL_FILES = (
    "user.sql",
    "article.sql",
    "user_read.sql",
    "be_read.sql",
    "popular_rank.sql",
)

SCHEMA_REPLACEMENTS = {
    "`id` char(5)": "`id` varchar(10)",
    "`email` char(10)": "`email` varchar(128)",
    "`image` char(32)": "`image` varchar(255)",
}


def read_ddl(filename):
    text = (ROOT / filename).read_text(encoding="utf-8")
    return text.split("LOCK TABLES", 1)[0].rstrip() + "\n\n"


def iter_rows(filename):
    started = False
    with (ROOT / filename).open(encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not started:
                started = line.startswith("INSERT INTO")
                continue
            if not line or line.startswith(("LOCK", "UNLOCK")):
                continue
            line = line.rstrip(";").rstrip(",").strip()
            if line.startswith("("):
                yield list(ast.literal_eval(line))


class SqlWriter:
    def __init__(self, path, table, columns):
        self.table = table
        self.columns = columns
        self.rows = []
        self.count = 0
        self.handle = path.open("w", encoding="utf-8")

    @staticmethod
    def literal(value):
        if value is None:
            return "NULL"
        text = str(value).replace("\\", "\\\\").replace("'", "''")
        return f"'{text}'"

    def add(self, values):
        self.rows.append(values)
        self.count += 1
        if len(self.rows) == 1000:
            self.flush()

    def flush(self):
        if not self.rows:
            return
        columns = ", ".join(f"`{column}`" for column in self.columns)
        rows = ",\n".join(
            "(" + ", ".join(self.literal(value) for value in values) + ")"
            for values in self.rows
        )
        self.handle.write(
            f"INSERT INTO `{self.table}` ({columns}) VALUES\n{rows};\n"
        )
        self.rows.clear()

    def close(self):
        self.flush()
        self.handle.close()


def main():
    schema = "".join(read_ddl(name) for name in DDL_FILES)
    for old, new in SCHEMA_REPLACEMENTS.items():
        schema = schema.replace(old, new)
    shutil.rmtree(INIT, ignore_errors=True)

    writers = {}
    for dbms in DBMS_NAMES:
        target_dir = INIT / dbms
        target_dir.mkdir(parents=True)
        (target_dir / "00_schema.sql").write_text(schema, encoding="utf-8")
        for table, (columns, filename) in TABLES.items():
            writers[(dbms, table)] = SqlWriter(
                target_dir / filename, table, columns
            )

    uid_region = {}
    for values in iter_rows("user.sql"):
        row = dict(zip(USER_COLUMNS, values))
        uid_region[row["uid"]] = row["region"]
        writers[(get_user_frag(row), "user")].add(values)

    for values in iter_rows("article.sql"):
        row = dict(zip(ARTICLE_COLUMNS, values))
        for dbms in get_article_frag(row):
            writers[(dbms, "article")].add(values)

    for values in iter_rows("user_read.sql"):
        row = dict(zip(READ_COLUMNS, values))
        writers[(get_read_frag(row, uid_region), "user_read")].add(values)

    for writer in writers.values():
        writer.close()

    for dbms in DBMS_NAMES:
        print(dbms, {
            table: writers[(dbms, table)].count for table in TABLES
        })


if __name__ == "__main__":
    main()
