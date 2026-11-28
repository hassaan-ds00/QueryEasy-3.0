"""USER ACCOUNTS + LOGIN SCREEN: register, login, roles, passwords (stored in a local SQLite file)."""
import hashlib
import hmac
import html
import re
import secrets
import sqlite3
import time

import streamlit as st

from app.branding import CHECK, CSS, HERO, logo_uri
from app.config import ADMIN_USERS, MIN_SETUP_TOKEN, ROLES, SETUP_TOKEN, USERS_DB
from app.query_executor import discard_pending

# App users live in a local SQLite file (users.db), NOT in your MySQL.
# Passwords are never stored - only a salted scrypt hash, which cannot be reversed.
# After MAX_FAILS wrong passwords the account is locked for LOCK_SECONDS.
MAX_FAILS, LOCK_SECONDS = 5, 300
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
GENERIC_FAIL = "Wrong username or password."
_N, _R, _P, _LEN = 2 ** 14, 8, 1, 32


# Open the users file, create the table if needed, and add the "role" column to old files.
def _udb():
    c = sqlite3.connect(USERS_DB)
    c.execute(
        "CREATE TABLE IF NOT EXISTS users ("
        "username TEXT PRIMARY KEY COLLATE NOCASE, salt TEXT NOT NULL, pw_hash TEXT NOT NULL,"
        "fails INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0,"
        "role TEXT NOT NULL DEFAULT 'reader', pw_changed REAL NOT NULL DEFAULT 0, created REAL NOT NULL)")
    # Small key/value table: remembers that first-admin setup is finished + token guess counters.
    c.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    try:
        c.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'reader'")
    except sqlite3.OperationalError:
        pass  # column already exists
    try:  # time of the last password change (used to log out other sessions)
        c.execute("ALTER TABLE users ADD COLUMN pw_changed REAL NOT NULL DEFAULT 0")
    except sqlite3.OperationalError:
        pass  # column already exists
    return c


# Turn a password into a hash. "salt" is a random value so two equal passwords
# never produce the same hash. scrypt is deliberately slow to make guessing hard.
def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_N, r=_R, p=_P, dklen=_LEN)


# Password rules: 8+ characters, letters and numbers. Returns a message or None.
def password_problem(password: str) -> str | None:
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password needs letters and numbers."
    if len(password) > 128:
        return "Password is too long."
    return None


# ---- First-admin setup helpers ----
def _meta_get(c, key: str, default: str = "") -> str:
    row = c.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else default


def _meta_set(c, key: str, value: str) -> None:
    c.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))


# Setup is CLOSED forever once the first admin exists (flag in the database, or any admin row,
# which also covers databases created before this feature existed).
def _setup_closed(c) -> bool:
    if _meta_get(c, "setup_done"):
        return True
    return c.execute("SELECT 1 FROM users WHERE role = 'admin' LIMIT 1").fetchone() is not None


# True while the first admin has not been created yet (the only time the setup token works).
def setup_open() -> bool:
    with _udb() as c:
        return not _setup_closed(c)


# True if the owner put a long enough QE_SETUP_TOKEN in .env.
def setup_token_configured() -> bool:
    return len(SETUP_TOKEN) >= MIN_SETUP_TOKEN


# Check the token the owner typed. Returns an error message, or None if the token is valid.
#   - compared in constant time (no timing tricks)
#   - repeated wrong guesses lock token entry for a while (stops brute force)
def _check_setup_token(c, token: str) -> str | None:
    if not setup_token_configured():
        return (f"Setup is not ready. The owner must set QE_SETUP_TOKEN "
                f"({MIN_SETUP_TOKEN}+ characters) in the .env file and restart the app.")
    now = time.time()
    locked_until = float(_meta_get(c, "setup_locked_until", "0"))
    if locked_until > now:
        return f"Too many wrong tokens. Try again in {int((locked_until - now) // 60) + 1} min."
    if hmac.compare_digest(token.strip().encode("utf-8"), SETUP_TOKEN.encode("utf-8")):
        _meta_set(c, "setup_fails", "0")
        return None
    fails = int(_meta_get(c, "setup_fails", "0")) + 1
    if fails >= MAX_FAILS:
        _meta_set(c, "setup_locked_until", str(now + LOCK_SECONDS))
        fails = 0
    _meta_set(c, "setup_fails", str(fails))
    return "Invalid setup token."


