"""Built-in setup files: the MySQL account script and the .env template. Write them with: python main.py setup"""

# The MySQL setup script and the .env template are stored here so the app can show or write them.
# Create them on disk with:  python main.py setup
SETUP_SQL = r"""-- Run once as a MySQL admin. Replace your_database and every password.
-- Three accounts = three safety levels. QueryEasy uses the weakest one that works.

-- 1) READER: SELECT / SHOW / DESCRIBE / EXPLAIN
CREATE USER 'queryeasy_ro'@'localhost' IDENTIFIED BY 'CHANGE_ME_1'
  WITH MAX_QUERIES_PER_HOUR 1000 MAX_USER_CONNECTIONS 5;
GRANT SELECT ON your_database.* TO 'queryeasy_ro'@'localhost';

-- 2) WRITER: INSERT / UPDATE / DELETE (no structure changes)
CREATE USER 'queryeasy_rw'@'localhost' IDENTIFIED BY 'CHANGE_ME_2'
  WITH MAX_USER_CONNECTIONS 5;
GRANT SELECT, INSERT, UPDATE, DELETE ON your_database.* TO 'queryeasy_rw'@'localhost';

-- 3) ADMIN: CREATE / ALTER / DROP / TRUNCATE / RENAME / INDEX
CREATE USER 'queryeasy_admin'@'localhost' IDENTIFIED BY 'CHANGE_ME_3'
  WITH MAX_USER_CONNECTIONS 3;
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, REFERENCES, CREATE VIEW
  ON your_database.* TO 'queryeasy_admin'@'localhost';

-- Optional: let admins create NEW databases (limit them to a name pattern for safety)
-- GRANT ALL PRIVILEGES ON `qe\_%`.* TO 'queryeasy_admin'@'localhost';
-- GRANT SELECT ON `qe\_%`.* TO 'queryeasy_ro'@'localhost';
-- GRANT SELECT, INSERT, UPDATE, DELETE ON `qe\_%`.* TO 'queryeasy_rw'@'localhost';

FLUSH PRIVILEGES;

-- Never grant: GRANT OPTION, FILE, SUPER, PROCESS, or ALL on *.*
-- Check: SHOW GRANTS FOR 'queryeasy_admin'@'localhost';
"""

# Template for the .env file (copy to .env and fill in your passwords and API key).
ENV_TEMPLATE = r"""# Copy to .env and fill in. NEVER share or upload .env.
# Optional: instead of this line, an admin can paste the key inside the app (sidebar > AI key).
OPENAI_API_KEY=your_api_key_here

DB_HOST=localhost
DB_PORT=3306
DB_NAME=your_database

# Reader account (required)
DB_USER=queryeasy_ro
DB_PASSWORD=CHANGE_ME_1
# Writer account (INSERT/UPDATE/DELETE). Leave empty to disable data changes.
DB_RW_USER=queryeasy_rw
DB_RW_PASSWORD=CHANGE_ME_2
# Admin account (CREATE/ALTER/DROP...). Leave empty to disable structure changes.
DB_ADMIN_USER=queryeasy_admin
DB_ADMIN_PASSWORD=CHANGE_ME_3

# FIRST ADMIN (required once). Make up a long random secret and keep it private.
# Generate one:  python -c "import secrets; print(secrets.token_urlsafe(32))"
# Enter it on the Register tab when you create the FIRST account. It stops working once an admin
# exists. Never share it; you may delete this line afterwards.
QE_SETUP_TOKEN=paste_a_long_random_secret_here

# Optional
# QE_ADMIN_USERS=hassaan_1,other_name   (always admin in the app)
# QE_MODEL=gpt-6-luna
# QE_MAX_ROWS=100
# QE_HIDDEN_TABLES=users_auth,payments
# QE_MASTER_KEY=any_long_random_text   (secret that encrypts the saved AI key; default: file master.key)
"""


# Writes setup_mysql.sql and .env.example in the folder where the command is run.
def write_setup_files():
    for name, text in (("setup_mysql.sql", SETUP_SQL), (".env.example", ENV_TEMPLATE)):
        with open(name, "w", encoding="utf-8") as f:
            f.write(text)
        print("written:", name)
