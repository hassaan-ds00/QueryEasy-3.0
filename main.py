"""
QueryEasy 3.0: plain English -> MySQL, all statement types, with safety.

Install: pip install -r requirements.txt
Setup files:  python main.py setup   (writes setup_mysql.sql and .env.example)
Run:  streamlit run main.py

SAFETY MODEL
- Roles: reader (SELECT/SHOW/DESCRIBE/EXPLAIN/USE), writer (+INSERT/UPDATE/DELETE),
  admin (+CREATE/ALTER/DROP/TRUNCATE/RENAME).
- FIRST ADMIN: the owner puts a secret QE_SETUP_TOKEN in the private .env file. Only someone who
  enters that token at registration can become the first admin. The token stops working as soon as
  an admin exists. Every later registration is a reader; admins promote users in Manage users.
- Each statement runs with the MINIMUM MySQL account it needs (read / write / admin).
- Data changes (INSERT/UPDATE/DELETE) run inside a transaction: preview, then Commit or Rollback.
- Structure changes (DROP/TRUNCATE/ALTER/RENAME) need typing CONFIRM.
- Always blocked: GRANT, REVOKE, SET, CALL, LOAD DATA, INTO OUTFILE, user management, system schemas.
- The AI only ever sees your question + table/column names, never row data.
- Passwords: every user can change their own (the old password is required); an admin can reset
  anyone else's. A change or reset logs that user out of every other open session.
- AI key: an admin pastes the client's OWN OpenAI key inside the app (sidebar > AI key).
  It is stored encrypted on this computer, never shown again, never logged. A key in .env still works.
"""
# ======================================================================
# HOW THE PROJECT IS ORGANIZED
#   main.py ................. app shell: login gate, sidebar, top bar, page routing (this file)
#   app/theme.py ............ colour themes + dashboard CSS
#   app/pages.py ............ Dashboard, AI Assistant, SQL Studio, Explorer, History, Users, Settings
#   app/config.py ........... settings, roles, allowed/blocked lists, error types
#   app/database.py ......... connect to MySQL, read table/column names
#   app/ai_engine.py ........ AI key storage + send your English request to the AI, get SQL back
#   app/sql_validator.py .... check the SQL is safe BEFORE it runs (most important!)
#   app/query_executor.py ... run the SQL (read / data change / structure change) + audit log
#   app/auth.py ............. register, login, roles, passwords (local SQLite file)
#   app/branding.py ......... logo helpers, splash screen, login-screen look
#   app/setup_templates.py .. built-in MySQL setup script and .env template
#
# THE FLOW OF ONE REQUEST:
#   English -> AI makes SQL -> validator checks it -> you review it ->
#   it runs -> you see the result (data changes can be undone first)
# ======================================================================

import os
import sys
import time

import streamlit as st

from app.auth import get_role, logout, render_auth
from app.branding import page_icon, show_splash, sidebar_logo_html
from app.config import DEFAULT_DB, PENDING_SECONDS, ROLE_LEVEL
from app.database import get_schema, list_databases
from app.pages import (
    ai_assistant, dashboard, explorer, history, mysql_error, settings, sql_studio, users,
)
from app.query_executor import discard_pending
from app.setup_templates import write_setup_files
from app.theme import DEFAULT_THEME, inject_theme

# (menu label, icon, who can see it)
NAV = [("Dashboard", "📊", "all"), ("AI Assistant", "✨", "all"), ("SQL Studio", "⌨️", "all"),
       ("Database Explorer", "🗄️", "all"), ("Query History", "🕘", "all"),
       ("User Management", "👥", "admin"), ("Settings", "⚙️", "all")]
PAGES = {"Dashboard": dashboard, "AI Assistant": ai_assistant, "SQL Studio": sql_studio,
         "Database Explorer": explorer, "Query History": history, "User Management": users, "Settings": settings}


def set_page(name: str):
    st.session_state["page"] = name


