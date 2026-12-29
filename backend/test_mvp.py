"""Isolated router tests. Run from backend with python -m unittest test_mvp."""
import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

with patch.dict(os.environ, DB_USER="test", DB_PASSWORD="test", DB_NAME="test",
                DB_HOST="127.0.0.1", DB_PORT="1", PYTHON_DOTENV_DISABLED="1"):
    from app.deps import get_db
    from app.main import app
    from app.routers import books, notes, themes
    from app.schemas.book import BookCreate
    from app.schemas.note import NoteCreate
    from app.schemas.theme import ThemeCreate


def memory_db():
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        for statement in (
            "CREATE TABLE books (id INTEGER PRIMARY KEY, user_id, title, subtitle, "
            "isbn, language, published_year, category, created_at, updated_at)",
            "CREATE TABLE themes (id INTEGER PRIMARY KEY, user_id, name, description, "
            "color, created_at, UNIQUE(user_id, name))",
            "CREATE TABLE notes (id INTEGER PRIMARY KEY, user_id, book_id, location, "
            "title, content, created_at, updated_at)",
            "CREATE TABLE note_themes (note_id, theme_id, PRIMARY KEY(note_id, theme_id))",
        ):
            conn.execute(text(statement))
    return engine


class ReadingTest(unittest.TestCase):
    def setUp(self):
        engine = memory_db()
        self.addCleanup(engine.dispose)
        self.db = Session(engine)
        self.addCleanup(self.db.close)

    def test_cross_book(self):
        db = self.db
        a, b = [themes.create_theme(ThemeCreate(name=n), db)["id"] for n in ("学び", "社会")]
        for title, ids in [("A", [a, b, a]), ("B", [a]), ("C", [])]:
            book = books.create_book(BookCreate(title=title), db)
            note = notes.create_note(NoteCreate(book_id=book["id"], content=title, theme_ids=ids), db)
            self.assertEqual(len(note["themes"]), len(set(ids)))
        tags = [{"id": a, "name": "学び"}, {"id": b, "name": "社会"}]
        items = notes.list_notes(db)["items"]
        self.assertEqual([n["book_title"] for n in items], ["C", "B", "A"])
        self.assertEqual([n["themes"] for n in items], [[], tags[:1], tags])
        filtered = themes.list_notes_by_theme(a, db)
        self.assertEqual(filtered["theme"]["id"], a)
        self.assertEqual(filtered["items"], items[1:])
        self.assertEqual(themes.list_notes_by_theme(b, db)["items"], items[2:])

    def test_empty_lists(self):
        db = self.db
        unused = themes.create_theme(ThemeCreate(name="未使用"), db)["id"]
        self.assertEqual(notes.list_notes(db)["items"], [])
        notes.create_note(NoteCreate(content="未分類"), db)
        self.assertEqual(themes.list_notes_by_theme(unused, db)["items"], [])

    def test_list_excludes_foreign_notes_and_themes(self):
        db = self.db
        db.execute(text("INSERT INTO themes (id, user_id, name) VALUES "
                        "(1, 1, 'mine'), (2, 2, 'other')"))
        db.execute(text("INSERT INTO notes (id, user_id, content) VALUES "
                        "(1, 1, 'A'), (2, 2, 'B'), (3, 1, 'C')"))
        db.execute(text("INSERT INTO note_themes VALUES (1, 1), (1, 2), (2, 1), (3, 2)"))
        items = notes.list_notes(db)["items"]
        self.assertEqual([(n["content"], n["themes"]) for n in items],
                         [("C", []), ("A", [{"id": 1, "name": "mine"}])])
        self.assertEqual(themes.list_notes_by_theme(1, db)["items"], items[1:])
        with self.assertRaises(HTTPException) as caught:
            themes.list_notes_by_theme(2, db)
        self.assertEqual(caught.exception.status_code, 404)

    def test_list_query_count_is_constant(self):
        db = self.db
        theme_id = themes.create_theme(ThemeCreate(name="A"), db)["id"]
        statements = []
        event.listen(db.get_bind(), "before_cursor_execute",
                     lambda *args: statements.append(args[2]))
        for count in (1, 20):
            for _ in range(count):
                notes.create_note(NoteCreate(content="text", theme_ids=[theme_id]), db)
            statements.clear()
            notes.list_notes(db)
            self.assertEqual(len(statements), 1)
            statements.clear()
            themes.list_notes_by_theme(theme_id, db)
            self.assertEqual(len(statements), 2)

    def test_foreign_references(self):
        db = self.db
        db.execute(text("INSERT INTO themes (id, user_id) VALUES (1, 2)"))
        db.execute(text("INSERT INTO books (id, user_id) VALUES (1, 2)"))
        db.commit()
        for args in ({"book_id": 1}, {"theme_ids": [1]}):
            with self.assertRaises(HTTPException) as caught:
                notes.create_note(NoteCreate(content="test", **args), db)
            self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(notes.list_notes(db)["items"], [])

    def test_duplicate_theme(self):
        theme = ThemeCreate(name="private-name")
        themes.create_theme(theme, self.db)
        with self.assertRaises(HTTPException) as caught:
            themes.create_theme(theme, self.db)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertNotIn(theme.name, caught.exception.detail)

    def test_rollback(self):
        db = self.db
        theme = themes.create_theme(ThemeCreate(name="A"), db)
        db.execute(text("CREATE TRIGGER fail BEFORE INSERT ON note_themes "
                        "BEGIN SELECT RAISE(ABORT, 'test'); END"))
        with self.assertRaises(HTTPException):
            notes.create_note(NoteCreate(content="x", theme_ids=[theme["id"]]), db)
        self.assertEqual(notes.list_notes(db)["items"], [])


if __name__ == "__main__":
    import uvicorn

    demo = memory_db()

    def demo_session():
        with Session(demo) as db:
            yield db

    app.dependency_overrides[get_db] = demo_session
    uvicorn.run(app, host="127.0.0.1", port=8000, access_log=False)
