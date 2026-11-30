
import os
import mariadb

DB_CONFIG = {
    "user": os.getenv("DB_USER", "appuser"),
    "password": os.getenv("DB_PASSWORD", "app_password"),
    "database": os.getenv("DB_NAME", "distributed_db"),
    "port": 3306
}

DBMS_HOSTS = {
    "dbms1": os.getenv("DBMS1_HOST", "localhost"),
    "dbms2": os.getenv("DBMS2_HOST", "localhost")
}


def get_connection(dbms):
    if dbms not in DBMS_HOSTS:
        raise ValueError(f"Unknown DBMS: {dbms}")

    return mariadb.connect(
        host=DBMS_HOSTS[dbms],
        **DB_CONFIG
    )


def test_connections():
    for dbms in DBMS_HOSTS:
        conn = None

        try:
            conn = get_connection(dbms)
            cursor = conn.cursor()
            print(f"{dbms} connected successfully!")

            cursor.close()

        except:
            print(f"{dbms} connection failed")

        finally:
            if conn:
                conn.close()


if __name__ == "__main__":
    test_connections()
