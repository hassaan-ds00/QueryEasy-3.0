"""VALIDATOR: every AI-written statement is checked here BEFORE it can touch the database."""
import re

import sqlglot
from sqlglot import exp

from app.config import (
    BLOCKED_FUNCTIONS, DDL_KINDS, DML_KINDS, MAX_ROWS, READ_KINDS, ROLE_KINDS,
    SAFE_IDENT, SENSITIVE_COLUMN_RE, SYSTEM_DBS, Checked, UnsafeQuery,
    _BLOCKED_TEXT, _SETOP, _STR_RE, is_sensitive,
)

#
# Step 1: basic text clean-up and blocking of obvious tricks:
#   - tidy spaces and remove the trailing ;
#   - more than one statement (a ; in the middle)  -> blocked
#   - comments (/* */, --, #) can hide commands     -> blocked
#   - dangerous words (OUTFILE, SLEEP(), ...)       -> blocked
def _prepare(sql: str) -> str:
    sql = re.sub(r"\s+", " ", sql.strip()).rstrip(";").strip()
    if not sql:
        raise UnsafeQuery("Empty statement.")
    skeleton = _STR_RE.sub("''", sql)
    if ";" in skeleton:
        raise UnsafeQuery("Only one statement is allowed.")
    if "/*" in skeleton or "--" in skeleton or "#" in skeleton:
        raise UnsafeQuery("Comments are not allowed.")
    if _BLOCKED_TEXT.search(skeleton):
        raise UnsafeQuery("That statement uses something that is not allowed.")
    return sql


# Step 2: let sqlglot read the SQL and build a "tree" of its parts,
# so we can inspect tables, columns and functions instead of guessing from text.
def _parse_one(sql: str):
    try:
        trees = [t for t in sqlglot.parse(sql, dialect="mysql") if t is not None]
    except sqlglot.errors.SqlglotError:
        raise UnsafeQuery("The SQL could not be understood. Try rephrasing.")
    if len(trees) != 1:
        raise UnsafeQuery("Only one statement is allowed.")
    return trees[0]


# Return the real table name if it exists in the schema, otherwise reject.
def _need_table(name: str, schema: dict) -> str:
    for t in schema:
        if t.lower() == name.lower():
            return t
    raise UnsafeQuery(f"Table '{name}' is not available.")


# Checks shared by SELECT/INSERT/UPDATE/DELETE/CREATE. It rejects statements that:
#   - call blocked functions
#   - use a table that is not in the schema, or another database
#   - mention a protected column name
#   - use SELECT * on a table that has hidden protected columns
def _tree_checks(tree, schema: dict, database: str, skip=()) -> set:
    """Shared checks: known tables only, no protected columns, no * over hidden columns."""
    for fn in tree.find_all(exp.Func):
        name = fn.name if isinstance(fn, exp.Anonymous) else fn.sql_name()
        if name.upper() in BLOCKED_FUNCTIONS:
            raise UnsafeQuery(f"Function {name.upper()} is not allowed.")
    lookup = {t.lower(): t for t in schema}
    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    used = set()
    for t in tree.find_all(exp.Table):
        n = t.name.lower()
        if n in ctes or n in skip:
            continue
        if t.db and t.db.lower() != database.lower():
            raise UnsafeQuery("Other databases are not allowed in this statement.")
        if n not in lookup:
            raise UnsafeQuery(f"Table '{t.name}' is not available.")
        used.add(lookup[n])
    for ident in tree.find_all(exp.Identifier):
        if is_sensitive(ident.name):
            raise UnsafeQuery(f"'{ident.name}' is a protected name.")
    for star in tree.find_all(exp.Star):
        if isinstance(star.parent, exp.Count):
            continue
        if any(schema[t]["hidden"] for t in used):
            raise UnsafeQuery("A table here has protected columns. List columns instead of *.")
    return used


# Checks for SELECT queries: must be a plain read, no INTO/locking,
# and a LIMIT is added (or lowered) so results never exceed MAX_ROWS.
# Returns the SQL REGENERATED from the parsed tree, so we run our clean version,
# not the raw text the AI wrote.
def _check_query(sql: str, schema: dict, database: str) -> str:
    tree = _parse_one(sql)
    if not isinstance(tree, (exp.Select, _SETOP)):
        raise UnsafeQuery("Only SELECT queries are allowed here.")
    if tree.find(exp.Into):
        raise UnsafeQuery("SELECT ... INTO is not allowed.")
    if tree.find(exp.Lock):
        raise UnsafeQuery("Locking reads are not allowed.")
    _tree_checks(tree, schema, database)
    limit = tree.args.get("limit")
    keep = False
    if limit is not None:
        try:
            keep = int(limit.expression.name) <= MAX_ROWS
        except (ValueError, AttributeError):
            keep = False
    if not keep:
        tree = tree.limit(MAX_ROWS)
    return tree.sql(dialect="mysql")


