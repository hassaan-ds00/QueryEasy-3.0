"""PAGES: Dashboard, AI Assistant, SQL Studio, Database Explorer, Query History, User Management, Settings."""
import html
import json
import time
from datetime import datetime, timezone

import mysql.connector
import pandas as pd
import streamlit as st

from app.ai_engine import check_api_key, generate_sql, key_status, remove_api_key, save_api_key
from app.auth import IDLE_SECONDS, admin_reset_password, change_password, list_users, set_role
from app.config import (
    AUDIT_FILE, DB_HOST, DML_KINDS, MAX_QUERIES_PER_SESSION, MAX_QUESTION_CHARS, MAX_ROWS,
    PENDING_SECONDS, QUERY_TIMEOUT_MS, ROLE_LEVEL, ROLES, ConfigError, UnsafeQuery, risk_of,
)
from app.database import connect, schema_to_text
from app.query_executor import audit, begin_dml, discard_pending, run_ddl, run_read
from app.setup_templates import SETUP_SQL
from app.sql_validator import validate_sql
from app.theme import THEMES

esc = html.escape
RISK_TEXT = {
    "read": ("🟢", "Read only. Nothing is changed."),
    "write": ("🟡", "Changes data. You will see the effect first, then Commit or Rollback."),
    "admin": ("🔴", "Changes structure. This cannot be undone."),
}
EXAMPLES = ["Show all tables", "Top 5 customers", "Total sales by month", "Create a customers table"]


def mysql_error(e: Exception) -> str:
    if isinstance(e, mysql.connector.Error):
        return f"MySQL error {getattr(e, 'errno', '')}: {getattr(e, 'msg', str(e))}"
    if isinstance(e, ConfigError):
        return str(e)
    return "The database could not run this statement."


def go(page: str, question: str | None = None):
    """Switch page (used as a button callback). A question is sent to the AI Assistant and run."""
    st.session_state["page"] = page
    if question:
        st.session_state["ai_q"], st.session_state["autogen"] = question, True


def go_dash():
    """Dashboard 'Generate SQL' button: uses the text as it is at click time."""
    go("AI Assistant", st.session_state.get("dash_q", "").strip() or None)


def read_audit(user: str | None = None, limit: int = 500) -> list:
    """Audit entries that ran SQL (newest first). Admins pass user=None to see everyone's."""
    rows = []
    try:
        with open(AUDIT_FILE, encoding="utf-8") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("sql") and (user is None or e.get("user") == user):
                    rows.append(e)
    except FileNotFoundError:
        pass
    return rows[-limit:][::-1]


