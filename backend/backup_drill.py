"""Windows-only logical backup drill for the Atlas test instance."""
import argparse
import base64
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

from app import db

ROOT = Path(__file__).resolve().parents[1]
BACKUPS = ROOT / ".local" / "atlas-backups"
IMAGE = "sha256:40cbe63f35f4ebcf8261d4bf3eceabce8a7d0043fef38b36315206a0c91a60ea"
TABLES = "users authors books themes notes book_authors book_themes note_themes".split()
RESTORE = "atlas_restore"
DUMP = ["mysqldump", "--single-transaction", "--no-tablespaces",
        "--set-gtid-purged=OFF", "--skip-comments", "--skip-add-drop-table",
        "--skip-add-locks", "--skip-disable-keys", "--skip-triggers",
        "--skip-extended-insert", "--order-by-primary", "--hex-blob",
        "--default-character-set=utf8mb4"]
MYSQL = ["mysql", "--batch", "--skip-column-names", "--binary-mode",
         "--local-infile=0", "--default-character-set=utf8mb4"]
CHECK = """
SELECT COUNT(*) FROM information_schema.tables
 WHERE table_schema=DATABASE() AND engine='InnoDB';
SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE();
SELECT COUNT(*) FROM information_schema.triggers WHERE trigger_schema=DATABASE();
SELECT COUNT(*) FROM information_schema.referential_constraints
 WHERE constraint_schema=DATABASE();
SELECT COUNT(*) FROM (
 SELECT b.id FROM books b LEFT JOIN users u ON b.user_id=u.id WHERE u.id IS NULL
 UNION ALL SELECT t.id FROM themes t LEFT JOIN users u ON t.user_id=u.id WHERE u.id IS NULL
 UNION ALL SELECT n.id FROM notes n LEFT JOIN users u ON n.user_id=u.id
 LEFT JOIN books b ON n.book_id=b.id AND b.user_id=n.user_id
 WHERE u.id IS NULL OR (n.book_id IS NOT NULL AND b.id IS NULL)
 UNION ALL SELECT a.book_id FROM book_authors a LEFT JOIN books b ON a.book_id=b.id
 LEFT JOIN authors x ON x.id=a.author_id WHERE b.id IS NULL OR x.id IS NULL
 UNION ALL SELECT x.book_id FROM book_themes x LEFT JOIN books b ON x.book_id=b.id
 LEFT JOIN themes t ON t.id=x.theme_id AND t.user_id=b.user_id WHERE t.id IS NULL
 UNION ALL SELECT x.note_id FROM note_themes x LEFT JOIN notes n ON x.note_id=n.id
 LEFT JOIN themes t ON t.id=x.theme_id AND t.user_id=n.user_id WHERE t.id IS NULL
) AS invalid_links;
""" + "".join(f"SELECT COUNT(*) FROM {table};" for table in TABLES)


def require(condition):
    if not condition:
        raise ValueError("verification failed")


def run(args, data=b"", timeout=60):
    return subprocess.run(args, input=data, capture_output=True,
                          check=True, timeout=timeout).stdout


def docker(*args, data=b""):
    return run(["docker", "--context", "desktop-linux", *args], data)


def local_only():
    require(db.docker("context", "inspect", "desktop-linux", "--format",
                      "{{.Endpoints.docker.Host}}") == "npipe:////./pipe/dockerDesktopLinuxEngine")


def protect(data, decrypt=False):
    action = "Unprotect" if decrypt else "Protect"
    script = f"""
    $ErrorActionPreference='Stop'
    $bytes=[Convert]::FromBase64String([Console]::In.ReadToEnd())
    $result=[Security.Cryptography.ProtectedData]::{action}(
        $bytes,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
    [Console]::Write([Convert]::ToBase64String($result))
    """
    return base64.b64decode(run(["pwsh.exe", "-NoProfile", "-NonInteractive",
                                 "-Command", script], base64.b64encode(data)), validate=True)


def client(cid, args, data=b"", *, source=False):
    # Keep passwords out of argv, Docker metadata, stdout and the host filesystem.
    secret = "/run/secrets/test_password" if source else "/dev/shm/restore-key"
    user = db.TEST.user if source else RESTORE
    script = r"""
    set -eu
    umask 077
    cfg=$(mktemp /dev/shm/atlas.XXXXXXXX)
    trap 'rm -f "$cfg"' EXIT
    printf '[client]\npassword=%s\n' "$(cat "$1")" > "$cfg"
    cmd=$2
    shift 2
    "$cmd" --defaults-extra-file="$cfg" "$@"
    """
    return docker("exec", "-i", cid, "sh", "-c", script, "atlas", secret,
                  *args[:1], "--protocol=socket", "--user=" + user, *args[1:], data=data)


