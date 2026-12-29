"""Only the local Compose test instance may serve application MySQL traffic."""
import json
import os
from pathlib import Path
import subprocess

from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

DATABASE = "atlas_of_reading_test"
USER = "atlas_test"
PROJECT = "atlas-reading-test"
CONTAINER = PROJECT + "-mysql-1"
SECRET = Path(__file__).resolve().parents[2] / ".env.mysql-test-app"


class TargetMismatch(RuntimeError):
    pass


def docker(*args):
    return subprocess.run(
        ["docker", "--context", "desktop-linux", *args],
        capture_output=True, text=True, check=True, timeout=8,
    ).stdout.strip()


def test_hostname():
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
        "inspect", "--type", "container", "--format", fields, CONTAINER
    ).split(maxsplit=5)
    bindings = {k: v for k, v in json.loads(ports).items() if v}
    if (health, project, service, volume) != (
        "healthy", PROJECT, "mysql", PROJECT + "_mysql_data"
    ) or bindings != {"3306/tcp": [{"HostIp": "127.0.0.1", "HostPort": "13307"}]}:
        raise TargetMismatch()
    return cid[:12]


def verify_identity(row, hostname):
    if row != (DATABASE, hostname, 3306, USER + "@%"):
        raise TargetMismatch()


def make_engine(mode):
    if mode != "mysql-test":
        return None
    engine = create_engine(
        URL.create("mysql+mysqlconnector", username=USER, host="127.0.0.1",
                   port=13307, database=DATABASE),
        poolclass=NullPool, hide_parameters=True,
    )

    @event.listens_for(engine, "do_connect")
    def connect(dialect, record, args, params):
        hostname = test_hostname()
        password = SECRET.read_text(encoding="ascii").strip()
        if not password:
            raise TargetMismatch()
        params.update(password=password, connection_timeout=5)
        conn = dialect.connect(*args, **params)
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT DATABASE(), @@hostname, @@port, CURRENT_USER()")
                verify_identity(cursor.fetchone(), hostname)
            conn.rollback()
            return conn
        except Exception:
            conn.close()
            raise

    return engine


engine = make_engine(os.getenv("ATLAS_ENV"))
SessionLocal = sessionmaker(autoflush=False, bind=engine)
