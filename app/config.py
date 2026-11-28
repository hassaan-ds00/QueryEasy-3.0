"""
Settings, roles, allowed/blocked lists, shared error types and the Checked container.
Everything else in the app imports its settings from here. Secrets come from the .env file.
"""
import os
import re
from dataclasses import dataclass

from dotenv import load_dotenv
from sqlglot import exp

# Read the .env file so os.getenv(...) below can find your passwords and API key.
# Secrets live in .env, never inside the code.
load_dotenv()

# Where your MySQL server is (localhost = this same computer) and which database to open first.
# os.getenv("NAME", "default") means: use the value from .env, or the default if missing.
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DEFAULT_DB = os.getenv("DB_NAME", "")
# THREE MySQL accounts, from weakest to strongest. Each statement uses the weakest one it needs:
#   read  -> only SELECT        (safe for questions)
#   write -> INSERT/UPDATE/DELETE
#   admin -> CREATE/ALTER/DROP  (changes structure)
# Even if every other check failed, MySQL itself would refuse anything the account cannot do.
CREDS = {  # three MySQL accounts, from least to most powerful
    "read": (os.getenv("DB_USER"), os.getenv("DB_PASSWORD", "")),
    "write": (os.getenv("DB_RW_USER"), os.getenv("DB_RW_PASSWORD", "")),
    "admin": (os.getenv("DB_ADMIN_USER"), os.getenv("DB_ADMIN_PASSWORD", "")),
}
# If an account is not configured, which others may stand in for it?
# Example: for a read request, try the read account first, then write, then admin.
# A write request can never fall back to the read account (it could not do the job).
FALLBACK = {"read": ["read", "write", "admin"], "write": ["write", "admin"], "admin": ["admin"]}

# ---- Limits and options ----
# MODEL ............ which AI model writes the SQL (default: OpenAI gpt-6-luna)
# MAX_ROWS ......... never show more than this many result rows
# QUERY_TIMEOUT_MS . stop a SELECT that takes longer than this (milliseconds)
# MAX_QUESTION_CHARS the longest request a user may type
# AUDIT_FILE ....... log file of who asked what (no result data is ever logged)
# USERS_DB ......... local SQLite file that stores app users (separate from your MySQL)
# ADMIN_USERS ...... usernames from .env that are always admin
# PENDING_SECONDS .. an unsaved data change is undone automatically after this long
MODEL = os.getenv("QE_MODEL", "gpt-6-luna")
MAX_ROWS = int(os.getenv("QE_MAX_ROWS", "100"))
QUERY_TIMEOUT_MS = int(os.getenv("QE_TIMEOUT_MS", "5000"))
MAX_QUESTION_CHARS = 800
AUDIT_FILE = os.getenv("QE_AUDIT_FILE", "audit_log.jsonl")
USERS_DB = os.getenv("QE_USERS_DB", "users.db")
ADMIN_USERS = {u.strip().lower() for u in os.getenv("QE_ADMIN_USERS", "").split(",") if u.strip()}
# SETUP_TOKEN ...... secret from .env that lets the OWNER create the first admin (never shown in the app)
SETUP_TOKEN = os.getenv("QE_SETUP_TOKEN", "").strip()
MIN_SETUP_TOKEN = 16
MAX_QUERIES_PER_SESSION = 40
# AI key storage: the key an admin pastes in the app is saved ENCRYPTED in KEY_FILE.
# MASTER_FILE holds the secret used for that encryption (or set QE_MASTER_KEY in .env instead).
KEY_FILE = os.getenv("QE_KEY_FILE", "ai_key.enc")
MASTER_FILE = os.getenv("QE_MASTER_FILE", "master.key")
PENDING_SECONDS = 120  # an uncommitted data change is rolled back after this

# ---- Statement types, grouped by how risky they are ----
# READ  : only looks at data (safe)
# DML   : changes data inside tables (INSERT/UPDATE/DELETE)
# DDL   : changes the structure (tables/databases) - the most dangerous
READ_KINDS = {"SELECT", "SHOW", "DESCRIBE", "EXPLAIN", "USE"}
DML_KINDS = {"INSERT", "UPDATE", "DELETE"}
DDL_KINDS = {"CREATE", "ALTER", "DROP", "TRUNCATE", "RENAME"}
# Which statement types each ROLE may run.
# reader = look only | writer = look + change data | admin = everything above
# The "|" symbol joins two sets together.
ROLES = ["reader", "writer", "admin"]
ROLE_KINDS = {
    "reader": READ_KINDS,
    "writer": READ_KINDS | DML_KINDS,
    "admin": READ_KINDS | DML_KINDS | DDL_KINDS,
}
# Which MySQL account level matches each role (used to list databases and read the schema).
ROLE_LEVEL = {"reader": "read", "writer": "write", "admin": "admin"}