def snapshot(cid, *, source):
    name = db.TEST.database if source else RESTORE
    counts = list(map(int, client(cid, MYSQL + [name], CHECK.encode(), source=source).split()))
    require(counts[:5] == [8, 8, 0, 10, 0] and len(counts) == 13)
    dump = client(cid, DUMP + [name] + TABLES, source=source)
    require(dump.count(b"CREATE TABLE ") == 8)
    return counts, dump


def backup():
    local_only()
    cid = db.container_hostname(db.TEST)
    require(db.docker("inspect", "--format", "{{.Image}}", cid) == IMAGE)
    with db.make_engine("mysql-test").connect() as conn:
        require(conn.exec_driver_sql("SELECT @@hostname").scalar() == cid)
    counts, dump = snapshot(cid, source=True)
    require(snapshot(cid, source=True) == (counts, dump))
    blob = protect(json.dumps(counts).encode() + b"\n" + dump)
    path = BACKUPS / (time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4) + ".dpapi")
    run(["git", "-C", str(ROOT), "check-ignore", "-q", "--", str(path)])
    BACKUPS.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(blob)
    require(read_backup(path.name) == (counts, dump))
    print(path.name, len(blob), "bytes", dict(zip(TABLES, counts[5:])))


def read_backup(filename):
    require(re.fullmatch(r"\d{8}-\d{6}-[a-f0-9]{8}\.dpapi", filename))
    path = BACKUPS / filename
    require(path.resolve().parent == BACKUPS and not path.is_symlink())
    header, dump = protect(path.read_bytes(), decrypt=True).split(b"\n", 1)
    return json.loads(header), dump


def canonical(dump):
    # MySQL may spell out the charset implied by this collation after reimport.
    # Match only column declarations, never values or the table default.
    return re.sub(
        rb"(?m)^(  `[a-z_]+` (?:varchar\([0-9]+\)|text)) CHARACTER SET utf8mb4 "
        rb"COLLATE utf8mb4_general_ci(?=[ ,])",
        rb"\1 COLLATE utf8mb4_general_ci", dump,
    )


def verify(filename):
    local_only()
    expected = read_backup(filename)
    name = "atlas-restore-" + secrets.token_hex(8)
    init = """
    set -eu
    umask 077
    openssl rand -hex 32 > /dev/shm/restore-key
    exec docker-entrypoint.sh mysqld --skip-networking --mysqlx=OFF --skip-log-bin \
        --innodb-buffer-pool-size=64M --max-connections=10
    """
    cid = docker("run", "--detach", "--rm", "--pull=never", "--network=none",
                 "--name", name, "--log-driver=none", "--memory=768m",
                 "--memory-swap=768m", "--cpus=1", "--tmpfs", "/var/lib/mysql:rw,size=384m",
                 "-e", "MYSQL_RANDOM_ROOT_PASSWORD=yes", "-e", "MYSQL_ROOT_HOST=localhost",
                 "-e", "MYSQL_PASSWORD_FILE=/dev/shm/restore-key",
                 "-e", "MYSQL_DATABASE=" + RESTORE, "-e", "MYSQL_USER=" + RESTORE,
                 "--entrypoint", "sh", IMAGE, "-c", init).decode().strip()
    require(re.fullmatch("[0-9a-f]{64}", cid))
    print("temporary", name, flush=True)
    try:
        for _ in range(60):
            if docker("exec", cid, "cat", "/proc/1/comm").strip() == b"mysqld":
                break
            time.sleep(1)
        else:
            raise TimeoutError()
        identity = b"SELECT DATABASE(),@@hostname,CURRENT_USER(),@@skip_networking; SHOW TABLES;"
        for _ in range(15):
            try:
                result = client(cid, MYSQL + [RESTORE], identity)
                break
            except subprocess.CalledProcessError:
                time.sleep(1)
        else:
            raise TimeoutError()
        require(result.split() == [RESTORE.encode(), cid[:12].encode(), b"atlas_restore@%", b"1"])
        client(cid, MYSQL + [RESTORE], expected[1])
        counts, dump = snapshot(cid, source=False)
        require(counts == expected[0])
        require(canonical(dump) == canonical(expected[1]))
        print("identical schema and data", sum(expected[0][5:]), "rows, 0 invalid links")
    finally:
        if docker("ps", "-q", "--no-trunc", "--filter", "id=" + cid).strip() == cid.encode():
            docker("stop", "-t", "40", cid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", metavar="FILENAME")
    options = parser.parse_args()
    start = time.monotonic()
    try:
        if options.verify:
            verify(options.verify)
        else:
            backup()
    except Exception as error:
        sys.exit("Atlas drill stopped: " + type(error).__name__)
    print("elapsed seconds", round(time.monotonic() - start, 1))
