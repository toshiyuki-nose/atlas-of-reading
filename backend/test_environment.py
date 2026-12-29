import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app import db, deps
from app.routers.health import database_health
from test_mvp import memory_db


class EnvironmentTests(unittest.TestCase):
    def test_no_implicit_legacy_mode(self):
        for mode in (None, "", "development", "production", "mysql-test "):
            self.assertIsNone(db.make_engine(mode))
        with patch.object(deps, "engine", None), self.assertRaises(HTTPException) as error:
            next(deps.get_db())
        self.assertEqual(error.exception.status_code, 503)

    def test_ignore_legacy_settings(self):
        with patch.dict("os.environ", DB_PORT="3306", DB_NAME="atlas_of_reading"):
            url = db.make_engine("mysql-test").url
        self.assertEqual((url.host, url.port, url.database, url.username),
                         ("127.0.0.1", 13307, "atlas_of_reading_test", "atlas_test"))

    def test_refuse_before_connect_or_ddl(self):
        endpoint = "npipe:////./pipe/dockerDesktopLinuxEngine"
        info = ('abc123 healthy atlas-reading-test mysql atlas-reading-test_mysql_data '
                '{"3306/tcp":[{"HostIp":"127.0.0.1","HostPort":"13307"}]}')
        for context, state in [
            ("remote", info), (endpoint, info.replace("healthy", "starting")),
            (endpoint, info.replace("13307", "3306")),
            (endpoint, info.replace("127.0.0.1", "0.0.0.0")),
            (endpoint, info.replace("mysql_data", "other")),
            (endpoint, info.replace("atlas-reading-test ", "other ")),
        ]:
            engine = db.make_engine("mysql-test")
            with patch.object(db, "docker", side_effect=[context, state]), \
                    patch.object(engine.dialect, "connect") as connect:
                with self.assertRaises(db.TargetMismatch):
                    with engine.begin() as conn:
                        conn.exec_driver_sql("CREATE TABLE blocked (id INT)")
                connect.assert_not_called()

    def test_db_identity(self):
        row = ("atlas_of_reading_test", "abc123", 3306, "atlas_test@%")
        db.verify_identity(row, "abc123")
        for i, value in enumerate(("atlas_of_reading", "other", 3307, "root@%")):
            with self.assertRaises(db.TargetMismatch):
                db.verify_identity(row[:i] + (value,) + row[i+1:], "abc123")

    def test_unavailable_is_sanitized(self):
        with patch.object(deps, "engine", object()), \
                patch.object(Session, "connection", side_effect=RuntimeError("private")), \
                self.assertRaises(HTTPException) as error:
            next(deps.get_db())
        self.assertEqual(error.exception.status_code, 503)
        self.assertNotIn("private", error.exception.detail)

    def test_review_identity(self):
        engine = memory_db()
        self.addCleanup(engine.dispose)
        with Session(engine) as session:
            self.assertEqual(database_health(session)["environment"], "sqlite-review")