# MySQL's own internal databases. Users can never select, drop, or read these.
SYSTEM_DBS = {"mysql", "information_schema", "performance_schema", "sys"}
# A "safe identifier": only letters, numbers and underscore.
# Used to make sure table/column names cannot contain tricks like quotes or semicolons.
SAFE_IDENT = re.compile(r"^[A-Za-z0-9_]+$")
# Pattern for PROTECTED column names (password, token, cvv, ssn ...).
# Matching columns are hidden from the AI and blocked from every query.
# Long words match anywhere; short words (pin, hash) match only as whole parts,
# so "user_pin" is protected but "shipping" is not.
SENSITIVE_COLUMN_RE = re.compile(
    r"password|passwd|secret|token|api_?key|passport|cvv"
    r"|(^|_)(pass|pwd|hash|salt|otp|pin|ssn|cnic|iban|"
    r"card_?(no|num|number)|account_?(no|num|number))(_|$)",
    re.IGNORECASE,
)
# Whole tables you never want queried (set QE_HIDDEN_TABLES in .env, comma separated).
HIDDEN_TABLES = {t.strip().lower() for t in os.getenv("QE_HIDDEN_TABLES", "").split(",") if t.strip()}
# MySQL functions that can freeze the server, read files, or leak data. Always blocked.
BLOCKED_FUNCTIONS = {
    "SLEEP", "BENCHMARK", "LOAD_FILE", "GET_LOCK", "RELEASE_LOCK",
    "SYS_EXEC", "SYS_EVAL", "UPDATEXML", "EXTRACTVALUE", "MASTER_POS_WAIT",
}
# Finds text inside quotes ('...' or "..."). We blank these out before safety checks so a
# harmless value like 'C#' or 'a;b' is not mistaken for a comment or a second statement.
_STR_RE = re.compile(r"'(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.|\"\")*\"")
# A second line of defense: scan the raw text for dangerous words
# (INTO OUTFILE, LOAD DATA, SLEEP(), system schemas ...) even before parsing.
_BLOCKED_TEXT = re.compile(
    r"\b(?:OUTFILE|DUMPFILE|INFORMATION_SCHEMA|PERFORMANCE_SCHEMA)\b"
    r"|\b(?:LOAD_FILE|SLEEP|BENCHMARK|GET_LOCK|RELEASE_LOCK|SYS_EXEC|SYS_EVAL|UPDATEXML|EXTRACTVALUE)\s*\("
    r"|\bLOAD\s+DATA\b|\b(?:MYSQL|SYS)\s*\.",
    re.IGNORECASE,
)
# sqlglot renamed its UNION class in newer versions; this works with both old and new.
_SETOP = getattr(exp, "SetOperation", exp.Union)


# Our own error types. UnsafeQuery's message is safe to show to the user.
class UnsafeQuery(Exception):
    """Generated SQL failed a safety check (message is safe to show)."""


# Raised when a needed MySQL account is missing from .env.
class ConfigError(Exception):
    """A required MySQL account is not configured."""


# A small container for a checked statement. After validation we hand around this object:
#   sql         the exact SQL text that will run
#   kind        SELECT, INSERT, DROP ...
#   target      the table or database it touches
#   obj         TABLE / DATABASE / INDEX / VIEW
#   destructive True if it needs the user to type CONFIRM
@dataclass
class Checked:
    sql: str                 # the exact SQL that will run
    kind: str                # SELECT, INSERT, DROP, ...
    target: str = ""         # table or database it touches
    obj: str = ""            # TABLE / DATABASE / INDEX / VIEW
    destructive: bool = False


# True if a column/identifier name looks protected (see SENSITIVE_COLUMN_RE).
def is_sensitive(name: str) -> bool:
    return bool(SENSITIVE_COLUMN_RE.search(name))


# MySQL sometimes returns text as bytes. This turns bytes into normal text.
def _s(value):
    """information_schema may return bytes; always give text."""
    return value.decode() if isinstance(value, (bytes, bytearray)) else value


# Turns a statement type into a risk level: read (green), write (yellow), admin (red).
def risk_of(kind: str) -> str:
    return "read" if kind in READ_KINDS else "write" if kind in DML_KINDS else "admin"
