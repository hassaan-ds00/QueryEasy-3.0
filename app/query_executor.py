"""EXECUTION: run checked SQL (read / data change / structure change) and write the audit log."""
import json
from datetime import datetime, timezone

import streamlit as st

from app.config import AUDIT_FILE, MAX_QUESTION_CHARS, MAX_ROWS, QUERY_TIMEOUT_MS, Checked
from app.database import connect

# Run a read-only statement (SELECT/SHOW/DESCRIBE/EXPLAIN).
# The session is set to READ ONLY and given a time limit, as extra protection.
def run_read(chk: Checked, database: str):
    """SELECT / SHOW / DESCRIBE / EXPLAIN in a read-only session with a timeout."""
    conn = connect("read", database)
    try:
        cur = conn.cursor()
        cur.execute("SET SESSION TRANSACTION READ ONLY")
        cur.execute(f"SET SESSION MAX_EXECUTION_TIME = {int(QUERY_TIMEOUT_MS)}")
        cur.execute(chk.sql)
        cols = [d[0] for d in cur.description]
        return cols, cur.fetchmany(MAX_ROWS)
    finally:
        conn.close()


# Run INSERT/UPDATE/DELETE but DO NOT save yet. The connection stays open (autocommit off),
# so the user sees how many rows changed and then chooses Commit (save) or Rollback (undo).
def begin_dml(chk: Checked, database: str):
    """Run INSERT/UPDATE/DELETE inside an OPEN transaction. Caller must commit or roll back."""
    conn = connect("write", database, autocommit=False)
    try:
        cur = conn.cursor()
        cur.execute("SET SESSION innodb_lock_wait_timeout = 10")
        cur.execute(chk.sql)
        return conn, cur.rowcount
    except Exception:
        conn.close()
        raise


# Run a structure change with the admin account. MySQL saves these immediately - no undo.
def run_ddl(chk: Checked, database: str | None):
    """CREATE/ALTER/DROP/TRUNCATE/RENAME with the admin account (MySQL commits these itself)."""
    conn = connect("admin", database)
    try:
        conn.cursor().execute(chk.sql)
    finally:
        conn.close()


# Undo and close any unsaved data change. Called on logout, new request, or timeout.
def discard_pending():
    """Roll back and close any uncommitted data change."""
    pend = st.session_state.pop("pending", None)
    if pend:
        try:
            pend["conn"].rollback()
            pend["conn"].close()
        except Exception:
            pass


# Write one line to the audit log: time, user, request, SQL and outcome.
# Result rows are never written, so the log cannot leak your data.
def audit(user, question, sql, status, kind="", database="", rows=0):
    """Log who asked what and which SQL ran. NEVER log result rows."""
    entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "user": user,
             "db": database, "kind": kind, "question": question[:MAX_QUESTION_CHARS],
             "sql": sql, "status": status, "rows": rows}
    with open(AUDIT_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
