"""DATABASE: connect to MySQL and read table/column names (never row data)."""
import mysql.connector
import streamlit as st

from app.config import (
    CREDS, DB_HOST, DB_PORT, FALLBACK, HIDDEN_TABLES, SAFE_IDENT, SYSTEM_DBS,
    ConfigError, _s, is_sensitive,
)

# ================================================================== DATABASE
# Open a MySQL connection using the right account for the job.
#   level      : "read", "write" or "admin"
#   database   : which database to start in (None = none)
#   autocommit : True = every statement saves immediately.
#                False = changes wait until we call commit() or rollback().
def connect(level: str, database: str | None = None, autocommit: bool = True):
    for lv in FALLBACK[level]:
        user, pw = CREDS[lv]
        if user:
            return mysql.connector.connect(
                host=DB_HOST, port=DB_PORT, user=user, password=pw or "",
                database=database or None, connection_timeout=10, autocommit=autocommit)
    raise ConfigError(f"No MySQL account is configured for '{level}' operations. Check your .env.")


# List the databases this account can see, hiding MySQL's internal ones.
def list_databases(level: str) -> list[str]:
    conn = connect(level)
    try:
        cur = conn.cursor()
        cur.execute("SHOW DATABASES")
        return sorted(_s(r[0]) for r in cur.fetchall() if _s(r[0]).lower() not in SYSTEM_DBS)
    finally:
        conn.close()


# Read ONLY the names and types of tables and columns (the "schema"). No row data.
# This is the only information about your database that is ever sent to the AI.
# Protected columns are skipped, but we count them in "hidden" so we know a table has secrets.
def read_schema(conn, database: str) -> dict:
    """{table: {"columns": [(name, type, is_pk)], "fks": [...], "hidden": n}}. Names only."""
    cur = conn.cursor()
    cur.execute(
        "SELECT table_name, column_name, data_type, column_key FROM information_schema.columns "
        "WHERE table_schema = %s ORDER BY table_name, ordinal_position", (database,))
    schema = {}
    for table, col, dtype, key in cur.fetchall():
        table, col, dtype, key = _s(table), _s(col), _s(dtype), _s(key)
        if not (SAFE_IDENT.match(table) and SAFE_IDENT.match(col)) or table.lower() in HIDDEN_TABLES:
            continue
        entry = schema.setdefault(table, {"columns": [], "fks": [], "hidden": 0})
        if is_sensitive(col):
            entry["hidden"] += 1
            continue
        entry["columns"].append((col, dtype, key == "PRI"))
    cur.execute(
        "SELECT table_name, column_name, referenced_table_name, referenced_column_name "
        "FROM information_schema.key_column_usage "
        "WHERE table_schema = %s AND referenced_table_name IS NOT NULL", (database,))
    for table, col, rt, rc in cur.fetchall():
        table, col, rt, rc = _s(table), _s(col), _s(rt), _s(rc)
        if table in schema and rt in schema and not is_sensitive(col):
            schema[table]["fks"].append((col, rt, rc))
    cur.close()
    return schema


# Remember the schema for 5 minutes so we do not re-read it on every click.
# After a structure change we call get_schema.clear() to force a fresh read.
@st.cache_data(ttl=300, show_spinner=False)
def get_schema(database: str, level: str) -> dict:
    conn = connect(level, database)
    try:
        return read_schema(conn, database)
    finally:
        conn.close()


# Turn the schema into short text for the AI, e.g.  orders(id int PK, total decimal)
def schema_to_text(schema: dict) -> str:
    lines = []
    for table, info in schema.items():
        cols = ", ".join(f"{c} {t}{' PK' if pk else ''}" for c, t, pk in info["columns"])
        lines.append(f"{table}({cols})")
        for col, rt, rc in info["fks"]:
            lines.append(f"  FK {table}.{col} -> {rt}.{rc}")
    return "\n".join(lines)