# Create an account.
#   - No admin yet: ONLY the owner (valid setup token) can register, and becomes the first admin.
#     The token is then disabled for good.
#   - Admin exists: everyone becomes a reader (the token field is ignored). Admins promote people.
def register(username: str, password: str, confirm: str, setup_token: str = "") -> tuple[bool, str]:
    username = username.strip()
    if not USERNAME_RE.match(username):
        return False, "Username: 3-20 letters, numbers or underscore."
    problem = password_problem(password)
    if problem:
        return False, problem
    if password != confirm:
        return False, "Passwords do not match."
    salt = secrets.token_bytes(16)
    pw_hash = _hash(password, salt).hex()  # slow on purpose, so done BEFORE locking the database
    try:
        with _udb() as c:
            c.execute("BEGIN IMMEDIATE")  # lock: two people cannot both become the first admin
            first = not _setup_closed(c)
            if first:
                error = _check_setup_token(c, setup_token)
                if error:
                    return False, error  # the with-block still saves the wrong-guess counter
            c.execute("INSERT INTO users (username, salt, pw_hash, role, created) VALUES (?,?,?,?,?)",
                      (username, salt.hex(), pw_hash, "admin" if first else "reader", time.time()))
            if first:
                _meta_set(c, "setup_done", "1")  # the setup token is now disabled
    except sqlite3.IntegrityError:
        return False, "That username is taken."
    if first:
        return True, "Account created. You are the owner, so you are the Admin. The setup token is now disabled."
    return True, "Account created as a Reader. An admin can give you more access."


# Check username + password.
#   - unknown user and wrong password give the SAME message (so attackers cannot find names)
#   - hmac.compare_digest compares in constant time (prevents timing tricks)
#   - repeated failures lock the account
def login(username: str, password: str) -> tuple[bool, str]:
    username = username.strip()
    with _udb() as c:
        row = c.execute("SELECT salt, pw_hash, fails, locked_until FROM users WHERE username = ?",
                        (username,)).fetchone()
        if row is None:
            _hash(password, b"\x00" * 16)  # same time cost, so timing leaks nothing
            return False, GENERIC_FAIL
        salt_hex, stored_hex, fails, locked_until = row
        if locked_until > time.time():
            return False, f"Too many attempts. Try again in {int((locked_until - time.time()) // 60) + 1} min."
        if hmac.compare_digest(_hash(password, bytes.fromhex(salt_hex)).hex(), stored_hex):
            c.execute("UPDATE users SET fails = 0, locked_until = 0 WHERE username = ?", (username,))
            return True, "Welcome back!"
        fails += 1
        lock = time.time() + LOCK_SECONDS if fails >= MAX_FAILS else 0
        c.execute("UPDATE users SET fails = ?, locked_until = ? WHERE username = ?",
                  (0 if lock else fails, lock, username))
        return False, GENERIC_FAIL


# Return the username exactly as stored (so "ALICE" and "alice" are the same person).
def canonical_username(username: str) -> str:
    with _udb() as c:
        row = c.execute("SELECT username FROM users WHERE username = ?", (username.strip(),)).fetchone()
    return row[0] if row else username.strip()


# Find a user's role. Names listed in QE_ADMIN_USERS are always admin.
def get_role(username: str) -> str:
    if username.lower() in ADMIN_USERS:
        return "admin"
    with _udb() as c:
        row = c.execute("SELECT role FROM users WHERE username = ?", (username,)).fetchone()
    return row[0] if row and row[0] in ROLES else "reader"


# All users and their roles (shown to admins).
def list_users() -> list[tuple[str, str]]:
    with _udb() as c:
        names = [r[0] for r in c.execute("SELECT username FROM users ORDER BY username")]
    return [(n, get_role(n)) for n in names]


# Change someone's role. The admin check happens HERE on the server side,
# so a user cannot get admin rights by tampering with the web page.
def set_role(actor: str, target: str, role: str) -> tuple[bool, str]:
    """Only an admin may change roles, checked here on the server side, not in the UI."""
    if get_role(actor) != "admin":
        return False, "Only admins can change roles."
    if role not in ROLES:
        return False, "Unknown role."
    if target.lower() == actor.lower():
        return False, "You cannot change your own role."
    with _udb() as c:
        c.execute("UPDATE users SET role = ? WHERE username = ?", (role, target))
    return True, f"{target} is now {role}."


# Save a new password: a NEW random salt, a fresh hash, any lock cleared, and the change time
# remembered so every other open session of this user is logged out.
def _set_password(username: str, new_password: str) -> None:
    salt = secrets.token_bytes(16)
    new_hash = _hash(new_password, salt).hex()
    with _udb() as c:
        c.execute("UPDATE users SET salt = ?, pw_hash = ?, fails = 0, locked_until = 0, pw_changed = ? "
                  "WHERE username = ?", (salt.hex(), new_hash, time.time(), username))


# When did this user's password last change? (0 = never). Sessions older than this are logged out.
def get_pw_changed(username: str) -> float:
    with _udb() as c:
        row = c.execute("SELECT pw_changed FROM users WHERE username = ?", (username,)).fetchone()
    return float(row[0]) if row else 0.0


