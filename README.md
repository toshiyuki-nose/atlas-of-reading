# Atlas of Reading

**Atlas of Reading** is a personal reading knowledge system that helps users **capture, organize, and revisit insights from any kind of book through themes**.

Rather than focusing only on books themselves, this project treats **themes and notes as the core axes for reflection**, allowing users to connect ideas across different books, time periods, and disciplines.

---

## Concept

> **Reading as a way to map the world.**

People do not understand the world through books alone.
They understand it through **ideas, themes, questions, and reflections**.

Atlas of Reading is designed to:

* Accept **any kind of book** — novels, non-fiction, academic books, essays, reports, and more
* Capture **personal insights, thoughts, and feelings** as notes
* Organize notes using **user-defined themes**
* Connect one note to **multiple themes**
* Revisit knowledge across different books through a common theme
* Build a personal map of knowledge over time

---

## Core Model

The central idea of Atlas of Reading is:

```text
Book
  ↓
Note
  ↓
Theme
```

* **Book** — the source of knowledge
* **Note** — the smallest unit of personal insight
* **Theme** — the axis used to connect and revisit knowledge across books

For example:

```text
FACTFULNESS
    │
    └── "Looking at the world through data"
              │
              ├── Education
              └── Climate Change
```

This allows users to later ask:

> What have I learned about "Education" across everything I have read?

---

## Current Status

### Backend v0.1

The core backend flow is now operational.

Users can currently:

* Register books
* Register themes
* Create reading notes
* Associate one note with multiple themes
* Retrieve books, themes, and notes
* Retrieve notes associated with a specific theme

The APIs have been tested through the FastAPI Swagger UI.

### Frontend v0.1

The local MVP uses:

* React
* Vite

Register books and themes, write notes with multiple themes, and revisit them by theme. See [local setup and isolated tests](docs/development.md), [design](docs/design.md), [plan](docs/plan.md), and [agent guidelines](AGENTS.md).

---

## Architecture Overview

```text
┌──────────────────────────┐
│ Frontend                 │
│ React + Vite             │
│ (Local MVP)              │
└────────────┬─────────────┘
             │
             │ HTTP / JSON
             ▼
┌──────────────────────────┐
│ Backend                  │
│ FastAPI                  │
│ SQLAlchemy               │
└────────────┬─────────────┘
             │
             │ SQL
             ▼
┌──────────────────────────┐
│ Database                 │
│ MySQL                    │
│ atlas_of_reading         │
└──────────────────────────┘
```

### Technology Stack

| Layer          | Technology                 |
| -------------- | -------------------------- |
| Frontend       | React + Vite               |
| Backend        | FastAPI                    |
| Database       | MySQL                      |
| DB Access      | SQLAlchemy                 |
| API Testing    | Swagger UI / OpenAPI       |
| Environment    | Python virtual environment |
| Development OS | Windows                    |

---

## Database Design Philosophy

Atlas of Reading is designed around several principles:

* **Themes are user-defined**, rather than based on a fixed taxonomy
* Books act as flexible sources of knowledge
* Notes represent the point where reading becomes personal knowledge
* A note can belong to multiple themes
* Many-to-many relationships reflect how ideas naturally overlap
* Application data is scoped using `user_id`
* Database constraints protect data integrity

---

## Database Structure

The current database contains eight tables.

```text
users
├── books
├── themes
└── notes

books
├── book_authors ── authors
├── book_themes  ── themes
└── notes

notes
└── note_themes ── themes
```

### Tables

| Table          | Purpose                                             |
| -------------- | --------------------------------------------------- |
| `users`        | Application users                                   |
| `books`        | Registered books                                    |
| `authors`      | Authors                                             |
| `themes`       | User-defined themes                                 |
| `notes`        | Reading insights and reflections                    |
| `book_authors` | Many-to-many relationship between books and authors |
| `book_themes`  | Many-to-many relationship between books and themes  |
| `note_themes`  | Many-to-many relationship between notes and themes  |

DDL files are maintained under `database/DDL/`.

---

## MySQL User Design

Database responsibilities are intentionally separated to reflect real-world operational practices.

| User          | Role                 | Purpose                                     |
| ------------- | -------------------- | ------------------------------------------- |
| `root`        | Server administrator | MySQL server and account administration     |
| `atlas_admin` | DB administrator     | Schema, indexes, constraints, and DDL       |
| `atlas_app`   | Application user     | Application CRUD operations                 |
| `atlas_ro`    | Read-only user       | Safe querying, analysis, and demonstrations |

### Design Principles

* Least privilege
* Separation of duties
* Application users do not receive unnecessary DDL privileges

The legacy Windows database and its three local Atlas accounts were retired after backup and recovery checks. The encrypted backup is retained. FastAPI now supports isolated MySQL development and test instances and disposable SQLite review sessions. Production is disabled.

---

## API

### Implemented Endpoints

| Method | Endpoint                   | Description                            |
| ------ | -------------------------- | -------------------------------------- |
| `GET`  | `/`                        | Application status                     |
| `GET`  | `/health`                  | Health check                           |
| `GET`  | `/themes`                  | Retrieve themes                        |
| `POST` | `/themes`                  | Create a theme                         |
| `GET`  | `/books`                   | Retrieve books                         |
| `POST` | `/books`                   | Create a book                          |
| `GET`  | `/notes`                   | Retrieve reading notes                 |
| `POST` | `/notes`                   | Create a note and associate themes     |
| `GET`  | `/themes/{theme_id}/notes` | Retrieve notes associated with a theme |