# The whole page. Streamlit re-runs this function from the top on EVERY click,
# so values that must survive between clicks are kept in st.session_state ("ss").
def main():
    st.set_page_config(page_title="QueryEasy", page_icon=page_icon(), layout="wide")
    show_splash()  # plays once per session, then the login screen takes over
    user = render_auth()  # login gate: nothing below runs until someone is logged in
    if not user:
        st.stop()
    ss = st.session_state
    role = get_role(user)  # from the server-side store
    inject_theme(ss.get("theme", DEFAULT_THEME))
    ss.setdefault("count", 0)
    ss.setdefault("page", "Dashboard")
    if ss["page"] == "User Management" and role != "admin":
        ss["page"] = "Dashboard"

    try:
        databases = list_databases(ROLE_LEVEL[role])
    except Exception as e:
        st.markdown('<div class="qe-pill"><span class="qe-dot off"></span>MySQL disconnected</div>', unsafe_allow_html=True)
        st.error(mysql_error(e))
        st.stop()
    if not databases:
        st.error("No databases are available for your MySQL account.")
        st.stop()
    if "_switch_db" in ss:
        ss["db"] = ss.pop("_switch_db")
    if ss.get("db") not in databases:
        ss["db"] = DEFAULT_DB if DEFAULT_DB in databases else databases[0]

    # ---- sidebar: logo, menu, user card ----
    with st.sidebar:
        st.markdown(sidebar_logo_html(), unsafe_allow_html=True)
        for name, icon, who in NAV:
            if who == "admin" and role != "admin":
                continue
            st.button(f"{icon}  {name}", key=f"nav_{name}", use_container_width=True, on_click=set_page, args=(name,),
                      type="primary" if ss["page"] == name else "secondary")
        st.markdown("---")
        st.markdown(f'<div style="display:flex;gap:.6rem;align-items:center"><div class="qe-av">{user[:1].upper()}</div>'
                    f'<div><b>{user}</b><br><span class="qe-role">{role.upper()}</span></div></div>', unsafe_allow_html=True)
        if st.button("↪  Logout", use_container_width=True):
            logout()
            st.rerun()

    # ---- top bar: database picker + MySQL status + user ----
    c1, c2, c3 = st.columns([3, 2, 3])
    database = c1.selectbox("Current Database", databases, key="db")
    c2.markdown('<div class="qe-top" style="justify-content:flex-start"><span class="qe-pill"><span class="qe-dot"></span>MySQL connected</span></div>',
                unsafe_allow_html=True)
    c3.markdown(f'<div class="qe-top"><span class="qe-pill"><span class="qe-av" style="width:24px;height:24px;font-size:.75rem">{user[:1].upper()}</span>{user}</span></div>',
                unsafe_allow_html=True)

    if ss.get("last_db") != database:  # switching database clears everything in flight
        discard_pending()
        for k in ("checked", "result"):
            ss.pop(k, None)
        ss["last_db"] = database
    pend = ss.get("pending")  # an unsaved data change older than PENDING_SECONDS is undone
    if pend and time.time() - pend["time"] > PENDING_SECONDS:
        discard_pending()
        st.warning("The unsaved change was rolled back because it waited too long.")
    try:
        schema = get_schema(database, ROLE_LEVEL[role])  # names only: what the AI may see
    except Exception as e:
        st.error(mysql_error(e))
        st.stop()

    ctx = {"user": user, "role": role, "database": database, "databases": databases, "schema": schema,
           "allow_all": False, "clear_schema": get_schema.clear}
    PAGES[ss["page"]](ctx)
    st.markdown('<div class="qe-foot"><span>Ready &nbsp;|&nbsp; QueryEasy 3.0 &nbsp;|&nbsp; Built for Smart Data Management</span>'
                '<span>Query • Analyze • Explore</span></div>', unsafe_allow_html=True)


# Entry point:
#   python main.py setup  -> writes the setup files
#   streamlit run main.py -> starts the app (main())
# QE_TEST=1 lets the test scripts import this file without starting the app.
if __name__ == "__main__" and sys.argv[1:2] == ["setup"]:
    write_setup_files()
elif os.getenv("QE_TEST") != "1":
    main()
