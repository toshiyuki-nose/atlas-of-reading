"""Explicit local environments. No legacy or production connection."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess

from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.review import memory_db


@dataclass(frozen=True)
class MySQLTarget:
    project: str
    database: str
    user: str
    port: int
    secret: Path


ROOT = Path(__file__).resolve().parents[2]
TEST = MySQLTarget("atlas-reading-test", "atlas_of_reading_test", "atlas_test",
                   13307, ROOT / ".env.mysql-test-app")
DEV = MySQLTarget("atlas-reading-dev", "atlas_of_reading_dev", "atlas_dev",
                  13308, ROOT / ".env.mysql-dev-app")
TARGETS = {"mysql-test": TEST, "mysql-dev": DEV}


class TargetMismatch(RuntimeError):
    pass


def docker(*args):
    return subprocess.run(
        ["docker", "--context", "desktop-linux", *args],
        capture_output=True, text=True, check=True, timeout=8,
    ).stdout.strip()


def container_hostname(target):
    endpoint = docker("context", "inspect", "desktop-linux", "--format",
                      "{{.Endpoints.docker.Host}}")
    if endpoint != "npipe:////./pipe/dockerDesktopLinuxEngine":
        raise TargetMismatch()
    fields = (
        '{{.Id}} {{.State.Health.Status}} '
        '{{index .Config.Labels "com.docker.compose.project"}} '
        '{{index .Config.Labels "com.docker.compose.service"}} '
        '{{range .Mounts}}{{if eq .Destination "/var/lib/mysql"}}{{.Name}}{{end}}{{end}} '
        '{{json .NetworkSettings.Ports}}'
    )
    cid, health, project, service, volume, ports = docker(
        "inspect", "--type", "container", "--format", fields, target.project + "-mysql-1"
    ).split(maxsplit=5)
    bindings = {k: v for k, v in json.loads(ports).items() if v}
    if (health, project, service, volume) != (
        "healthy", target.project, "mysql", target.project + "_mysql_data"
    ) or bindings != {"3306/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(target.port)}]}:
        raise TargetMismatch()
    return cid[:12]


def verify_identity(row, hostname, target):
    if row != (target.database, hostname, 3306, target.user + "@%"):
        raise TargetMismatch()


def make_engine(mode):
    if mode == "sqlite-review":
        return memory_db()
    target = TARGETS.get(mode)
    if target is None:
        return None
    engine = create_engine(
        URL.create("mysql+mysqlconnector", username=target.user, host="127.0.0.1",
                   port=target.port, database=target.database),
        poolclass=NullPool, hide_parameters=True,
    )

    @event.listens_for(engine, "do_connect")
    def connect(dialect, record, args, params):
        hostname = container_hostname(target)
        password = target.secret.read_text(encoding="ascii").strip()
        if not password:
            raise TargetMismatch()
        params.update(password=password, connection_timeout=5)
        conn = dialect.connect(*args, **params)
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT DATABASE(), @@hostname, @@port, CURRENT_USER()")
                verify_identity(cursor.fetchone(), hostname, target)
            conn.rollback()
            return conn
        except Exception:
            conn.close()
            raise

    return engine


environment = os.getenv("ATLAS_ENV")
engine = make_engine(environment)
SessionLocal = sessionmaker(autoflush=False, bind=engine)