---

Both note lists include a `themes` array on each item. Each theme has an `id` and a `name`. Untagged notes return `[]`. Filtering by a theme keeps all of the matching note's themes visible.

## Example: Create a Reading Note

### Request

```http
POST /notes
X-Atlas-Environment: mysql-test
```

```json
{
  "book_id": 2,
  "location": "Chapter 2",
  "title": "Looking at the world through data",
  "content": "I felt that it is important to check the numbers rather than relying only on intuition.",
  "theme_ids": [1, 3]
}
```

### Response

```json
{
  "id": 2,
  "user_id": 1,
  "book_id": 2,
  "location": "Chapter 2",
  "title": "Looking at the world through data",
  "content": "I felt that it is important to check the numbers rather than relying only on intuition.",
  "book_title": "FACTFULNESS",
  "themes": [
    {
      "id": 1,
      "name": "Education"
    },
    {
      "id": 3,
      "name": "Climate Change"
    }
  ]
}
```

The backend inserts the note and its theme relationships within the same transaction.

---

## Example: Explore Knowledge by Theme

```http
GET /themes/1/notes
```

Conceptually:

```text
Education
│
├── FACTFULNESS
│   └── Looking at the world through data
│
├── Book B
│   └── Another insight
│
└── Book C
    └── Another reflection
```

This theme-centered exploration is one of the core experiences of Atlas of Reading.

---

## Project Structure

```text
atlas-of-reading/
│
├── backend/
│   ├── app/
│   │   ├── models/
│   │   ├── routers/
│   │   │   ├── books.py
│   │   │   ├── health.py
│   │   │   ├── notes.py
│   │   │   └── themes.py
│   │   ├── schemas/
│   │   │   ├── book.py
│   │   │   ├── note.py
│   │   │   └── theme.py
│   │   ├── services/
│   │   ├── db.py
│   │   ├── deps.py
│   │   └── main.py
│   │
│   ├── requirements.txt
│   ├── .env            # Not committed
│   └── .venv/          # Not committed
│
├── database/
│   └── DDL/
│       ├── tables/
│       │   ├── authors.sql
│       │   ├── books.sql
│       │   ├── book_authors.sql
│       │   ├── book_themes.sql
│       │   ├── notes.sql
│       │   ├── note_themes.sql
│       │   ├── themes.sql
│       │   └── users.sql
│       ├── user/
│       └── atlas_of_reading.sql
│
├── frontend/           # React + Vite
├── docs/
├── AGENTS.md
├── .gitignore
└── README.md
```

---

## Setup — Local Development

### 1. Create and activate the Python virtual environment

```powershell
cd backend

python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```powershell
pip install -r requirements.txt
```

### 3. Choose a local environment

Follow [the local runbook](docs/development.md) to start the existing test container.
FastAPI ignores legacy DB settings. Without an enabled environment, database routes return 503.

### 4. Start FastAPI

From the `backend` directory in a dedicated PowerShell window:

```powershell
$env:ATLAS_ENV = 'mysql-test'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check `GET /health/db` for `mysql-test`. For development start the separate dev container and use `mysql-dev`. Supply the confirmed environment in the `X-Atlas-Environment` header on every POST. For a disposable SQLite review use `test_mvp.py` instead.

### 5. Open Swagger UI

```text
http://127.0.0.1:8000/docs
```

### 6. Health Check

```text
GET /health
```

Expected response:

```json
{
  "status": "ok"
}
```

---

## Roadmap

See the [documentation index](docs/README.md), [prioritized backlog](docs/backlog.md) and [development roadmap](docs/roadmap.md). The checklists below describe the initial MVP. Use the [isolated review environment](docs/development.md) for trial entries.

### Backend v0.1

Core functionality is operational.

* [x] MySQL database design
* [x] Database user and privilege separation
* [x] Books API
* [x] Themes API
* [x] Notes API
* [x] Note-to-theme relationships
* [x] Transactional note creation
* [x] Theme-based note retrieval
* [x] Basic API error handling

Remaining cleanup:

* [x] Include theme information in `GET /notes` and `GET /themes/{theme_id}/notes`
* [ ] Standardize API error responses
* [ ] Add response models where appropriate
* [x] Add isolated router tests
* [ ] Add automated HTTP tests

### Frontend v0.1

* [x] Initialize React + Vite
* [x] Configure the Vite development proxy
* [x] Create application layout and navigation
* [x] Themes list
* [x] Theme detail
* [x] Books list
* [x] Note creation form
* [x] Connect frontend to FastAPI

### Future

* [ ] Authentication
* [ ] Update and delete operations
* [ ] Author management
* [ ] Search
* [ ] Reading history
* [ ] Data export
* [ ] AI-assisted theme suggestions
* [ ] Semantic / similar-note search
* [ ] Deployment

---

## Why This Project

Atlas of Reading is both:

* A **technical portfolio** demonstrating MySQL, relational database design, FastAPI, API design, and frontend/backend integration
* A **personal knowledge project** centered on reading, learning, and understanding the world

The project explores how technology can support not only efficiency, but also **reflection, learning, and long-term knowledge accumulation**.
