"""Disposable review schema. Never opens a database file."""
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool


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