# Change your OWN password. The current password is required, and wrong tries count toward the
# same lock as login (so a stranger at an unlocked screen cannot guess it).
def change_password(username: str, old: str, new: str, confirm: str) -> tuple[bool, str]:
    ok, text = login(username, old)
    if not ok:
        return False, text if text.startswith("Too many") else "Your current password is wrong."
    if new == old:
        return False, "The new password must be different from the old one."
    problem = password_problem(new)
    if problem:
        return False, problem
    if new != confirm:
        return False, "The new passwords do not match."
    _set_password(username, new)
    return True, "Password changed. Your other open sessions were logged out."


# Admin resets someone ELSE's password (for example after they forgot it).
# The admin check happens HERE on the server side. The user is logged out everywhere.
def admin_reset_password(actor: str, target: str, new: str) -> tuple[bool, str]:
    if get_role(actor) != "admin":
        return False, "Only admins can reset passwords."
    if target.strip().lower() == actor.strip().lower():
        return False, "Use 'Change my password' for your own account."
    problem = password_problem(new)
    if problem:
        return False, problem
    with _udb() as c:
        row = c.execute("SELECT username FROM users WHERE username = ?", (target.strip(),)).fetchone()
    if row is None:
        return False, "That user does not exist."
    _set_password(row[0], new)
    return True, f"Password for {row[0]} was reset. Give them the new password; they must log in again."


# ==================================================================
# ANIMATED LOGIN / REGISTER
# ==================================================================
# IDLE_SECONDS: log the user out after this long without activity (30 minutes).
IDLE_SECONDS = 30 * 60  # auto logout after 30 minutes of inactivity


# Show a success or error box. html.escape stops any user text from being treated as HTML.
def _msg(text: str, good: bool):
    cls = "qe-good" if good else "qe-bad"
    st.markdown(f'<div class="qe-alert {cls}">{html.escape(text)}</div>',
                unsafe_allow_html=True)


# Clear everything about the current user: unsaved changes, results, login state.
def logout():
    discard_pending()
    for key in ("user", "last_active", "login_at", "checked", "result", "question", "count", "last_db"):
        st.session_state.pop(key, None)


# Draws the login/register window. Returns the username if already logged in,
# or None (after drawing the window) if not. main() stops when it gets None.
def render_auth() -> str | None:
    """Return the logged-in username, or draw the animated window and return None."""
    ss = st.session_state
    now = time.time()

    if ss.get("user"):
        if get_pw_changed(ss["user"]) > ss.get("login_at", 0):
            logout()
            ss["notice"] = "Your password was changed. Please log in again."
        elif now - ss.get("last_active", now) < IDLE_SECONDS:
            ss["last_active"] = now
            return ss["user"]
        else:
            logout()
            ss["notice"] = "Session expired. Please log in again."

    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(HERO.replace("__LOGO__", logo_uri()), unsafe_allow_html=True)
    if ss.get("notice"):
        _msg(ss.pop("notice"), good=False)

    tab_login, tab_register = st.tabs(["🔐 Login", "✨ Register"])

    # ---- Login tab: on success play the check animation, then reload into the app ----
    with tab_login:
        with st.form("login_form"):
            u = st.text_input("Username", key="login_u", max_chars=20)
            p = st.text_input("Password", type="password", key="login_p", max_chars=128)
            go = st.form_submit_button("Login")
        if go:
            ok, text = login(u, p)
            if ok:
                name = canonical_username(u)
                ss["user"], ss["last_active"], ss["login_at"] = name, time.time(), time.time()
                st.markdown(CHECK.format(name=html.escape(name)), unsafe_allow_html=True)
                time.sleep(1.4)  # let the check-mark animation play
                st.rerun()
            else:
                _msg(text, good=False)

    # ---- Register tab: validates the input, creates the account, shows balloons ----
    with tab_register:
        with st.form("register_form"):
            ru = st.text_input("Choose a username", key="reg_u", max_chars=20)
            rp = st.text_input("Password (8+ chars, letters + numbers)",
                               type="password", key="reg_p", max_chars=128)
            rc = st.text_input("Confirm password", type="password", key="reg_c", max_chars=128)
            rt = ""
            if setup_open():  # only while no admin exists; hidden for everyone afterwards
                st.caption("No admin exists yet. Only the application owner can create the first account.")
                rt = st.text_input("Owner setup token (from the .env file)", type="password",
                                   key="reg_t", max_chars=200)
            reg = st.form_submit_button("Create account")
        if reg:
            ok, text = register(ru, rp, rc, rt)
            _msg(text, good=ok)
            if ok:
                st.balloons()

    return None