# Checks for INSERT / UPDATE / DELETE: the table must exist, UPDATE/DELETE need a WHERE
# (unless the admin ticked "ALL rows"), and INSERT must list its columns if the table
# has protected ones.
def _check_dml(sql, kind, schema, database, allow_all) -> Checked:
    tree = _parse_one(sql)
    cls = {"INSERT": exp.Insert, "UPDATE": exp.Update, "DELETE": exp.Delete}[kind]
    if not isinstance(tree, cls):
        raise UnsafeQuery(f"That {kind} could not be understood. Try rephrasing.")
    _tree_checks(tree, schema, database)
    node = tree.this.this if isinstance(tree.this, exp.Schema) else tree.this
    target = _need_table(node.name, schema)
    if kind in ("UPDATE", "DELETE") and not tree.args.get("where") and not allow_all:
        raise UnsafeQuery(f"{kind} needs a condition (for example: where id = 5). "
                          "To affect every row, tick 'Allow UPDATE/DELETE on ALL rows' in the sidebar.")
    if kind == "INSERT" and not isinstance(tree.this, exp.Schema) and schema[target]["hidden"]:
        raise UnsafeQuery("This table has protected columns. The INSERT must list its columns.")
    return Checked(tree.sql(dialect="mysql"), kind, target, "TABLE")


# Checks for CREATE: TABLE/VIEW (parsed), DATABASE and INDEX (strict patterns).
# CREATE USER / FUNCTION / TRIGGER and similar are rejected.
def _check_create(sql, schema, database) -> Checked:
    m = re.match(r"CREATE\s+(?:(?:TEMPORARY|UNIQUE)\s+)?(\w+)", sql, re.I)
    obj = m.group(1).upper() if m else ""
    if obj in ("TABLE", "VIEW"):
        tree = _parse_one(sql)
        if not isinstance(tree, exp.Create) or str(tree.args.get("kind", "")).upper() not in ("TABLE", "VIEW"):
            raise UnsafeQuery("That CREATE could not be understood. Try rephrasing.")
        node = tree.this.this if isinstance(tree.this, exp.Schema) else tree.this
        name = node.name
        if not SAFE_IDENT.match(name):
            raise UnsafeQuery("Use only letters, numbers and underscore in names.")
        _tree_checks(tree, schema, database, skip={name.lower()})
        return Checked(tree.sql(dialect="mysql"), "CREATE", name, obj)
    if obj in ("DATABASE", "SCHEMA"):
        m = re.fullmatch(r"CREATE\s+(?:DATABASE|SCHEMA)\s+(?:IF\s+NOT\s+EXISTS\s+)?`?(\w+)`?"
                         r"(?:\s+(?:DEFAULT\s+)?(?:CHARACTER\s+SET|CHARSET|COLLATE)\s*=?\s*\w+)*", sql, re.I)
        if not m or m.group(1).lower() in SYSTEM_DBS:
            raise UnsafeQuery("That database statement is not allowed.")
        return Checked(sql, "CREATE", m.group(1), "DATABASE")
    if obj == "INDEX":
        m = re.fullmatch(r"CREATE\s+(?:UNIQUE\s+)?INDEX\s+`?(\w+)`?\s+ON\s+`?(\w+)`?\s*\(([\w\s,`()]+)\)", sql, re.I)
        if not m or SENSITIVE_COLUMN_RE.search(m.group(3)):
            raise UnsafeQuery("That index statement is not allowed.")
        return Checked(sql, "CREATE", _need_table(m.group(2), schema), "INDEX")
    raise UnsafeQuery("Only CREATE TABLE, VIEW, INDEX and DATABASE are supported.")