def ago(iso: str) -> str:
    try:
        s = (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds()
    except (ValueError, TypeError):
        return ""
    return ("just now" if s < 60 else f"{int(s // 60)} min ago" if s < 3600
            else f"{int(s // 3600)} h ago" if s < 86400 else f"{int(s // 86400)} d ago")


def chip(status: str) -> str:
    ok = status in ("ok", "committed")
    label = "Success" if ok else "Rolled back" if status == "rolled back" else "Failed"
    return f'<span class="qe-chip {"good" if ok else "bad"}">{label}</span>'


@st.cache_data(ttl=300, show_spinner=False)
def db_size_mb(database: str, level: str) -> str:
    try:
        conn = connect(level, database)
        try:
            cur = conn.cursor()
            cur.execute("SELECT SUM(data_length + index_length) FROM information_schema.tables "
                        "WHERE table_schema = %s", (database,))
            size = cur.fetchone()[0]
        finally:
            conn.close()
        return f"{float(size or 0) / 1048576:.2f} MB"
    except Exception:
        return "-"


# ------------------------------------------------------------------ shared request flow
def prepare(ctx: dict, question: str, make_raw):
    """Get SQL (from the AI or typed by hand), validate it for this role, keep the safe version."""
    ss = st.session_state
    discard_pending()
    ss.pop("checked", None)
    ss.pop("result", None)
    if ss["count"] >= MAX_QUERIES_PER_SESSION:
        st.warning("Session limit reached. Log out and in again to continue.")
        return
    user, db = ctx["user"], ctx["database"]
    try:
        ss["checked"] = validate_sql(make_raw(), ctx["schema"], db, ctx["role"], ctx["allow_all"])
        ss["question"] = question
        ss["count"] += 1
    except UnsafeQuery as e:
        audit(user, question, None, f"blocked: {e}", database=db)
        st.error(str(e))
    except ConfigError as e:  # no key, rejected key, or no credit
        audit(user, question, None, "ai not configured", database=db)
        st.error(str(e))
    except Exception:
        audit(user, question, None, "ai error", database=db)
        st.error("Something went wrong while contacting the AI. Try again.")


def ask_ai(ctx: dict, question: str):
    prepare(ctx, question, lambda: generate_sql(question, schema_to_text(ctx["schema"]), ctx["database"], ctx["role"]))


def review_and_results(ctx: dict):
    """Review the checked SQL, run it (read / data change / structure change), show the result."""
    ss, user, database = st.session_state, ctx["user"], ctx["database"]
    chk = ss.get("checked")
    if chk and not ss.get("pending"):
        with st.container(border=True):
            icon, note = RISK_TEXT[risk_of(chk.kind)]
            st.markdown(f'<div class="qe-h">{icon} {esc(chk.kind)} <span>· review</span></div>', unsafe_allow_html=True)
            st.caption(note)
            st.code(chk.sql, language="sql")
            q = ss.get("question", "")
            if chk.kind in {"SELECT", "SHOW", "DESCRIBE", "EXPLAIN"}:
                if st.button("▶ Run query", type="primary"):
                    try:
                        cols, rows = run_read(chk, database)
                        ss["result"] = (cols, rows)
                        audit(user, q, chk.sql, "ok", chk.kind, database, len(rows))
                    except Exception as e:
                        audit(user, q, chk.sql, "db error", chk.kind, database)
                        st.error(mysql_error(e))
            elif chk.kind == "USE":
                if st.button("Switch database", type="primary"):
                    audit(user, q, chk.sql, "ok", chk.kind, database)
                    ss["_switch_db"] = chk.target
                    ss.pop("checked", None)
                    st.rerun()
            elif chk.kind in DML_KINDS:
                if st.button("▶ Run (not saved yet)", type="primary"):
                    try:
                        conn, n = begin_dml(chk, database)
                        ss["pending"] = {"conn": conn, "sql": chk.sql, "rows": n, "time": time.time(),
                                         "question": q, "kind": chk.kind}
                        st.rerun()
                    except Exception as e:
                        audit(user, q, chk.sql, "db error", chk.kind, database)
                        st.error(mysql_error(e))
            else:  # structure changes: destructive ones need the user to type CONFIRM first
                go_on = True
                if chk.destructive:
                    go_on = st.text_input("Type CONFIRM to allow this change", key="confirm_box").strip() == "CONFIRM"
                if st.button("▶ Run (changes structure)", type="primary", disabled=not go_on):
                    try:
                        run_ddl(chk, database)
                        audit(user, q, chk.sql, "ok", chk.kind, database)
                        ctx["clear_schema"]()
                        ss.pop("checked", None)
                        ss["result"] = f"Done: {chk.kind} {chk.obj.lower()} {chk.target}."
                        st.rerun()
                    except Exception as e:
                        audit(user, q, chk.sql, "db error", chk.kind, database)
                        st.error(mysql_error(e))

    pend = ss.get("pending")
    if pend:  # unsaved data change: Commit = save for real, Rollback = undo completely
        with st.container(border=True):
            st.markdown('<div class="qe-h">🟡 Not saved yet</div>', unsafe_allow_html=True)
            st.code(pend["sql"], language="sql")
            st.warning(f"{pend['kind']} affected {pend['rows']} row(s). Choose within {PENDING_SECONDS} seconds.")
            c1, c2 = st.columns(2)
            if c1.button("✅ Commit (save)", type="primary"):
                try:
                    pend["conn"].commit()
                    audit(user, pend["question"], pend["sql"], "committed", pend["kind"], database, pend["rows"])
                    ss["result"] = f"Saved. {pend['rows']} row(s) changed."
                except Exception as e:
                    st.error(mysql_error(e))
                finally:
                    pend["conn"].close()
                    ss.pop("pending", None)
                    ss.pop("checked", None)
                st.rerun()
            if c2.button("↩️ Rollback (undo)"):
                audit(user, pend["question"], pend["sql"], "rolled back", pend["kind"], database)
                discard_pending()
                ss.pop("checked", None)
                ss["result"] = "Undone. Nothing was changed."
                st.rerun()

    res = ss.get("result")
    if res:
        with st.container(border=True):
            st.markdown('<div class="qe-h">📋 Results <span>panel</span></div>', unsafe_allow_html=True)
            if isinstance(res, str):
                st.success(res)
            else:
                cols, rows = res
                if rows:
                    df = pd.DataFrame(rows, columns=cols)
                    st.dataframe(df, use_container_width=True)
                    st.caption(f"{len(rows)} row(s). Results are capped at {MAX_ROWS}.")
                    st.download_button("⬇ Download CSV", df.to_csv(index=False).encode("utf-8"), "results.csv", "text/csv")
                else:
                    st.info("No rows found.")


def allow_all_box(ctx: dict):
    if ctx["role"] != "reader":
        st.checkbox("Allow UPDATE/DELETE on ALL rows", key="allow_all")
        ctx["allow_all"] = st.session_state.get("allow_all", False)


# ------------------------------------------------------------------ pages
def dashboard(ctx: dict):
    ss, user, db = st.session_state, ctx["user"], ctx["database"]
    log = read_audit(None if ctx["role"] == "admin" else user, 1000)
    done = sum(1 for e in log if e["status"] in ("ok", "committed"))
    st.markdown(
        f'<div class="qe-hero"><div><h2>👋 Welcome back, <span class="acc">{esc(user)}</span>!</h2>'
        '<p>Manage your databases, write SQL and explore data with ease.</p></div>'
        '<div class="qe-brand">QueryEasy<small>Your Smart Database Companion</small></div></div>'
        '<div class="qe-stats">'
        f'<div class="qe-stat"><div class="ic">🗄️</div><div><b>{len(ctx["databases"])}</b><span>Databases</span></div></div>'
        f'<div class="qe-stat"><div class="ic">📋</div><div><b>{len(ctx["schema"])}</b><span>Tables</span></div></div>'
        f'<div class="qe-stat"><div class="ic">▶️</div><div><b>{done}</b><span>Queries executed</span></div></div>'
        '<div class="qe-stat"><div class="ic">🛡️</div><div><b>ON</b><span>Validator &amp; roles active</span></div></div></div>',
        unsafe_allow_html=True)
    left, right = st.columns([3, 2])
    with left:
        with st.container(border=True):
            st.markdown('<div class="qe-h">✨ AI <span>Assistant</span></div>', unsafe_allow_html=True)
            st.caption('Ask in plain English, for example: "Show me all users" or "Total sales by month".')
            st.text_input("Ask a question", key="dash_q", max_chars=MAX_QUESTION_CHARS,
                              placeholder="Ask me a question in natural language...", label_visibility="collapsed")
            st.button("Generate SQL", type="primary", on_click=go_dash)
            st.caption("Quick examples")
            cols = st.columns(len(EXAMPLES))
            for c, ex in zip(cols, EXAMPLES):
                c.button(ex, key=f"ex_{ex}", on_click=go, args=("AI Assistant", ex), use_container_width=True)
    with right:
        with st.container(border=True):
            st.markdown('<div class="qe-h">🗄️ Database <span>Overview</span></div>', unsafe_allow_html=True)
            last = ago(log[0]["time"]) if log else "-"
            st.markdown(
                f'<div class="qe-kv"><span>Database name</span><b>{esc(db)}</b></div>'
                f'<div class="qe-kv"><span>Host</span><b>{esc(DB_HOST)}</b></div>'
                f'<div class="qe-kv"><span>Tables</span><b>{len(ctx["schema"])}</b></div>'
                f'<div class="qe-kv"><span>Size</span><b>{db_size_mb(db, ROLE_LEVEL[ctx["role"]])}</b></div>'
                f'<div class="qe-kv"><span>Last activity</span><b>{last}</b></div>', unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown('<div class="qe-h">🕘 Recent <span>Queries</span></div>', unsafe_allow_html=True)
        if log:
            body = "".join(f'<tr><td>{i}</td><td><code>{esc(e["sql"][:70])}</code></td><td>{ago(e["time"])}</td>'
                           f'<td>{chip(e["status"])}</td></tr>' for i, e in enumerate(log[:5], 1))
            st.markdown(f'<table class="qe-tbl"><tr><th>#</th><th>Query</th><th>Time</th><th>Status</th></tr>{body}</table>',
                        unsafe_allow_html=True)
        else:
            st.caption("No queries yet. Ask the AI Assistant something to get started.")
    st.markdown('<div class="qe-h">⚡ Quick <span>Actions</span></div>', unsafe_allow_html=True)
    a = st.columns(4)
    a[0].button("▶ Run SQL", on_click=go, args=("SQL Studio",), use_container_width=True)
    a[1].button("✨ Open AI Assistant", on_click=go, args=("AI Assistant",), use_container_width=True)
    a[2].button("🗄️ Browse Databases", on_click=go, args=("Database Explorer",), use_container_width=True)
    a[3].button("👥 Manage Users" if ctx["role"] == "admin" else "⚙️ Settings", use_container_width=True, on_click=go,
                args=("User Management" if ctx["role"] == "admin" else "Settings",))


def ai_assistant(ctx: dict):
    ss = st.session_state
    st.markdown('<div class="qe-h" style="font-size:1.3rem">✨ AI <span>Assistant</span></div>', unsafe_allow_html=True)
    st.caption("Only your request and table/column names go to the AI, never your data. "
               "Values you type in the request (like a name to insert) are sent too.")
    with st.container(border=True):
        question = st.text_area("Your request", key="ai_q", max_chars=MAX_QUESTION_CHARS, height=100,
                                placeholder="e.g. show orders with total between 100 and 500, sorted by date")
        allow_all_box(ctx)
        run = st.button("Generate SQL", type="primary")
        with st.expander("What the AI can see (names only)"):
            st.code(schema_to_text(ctx["schema"]) or "(no tables)")
    if run or ss.pop("autogen", False):
        ask_ai(ctx, question)
    review_and_results(ctx)


def sql_studio(ctx: dict):
    st.markdown('<div class="qe-h" style="font-size:1.3rem">⌨️ SQL <span>Studio</span></div>', unsafe_allow_html=True)
    st.caption("Write SQL yourself. It goes through the same safety checks as AI-written SQL, for your role.")
    with st.container(border=True):
        sql = st.text_area("SQL", key="studio_sql", height=150, placeholder="SELECT * FROM your_table")
        allow_all_box(ctx)
        if st.button("Validate & review", type="primary"):
            prepare(ctx, "(typed in SQL Studio)", lambda: sql)
    review_and_results(ctx)


def explorer(ctx: dict):
    schema, db, user = ctx["schema"], ctx["database"], ctx["user"]
    st.markdown('<div class="qe-h" style="font-size:1.3rem">🗄️ Database <span>Explorer</span></div>', unsafe_allow_html=True)
    if not schema:
        st.info("This database has no tables yet.")
        return
    left, right = st.columns([1, 3])
    table = left.radio("Tables", list(schema), label_visibility="collapsed")
    info = schema[table]
    with right:
        with st.container(border=True):
            st.markdown(f'<div class="qe-h">📋 {esc(table)} <span>· {len(info["columns"])} columns</span></div>', unsafe_allow_html=True)
            st.dataframe(pd.DataFrame([(c, t, "PK" if pk else "") for c, t, pk in info["columns"]],
                                      columns=["column", "type", "key"]), use_container_width=True, hide_index=True)
            for col, rt, rc in info["fks"]:
                st.caption(f"🔗 {col} → {rt}.{rc}")
            if info["hidden"]:
                st.caption(f"🔒 {info['hidden']} protected column(s) are hidden.")
            if info["columns"] and st.button("Preview 20 rows", type="primary"):
                cols = ", ".join(f"`{c}`" for c, _, _ in info["columns"])
                try:
                    chk = validate_sql(f"SELECT {cols} FROM `{table}` LIMIT 20", schema, db, ctx["role"])
                    names, rows = run_read(chk, db)
                    audit(user, "(preview)", chk.sql, "ok", "SELECT", db, len(rows))
                    st.dataframe(pd.DataFrame(rows, columns=names), use_container_width=True)
                except Exception as e:
                    st.error(str(e) if isinstance(e, UnsafeQuery) else mysql_error(e))


def history(ctx: dict):
    st.markdown('<div class="qe-h" style="font-size:1.3rem">🕘 Query <span>History</span></div>', unsafe_allow_html=True)
    admin = ctx["role"] == "admin"
    log = read_audit(None if admin else ctx["user"])
    find = st.text_input("Search", placeholder="Filter by request or SQL...", label_visibility="collapsed").strip().lower()
    rows = [e for e in log if find in (e["sql"] + " " + e.get("question", "")).lower()] if find else log
    if not rows:
        st.info("No queries to show.")
        return
    df = pd.DataFrame([{"Time": e["time"].replace("T", " ")[:19], "User": e["user"], "Database": e.get("db", ""),
                        "Type": e.get("kind", ""), "Request": e.get("question", ""), "SQL": e["sql"],
                        "Status": e["status"], "Rows": e.get("rows", 0)} for e in rows])
    if not admin:
        df = df.drop(columns=["User"])
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.caption("Result rows are never logged, only the request, the SQL and the outcome.")


def users(ctx: dict):
    user = ctx["user"]
    st.markdown('<div class="qe-h" style="font-size:1.3rem">👥 User <span>Management</span></div>', unsafe_allow_html=True)
    if ctx["role"] != "admin":
        st.warning("Only admins can manage users.")
        return
    rows = list_users()
    with st.container(border=True):
        st.dataframe(pd.DataFrame(rows, columns=["user", "role"]), use_container_width=True, hide_index=True)
    others = [u for u, _ in rows if u.lower() != user.lower()]
    if not others:
        st.info("No other users yet. New registrations appear here as Readers.")
        return
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown('<div class="qe-h">Change role</div>', unsafe_allow_html=True)
        target = st.selectbox("User", others)
        new_role = st.selectbox("New role", ROLES)
        if st.button("Update role", type="primary"):
            ok, text = set_role(user, target, new_role)
            (st.success if ok else st.error)(text)
    with c2, st.container(border=True):
        st.markdown('<div class="qe-h">Reset a user\'s password</div>', unsafe_allow_html=True)
        with st.form("reset_pw_form", clear_on_submit=True):
            reset_user = st.selectbox("User to reset", others, key="reset_user")
            reset_pw = st.text_input("New password (8+ chars, letters + numbers)", type="password", max_chars=128)
            go_reset = st.form_submit_button("Reset password", type="primary")
        if go_reset:
            ok, text = admin_reset_password(user, reset_user, reset_pw)
            (st.success if ok else st.error)(text)
            if ok:
                audit(user, "", None, f"password reset for {reset_user}", database=ctx["database"])


def settings(ctx: dict):
    ss, user, admin = st.session_state, ctx["user"], ctx["role"] == "admin"
    st.markdown('<div class="qe-h" style="font-size:1.3rem">⚙️ <span>Settings</span></div>', unsafe_allow_html=True)
    t_key, t_theme, t_pw, t_sec, t_sql = st.tabs(["🔑 AI key", "🎨 Theme", "🔒 Password", "🛡️ Security", "🛠 MySQL setup"])
    with t_key:
        if not admin:
            st.info("Only admins can change the AI key.")
        else:
            status = st.empty()
            with st.form("ai_key_form", clear_on_submit=True):
                new_key = st.text_input("Paste your OpenAI API key", type="password", max_chars=400)
                save = st.form_submit_button("Save key", type="primary")
            if save:
                ok, text = save_api_key(user, new_key)
                (st.success if ok else st.error)(text)
                audit(user, "", None, "ai key saved" if ok else "ai key save failed", database=ctx["database"])
            k1, k2 = st.columns(2)
            if k1.button("Test key", use_container_width=True):
                with st.spinner("Testing..."):
                    ok, text = check_api_key(user)
                (st.success if ok else st.error)(text)
            if k2.button("Remove key", use_container_width=True):
                ok, text = remove_api_key(user)
                (st.success if ok else st.error)(text)
                if ok:
                    audit(user, "", None, "ai key removed", database=ctx["database"])
            status.markdown(key_status())
            st.caption("The key is stored encrypted on this computer and is never shown again.")
    with t_theme:
        names = list(THEMES)
        st.selectbox("Colour theme", names, key="theme", index=names.index(ss.get("theme", names[0])))
        st.caption("The theme applies to this session.")
    with t_pw:
        with st.form("change_pw_form", clear_on_submit=True):
            old_pw = st.text_input("Current password", type="password", max_chars=128)
            new_pw = st.text_input("New password (8+ chars, letters + numbers)", type="password", max_chars=128)
            new_pw2 = st.text_input("Confirm new password", type="password", max_chars=128)
            change = st.form_submit_button("Change password", type="primary")
        if change:
            ok, text = change_password(user, old_pw, new_pw, new_pw2)
            (st.success if ok else st.error)(text)
            if ok:
                ss["login_at"] = time.time()  # this session stays logged in; all others end
                audit(user, "", None, "password changed", database=ctx["database"])
    with t_sec:
        st.table(pd.DataFrame([
            ("Your role", ctx["role"]), ("Max rows per result", MAX_ROWS), ("Query timeout (ms)", QUERY_TIMEOUT_MS),
            ("Unsaved change auto-undo (s)", PENDING_SECONDS), ("Auto logout (min)", IDLE_SECONDS // 60),
            ("Requests used this session", f"{ss.get('count', 0)} / {MAX_QUERIES_PER_SESSION}"),
        ], columns=["Setting", "Value"]))
    with t_sql:
        if admin:
            st.code(SETUP_SQL, language="sql")
        else:
            st.info("Only admins can see the MySQL setup script.")
