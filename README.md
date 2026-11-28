# QueryEasy 3.0

### AI-Powered Database Query Assistant

QueryEasy 3.0 is a Python-based database management application that helps users interact with databases using natural language.

Instead of writing SQL queries manually, users can describe what they want in simple English. The AI engine converts the request into an SQL query, which is then checked before execution.

The project combines Artificial Intelligence, Python, SQL, and database management in one application.

---

## 1. Project Overview

Working with databases often requires knowledge of SQL. QueryEasy aims to make database interaction easier by allowing users to communicate with their database using natural language.

**Example:**

A user asks:

> Show me all students whose marks are greater than 80.

The AI engine can generate an SQL query for that request. The application then validates the query and processes it through its database execution system.

### Main Goals

- Make database interaction easier.
- Convert natural-language questions into SQL queries.
- Provide a structured database management interface.
- Apply SQL validation before query execution.
- Support different user permission levels.
- Provide transaction controls for supported data modifications.

---

## 2. Key Features

### AI-Powered SQL Generation
Users can write questions in natural language, and the AI engine generates corresponding SQL queries.

### Database Connectivity
Connects to a MySQL database and allows users to work with database information.

### SQL Validation
Checks generated SQL queries before execution to help prevent unauthorized or unsupported operations.

### User Authentication
Provides user registration and login functionality.

### Role-Based Access Control
Organizes user permissions into three levels:

- **Reader:** For permitted read operations.
- **Writer:** For permitted read and data-modification operations.
- **Admin:** For administrative database operations.

Actual permissions depend on the application's configured rules.

### Transaction Management
Provides Commit and Rollback controls for supported data modifications, helping users review changes before confirming them.

### Modern User Interface
Uses a dark visual design with a clean layout, glass-style panels, and blue/cyan accents.

---

## 3. Technology Stack

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| Streamlit | Application interface |
| OpenAI API | AI-powered SQL generation |
| MySQL | Main database system |
| SQLGlot | SQL parsing and validation support |
| SQLite | Local application data storage |
| Pandas | Working with tabular data |
| Python-dotenv | Environment configuration |
| Cryptography | Encryption-related functionality |

---

## 4. Application Architecture

QueryEasy 3.0 uses a modular project structure. Different responsibilities are separated into individual Python modules.

```text
QueryEasy_3.0/
│
├── app/
│   ├── __init__.py
│   ├── ai_engine.py
│   ├── auth.py
│   ├── branding.py
│   ├── config.py
│   ├── database.py
│   ├── pages.py
│   ├── query_executor.py
│   ├── setup_templates.py
│   ├── sql_validator.py
│   └── theme.py
│
├── main.py
├── requirements.txt
├── .gitignore
└── README.md
```

*This is the intended module layout; the actual repository may contain additional files.*

### What Each Main File Does

| File | Responsibility |
|---|---|
| `main.py` | Application entry point |
| `ai_engine.py` | AI interaction and SQL generation |
| `auth.py` | User authentication and roles |
| `branding.py` | Application branding |
| `config.py` | Application configuration |
| `database.py` | Database connectivity |
| `pages.py` | Application pages and interface |
| `query_executor.py` | SQL execution and transaction handling |
| `setup_templates.py` | Setup-related templates |
| `sql_validator.py` | SQL validation |
| `theme.py` | Application styling |

---

## 5. How QueryEasy Works

The main workflow follows these steps:

1. **User Input:** The user enters a question in natural language.
2. **AI Processing:** The AI engine processes the question and generates an SQL query.
3. **SQL Validation:** The application checks the generated query against its validation rules.
4. **Permission Checking:** The application determines whether the user's role permits the requested operation.
5. **Query Execution:** The query executor processes an allowed query.
6. **Database Response:** MySQL returns the requested result or execution status.
7. **Result Display:** The application presents the output through its interface.

---

## 6. Security and Database Management

QueryEasy 3.0 includes security-oriented components designed to help manage database access and operations.

These include:

- User authentication.
- Role-based permission checks.
- SQL validation before execution.
- Separate database access levels.
- Commit and Rollback controls for supported data modifications.
- Confirmation requirements for certain administrative operations.
- Environment-based configuration for sensitive settings.

**Important:** Security depends on correct configuration, testing, and deployment. These features should not be considered a guarantee that the application is free from vulnerabilities.

---

## 7. Installation and Setup

### Requirements

- Python
- MySQL Server
- Git
- An OpenAI API key
- A Python IDE such as PyCharm

### Step 1: Clone the Repository

```bash
git clone https://github.com/hassaan-ds00/QueryEasy-3.0.git
```

### Step 2: Open the Project

```bash
cd QueryEasy-3.0
```

### Step 3: Create a Virtual Environment

```bash
python -m venv .venv
```

Activate it on Windows:

```bash
.venv\Scripts\activate
```

### Step 4: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 5: Configure Environment Variables

Create a local `.env` file using the variable names required by the application's configuration.

Add your own database connection settings and required API configuration.

**Never upload your `.env` file, passwords, API keys, or encryption keys to GitHub.**

### Step 6: Start the Application

```bash
streamlit run main.py
```

Follow the application's setup instructions to configure database access and create an account.

---

## 8. Project Status

**Version:** 3.0

**Development Stage:** Modular refactoring and improvement

QueryEasy 3.0 is being developed through a structured approach, with attention to:

- Modular software architecture.
- AI integration.
- Database management.
- Authentication and permissions.
- SQL validation.
- User experience.
- Testing and reliability.

---

## 9. Future Development

Potential areas for future improvement include:

- More database integrations.
- Improved SQL validation and security testing.
- Expanded AI capabilities.
- Automated testing.
- Improved query history and reporting.
- Performance optimization.
- Better documentation.

---

## 10. Author

**Project:** QueryEasy 3.0

**GitHub:** [hassaan-ds00](https://github.com/hassaan-ds00)

---
Initial Admin Setup

QueryEasy 3.0 uses an Admin Setup Token to authorize the creation of the first administrator account.

Step 1: Generate a secure token

Open your terminal and run:

python -c "import secrets; print(secrets.token_urlsafe(32))"

Step 2: Add the token to ".env"

Copy the generated token into your local ".env" file:

QE_SETUP_TOKEN=your_generated_token

Step 3: Keep it private

- Never share your setup token.
- Never upload your ".env" file to GitHub.
- Use a different token for each installation.
- Do not use the example placeholder as your real token.
-----

## 11. Disclaimer

QueryEasy 3.0 is a developing software project intended for learning, experimentation, and database interaction.

Always test database operations carefully and maintain backups of important data before executing modifications.

---

**QueryEasy 3.0 — Making Database Interaction Smarter with AI.**
