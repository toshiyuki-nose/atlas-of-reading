import unittest
from unittest.mock import patch

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app import db, deps
from app.main import app
from app.routers.health import database_health
from app.review import memory_db


class EnvironmentTests(unittest.TestCase):
    def test_no_implicit_legacy_mode(self):
        for mode in (None, "", "development", "production", "mysql-test "):
            self.assertIsNone(db.make_engine(mode))
        with patch.object(deps, "engine", None), self.assertRaises(HTTPException) as error:
            next(deps.get_db(Request({"type": "http", "method": "GET", "headers": []})))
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
        db.verify_identity(row, "abc123", db.TEST)
        for i, value in enumerate(("atlas_of_reading", "other", 3307, "root@%")):
            with self.assertRaises(db.TargetMismatch):
                db.verify_identity(row[:i] + (value,) + row[i+1:], "abc123", db.TEST)

    def test_unavailable_is_sanitized(self):
        with patch.object(deps, "engine", object()), \
                patch.object(Session, "connection", side_effect=RuntimeError("private")), \
                self.assertRaises(HTTPException) as error:
            next(deps.get_db(Request({"type": "http", "method": "GET", "headers": []})))
        self.assertEqual(error.exception.status_code, 503)
        self.assertNotIn("private", error.exception.detail)

    def test_review_identity(self):
        engine = memory_db()
        self.addCleanup(engine.dispose)
        with Session(engine) as session, patch("app.routers.health.environment", "sqlite-review"):
            self.assertEqual(database_health(session)["environment"], "sqlite-review")

    def test_dev_and_test_do_not_share_settings(self):
        for key in ("user", "database", "project", "port", "secret"):
            self.assertNotEqual(getattr(db.DEV, key), getattr(db.TEST, key))
        url = db.make_engine("mysql-dev").url
        self.assertEqual((url.host, url.port, url.database, url.username),
                         ("127.0.0.1", 13308, "atlas_of_reading_dev", "atlas_dev"))
        row = ("atlas_of_reading_dev", "abc123", 3306, "atlas_dev@%")
        db.verify_identity(row, "abc123", db.DEV)
        with self.assertRaises(db.TargetMismatch):
            db.verify_identity(row, "abc123", db.TEST)

    def test_test_container_cannot_serve_dev(self):
        endpoint = "npipe:////./pipe/dockerDesktopLinuxEngine"
        info = ('abc123 healthy atlas-reading-test mysql atlas-reading-test_mysql_data '
                '{"3306/tcp":[{"HostIp":"127.0.0.1","HostPort":"13307"}]}')
        with patch.object(db, "docker", side_effect=[endpoint, info]):
            with self.assertRaises(db.TargetMismatch):
                db.container_hostname(db.DEV)

    def test_stale_or_missing_environment_blocks_writes(self):
        with patch.object(deps, "engine", object()), patch.object(deps, "environment", "mysql-dev"), \
                patch.object(deps, "SessionLocal") as session:
            for mode in (None, b"sqlite-review", b"mysql-test", b"production"):
                headers = [] if mode is None else [(b"x-atlas-environment", mode)]
                request = Request({"type": "http", "method": "POST", "headers": headers})
                with self.assertRaises(HTTPException) as error:
                    next(deps.get_db(request, request.headers.get("X-Atlas-Environment")))
                self.assertEqual(error.exception.status_code, 412)
            session.assert_not_called()

    def test_review_is_disposable(self):
        first = db.make_engine("sqlite-review")
        second = db.make_engine("sqlite-review")
        for engine in (first, second):
            self.addCleanup(engine.dispose)
        with first.begin() as conn:
            conn.exec_driver_sql("INSERT INTO books (title) VALUES ('fixture')")
        with second.connect() as conn:
            self.assertEqual(conn.exec_driver_sql("SELECT COUNT(*) FROM books").scalar(), 0)

    def test_post_environment_header_documented(self):
        for path in ("/books", "/notes", "/themes"):
            params = app.openapi()["paths"][path]["post"]["parameters"]
            self.assertTrue(any(p["in"] == "header" and p["name"] == "X-Atlas-Environment"
                                for p in params))