# DROP / ALTER / TRUNCATE / RENAME: matched against STRICT patterns. Anything that does not
# fit exactly (like dropping two tables at once) is rejected. All of these are marked
# destructive, so the user must type CONFIRM before they run.
def _check_structure(kind, sql, schema) -> Checked:
    """DROP / ALTER / TRUNCATE / RENAME: strict patterns, all destructive."""
    if kind == "DROP":
        m = re.fullmatch(r"DROP\s+(TABLE|VIEW)\s+(?:IF\s+EXISTS\s+)?`?(\w+)`?", sql, re.I)
        if m:
            return Checked(sql, kind, _need_table(m.group(2), schema), m.group(1).upper(), True)
        m = re.fullmatch(r"DROP\s+(?:DATABASE|SCHEMA)\s+(?:IF\s+EXISTS\s+)?`?(\w+)`?", sql, re.I)
        if m and m.group(1).lower() not in SYSTEM_DBS:
            return Checked(sql, kind, m.group(1), "DATABASE", True)
        m = re.fullmatch(r"DROP\s+INDEX\s+`?(\w+)`?\s+ON\s+`?(\w+)`?", sql, re.I)
        if m:
            return Checked(sql, kind, _need_table(m.group(2), schema), "INDEX", True)
        raise UnsafeQuery("Only DROP TABLE, VIEW, INDEX or DATABASE of one object is supported.")
    if kind == "TRUNCATE":
        m = re.fullmatch(r"TRUNCATE\s+(?:TABLE\s+)?`?(\w+)`?", sql, re.I)
        if not m:
            raise UnsafeQuery("That TRUNCATE could not be understood.")
        return Checked(sql, kind, _need_table(m.group(1), schema), "TABLE", True)
    if kind == "RENAME":
        m = re.fullmatch(r"RENAME\s+TABLE\s+`?(\w+)`?\s+TO\s+`?(\w+)`?", sql, re.I)
        if not m:
            raise UnsafeQuery("Only RENAME TABLE old TO new is supported.")
        return Checked(sql, kind, _need_table(m.group(1), schema), "TABLE", True)
    m = re.match(r"ALTER\s+TABLE\s+`?(\w+)`?\s+(?:ADD|MODIFY|CHANGE|DROP|RENAME|ALTER)\b", sql, re.I)
    if not m:
        raise UnsafeQuery("Only ALTER TABLE ... ADD / MODIFY / CHANGE / DROP / RENAME is supported.")
    if SENSITIVE_COLUMN_RE.search(sql):
        raise UnsafeQuery("That change touches a protected column name.")
    return Checked(sql, kind, _need_table(m.group(1), schema), "TABLE", True)


# Only these SHOW commands are allowed (SHOW GRANTS and others are not).
_SHOW_RE = re.compile(
    r"SHOW\s+(?:FULL\s+)?(?:TABLES|DATABASES|SCHEMAS"
    r"|(?:COLUMNS|FIELDS|INDEX|INDEXES|KEYS)\s+FROM\s+`?\w+`?"
    r"|CREATE\s+TABLE\s+`?\w+`?|TABLE\s+STATUS|WARNINGS|ERRORS)(?:\s+LIKE\s+'[^']*')?", re.I)


# THE MAIN GATE. Input: the AI's SQL. Output: a Checked statement, or an UnsafeQuery error.
#   1. clean + scan the text
#   2. work out the statement type (first word)
#   3. make sure the user's ROLE is allowed to run that type
#   4. send it to the matching checker above
def validate_sql(sql: str, schema: dict, database: str, role: str, allow_all_rows: bool = False) -> Checked:
    """Return a Checked statement that is safe to run for this role, or raise UnsafeQuery."""
    sql = _prepare(sql)
    m = re.match(r"\(?\s*([A-Za-z]+)", sql)
    if not m:
        raise UnsafeQuery("That statement is not supported.")
    kw = m.group(1).upper()
    kind = {"WITH": "SELECT", "DESC": "DESCRIBE"}.get(kw, kw)
    if sql.startswith("("):
        kind = "SELECT"
    if kind not in READ_KINDS | DML_KINDS | DDL_KINDS:
        raise UnsafeQuery("That statement type is not supported (GRANT, SET, CALL, LOAD DATA and "
                          "similar are always blocked).")
    if kind not in ROLE_KINDS[role]:
        raise UnsafeQuery(f"Your role ({role}) cannot run {kind} statements. Ask an admin.")

    if kind == "SELECT":
        return Checked(_check_query(sql, schema, database), "SELECT")
    if kind == "EXPLAIN":
        rest = re.sub(r"^EXPLAIN\s+", "", sql, flags=re.I)
        if not re.match(r"(?:SELECT|WITH|\()", rest, re.I):
            raise UnsafeQuery("EXPLAIN works with SELECT queries only.")
        return Checked("EXPLAIN " + _check_query(rest, schema, database), "EXPLAIN")
    if kind == "SHOW":
        if not _SHOW_RE.fullmatch(sql):
            raise UnsafeQuery("That SHOW command is not supported.")
        for n in re.findall(r"(?:FROM|TABLE)\s+`?(\w+)`?", _STR_RE.sub("''", sql), re.I):
            if n.upper() != "STATUS":
                _need_table(n, schema)
        return Checked(sql, "SHOW")
    if kind == "DESCRIBE":
        m = re.fullmatch(r"(?:DESCRIBE|DESC)\s+`?(\w+)`?", sql, re.I)
        if not m:
            raise UnsafeQuery("Use: DESCRIBE table_name.")
        t = _need_table(m.group(1), schema)
        return Checked(f"DESCRIBE `{t}`", "DESCRIBE", t, "TABLE")
    if kind == "USE":
        m = re.fullmatch(r"USE\s+`?(\w+)`?", sql, re.I)
        if not m or m.group(1).lower() in SYSTEM_DBS:
            raise UnsafeQuery("That database cannot be selected.")
        return Checked(sql, "USE", m.group(1), "DATABASE")
    if kind in DML_KINDS:
        return _check_dml(sql, kind, schema, database, allow_all_rows)
    if kind == "CREATE":
        return _check_create(sql, schema, database)
    return _check_structure(kind, sql, schema)
