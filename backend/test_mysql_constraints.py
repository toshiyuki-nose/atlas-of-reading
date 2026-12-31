"""Opt-in integration tests against the verified Atlas test container only."""
import os
import unittest
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.db import make_engine
from app.routers.notes import create_note
from app.schemas.note import NoteCreate


@unittest.skipUnless(os.getenv("ATLAS_ENV") == "mysql-test", "requires mysql-test")
class MySQLConstraints(unittest.TestCase):
    def setUp(self):
        engine = make_engine("mysql-test")
        self.addCleanup(engine.dispose)
        self.conn = engine.connect()
        self.addCleanup(self.conn.close)
        tx = self.conn.begin()
        self.addCleanup(tx.rollback)
        self.tag = "qa-" + uuid4().hex
        tables = self.conn.execute(text(
            "SELECT TABLE_NAME, ENGINE FROM information_schema.tables "
            "WHERE table_schema=DATABASE() AND table_name IN ('themes','notes','note_themes')"
        )).all()
        self.assertEqual(dict(tables), dict(themes="InnoDB", notes="InnoDB", note_themes="InnoDB"))
        self.assertEqual(self.conn.scalar(text("SELECT @@foreign_key_checks")), 1)
        self.assertEqual(self.conn.scalar(text("SELECT COUNT(*) FROM users WHERE id=1")), 1)
        self.assertEqual(self.conn.scalar(text("SELECT COUNT(*) FROM themes WHERE id=0")), 0)

    def theme(self, name):
        return self.conn.execute(text(
            "INSERT INTO themes (user_id, name) VALUES (1, :name)"
        ), {"name": name}).lastrowid

    def test_foreign_key(self):
        with self.assertRaises(DBAPIError) as error:
            self.conn.execute(text(
                "INSERT INTO note_themes (note_id, theme_id) VALUES (0, 0)"
            ))
        self.assertEqual(error.exception.orig.errno, 1452)

    def test_unicode_length(self):
        name = self.tag.ljust(200, "📚")
        key = self.theme(name)
        self.assertEqual(self.conn.scalar(text("SELECT name FROM themes WHERE id=:id"),
                                          {"id": key}), name)
        with self.assertRaises(DBAPIError) as error:
            self.theme(name + "本")
        self.assertEqual(error.exception.orig.errno, 1406)

    def test_case_insensitive_unique_name(self):
        self.assertEqual(self.conn.scalar(text(
            "SELECT collation_name FROM information_schema.columns WHERE table_schema=DATABASE() "
            "AND table_name='themes' AND column_name='name'"
        )), "utf8mb4_general_ci")
        self.theme(self.tag)
        with self.assertRaises(DBAPIError) as error:
            self.theme(self.tag.upper())
        self.assertEqual(error.exception.orig.errno, 1062)

    def test_note_and_first_link_rolled_back_on_second_link_failure(self):
        ids = [self.theme(self.tag + suffix) for suffix in ("a", "b")]
        inserted = []

        class FailSecondLink(Session):
            def execute(self, statement, params=None, **kwargs):
                if params and "note_id" in params and "theme_id" in params:
                    if inserted:
                        # Force a real FK failure after the first link was written.
                        params = {**params, "theme_id": 0}
                    result = super().execute(statement, params, **kwargs)
                    inserted.append(params["note_id"])
                    return result
                return super().execute(statement, params, **kwargs)

        with FailSecondLink(bind=self.conn, join_transaction_mode="create_savepoint") as db:
            with self.assertRaises(HTTPException) as error:
                create_note(NoteCreate(content=self.tag, theme_ids=ids), db)
            self.assertEqual(error.exception.status_code, 409)
            self.assertEqual(len(inserted), 1)
            self.assertFalse(db.in_transaction())
            for sql in ("SELECT COUNT(*) FROM notes WHERE id=:id",
                        "SELECT COUNT(*) FROM note_themes WHERE note_id=:id"):
                self.assertEqual(self.conn.scalar(text(sql), {"id": inserted[0]}), 0)
