"""One-off ENV-001 8-3 archive of the legacy Windows database. No restore path."""
import argparse
import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys

from dotenv import dotenv_values
import mysql.connector

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / ".local" / "atlas-backups" / "windows-mysql"
PS = Path(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")
DB = "atlas_of_reading"
TABLES = ("users", "authors", "books", "themes", "notes",
          "book_authors", "book_themes", "note_themes")
# Owner-provided VERIFIED inventory. Not a fresh administrator query.
GRANTS_82 = {
    "atlas_admin": "ALTER CREATE DELETE DROP INDEX INSERT REFERENCES SELECT UPDATE".split(),
    "atlas_app": "DELETE INSERT SELECT UPDATE".split(),
    "atlas_ro": ["SELECT"],
}


def require(ok):
    if not ok:
        raise ValueError("Archive check failed")


def run(cmd, data=b""):
    return subprocess.run(cmd, input=data, capture_output=True,
                          timeout=45, check=True).stdout


def powershell(script, data=b""):
    return run([str(PS), "-NoProfile", "-NonInteractive", "-Command",
                "$ErrorActionPreference='Stop'; " + script], data)


def dpapi(blob, decrypt=False):
    action = "Unprotect" if decrypt else "Protect"
    encoded = powershell(f"""
        Add-Type -AssemblyName System.Security
        $bytes=[Convert]::FromBase64String([Console]::In.ReadToEnd())
        $out=[Security.Cryptography.ProtectedData]::{action}(
            $bytes,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
        [Console]::Write([Convert]::ToBase64String($out))
    """, base64.b64encode(blob))
    return base64.b64decode(encoded, validate=True)


def check_service():
    powershell(r"""
        $svc=Get-CimInstance Win32_Service -Filter "Name='MySQL92'"
        $bin=Join-Path $env:ProgramFiles 'MySQL\MySQL Server 9.2\bin\mysqld.exe'
        $ports=@(Get-NetTCPConnection -LocalPort 3306 -State Listen)
        $allowed=@(Get-CimInstance Win32_Process -Filter "Name='mysqld.exe'" |
          Where-Object { ($_.ProcessId -eq $svc.ProcessId -or $_.ParentProcessId -eq $svc.ProcessId) -and
                         (!$_.ExecutablePath -or $_.ExecutablePath -eq $bin) } |
          Select-Object -ExpandProperty ProcessId)
        if ($svc.State -ne 'Running' -or !$svc.ProcessId -or !$ports.Count -or
            $svc.PathName -notmatch ('^"?' + [regex]::Escape($bin) + '"?(\s|$)') -or
            $svc.ProcessId -notin $allowed -or
            ($ports | Where-Object { $_.OwningProcess -notin $allowed })) { throw 'Wrong service' }
    """)


def snapshot():
    config = dotenv_values(ROOT / "backend" / ".env", interpolate=False)
    require(config.get("DB_HOST", "127.0.0.1") in ("127.0.0.1", "localhost")
            and config.get("DB_PORT", "3306") == "3306" and config.get("DB_NAME") == DB
            and config.get("DB_USER") == "atlas_app" and config.get("DB_PASSWORD"))
    check_service()
    with mysql.connector.connect(host="127.0.0.1", port=3306, database=DB,
                                 user="atlas_app", password=config["DB_PASSWORD"],
                                 charset="utf8mb4", connection_timeout=6,
                                 ssl_disabled=False, allow_local_infile=False) as conn:
        conn.start_transaction(consistent_snapshot=True, isolation_level="REPEATABLE READ",
                               readonly=True)
        try:
            with conn.cursor() as cursor:
                def query(sql, params=()):
                    cursor.execute(sql, params)
                    return cursor.fetchall()

                name, host, port, version, account, partial = query(
                    "SELECT DATABASE(), @@hostname, @@port, VERSION(), CURRENT_USER(), "
                    "@@global.partial_revokes")[0]
                require((name, host.lower(), port, account, partial) ==
                        (DB, socket.gethostname().lower(), 3306, "atlas_app@localhost", 0))
                require(version.startswith("9.2.") and query("SHOW STATUS LIKE 'Ssl_cipher'")[0][1])
                grants = query("SELECT privilege_type, is_grantable FROM "
                               "information_schema.schema_privileges WHERE table_schema=DATABASE() "
                               "AND grantee=CONCAT(QUOTE('atlas_app'),'@',QUOTE('localhost')) "
                               "ORDER BY privilege_type")
                require(grants == [(p, "NO") for p in GRANTS_82["atlas_app"]])
                actual = query("SELECT table_name,engine FROM information_schema.tables "
                               "WHERE table_schema=DATABASE()")
                require(set(actual) == {(t, "InnoDB") for t in TABLES})
                checks = query("SELECT COUNT(*) FROM information_schema.referential_constraints "
                               "WHERE constraint_schema=DATABASE() AND unique_constraint_schema=DATABASE()")
                require(checks == [(10,)])
                schema = query("SHOW CREATE DATABASE atlas_of_reading")[0][1]
                tables = {}
                for table in TABLES:
                    # Identifiers are exclusively from TABLES, never user input.
                    ddl = query(f"SHOW CREATE TABLE `{table}`")[0][1]
                    cols = query("SELECT column_name,data_type FROM information_schema.columns "
                                 "WHERE table_schema=DATABASE() AND table_name=%s "
                                 "ORDER BY ordinal_position", (table,))
                    require(cols and all(t in ("bigint", "datetime", "varchar", "year", "text")
                                         for _, t in cols))
                    order = "1,2" if table in TABLES[5:] else "1"
                    with conn.cursor(raw=True) as raw:
                        raw.execute(f"SELECT * FROM `{table}` ORDER BY {order}")
                        require(list(raw.column_names) == [n for n, _ in cols])
                        # Keep the exact text protocol values, including YEAR, and distinguish NULL.
                        rows = [[None if x is None else x.decode("utf-8") for x in row]
                                for row in raw.fetchall()]
                    require(query(f"SELECT COUNT(*) FROM `{table}`") == [(len(rows),)])
                    tables[table] = dict(ddl=ddl, columns=cols, count=len(rows), rows=rows)
                return dict(database=DB, version=version, schema_ddl=schema, tables=tables,
                            live_app_privileges=grants, internal_foreign_keys=10)
        finally:
            conn.rollback()


def validate(data):
    require(data["format"] == "atlas-windows-8-3-v1")
    source = data["source"]
    require(source["database"] == DB and list(source["tables"]) == list(TABLES))
    require(data["access"]["privileges"] == GRANTS_82)
    counts = {}
    for name, obj in source["tables"].items():
        require(obj["ddl"].startswith("CREATE TABLE `" + name + "`"))
        require(len(obj["rows"]) == obj["count"])
        require(all(len(row) == len(obj["columns"]) for row in obj["rows"]))
        counts[name] = obj["count"]
    return counts


def verify(path, expected=None):
    require(path.resolve().parent == DEST and not path.is_symlink())
    plain = dpapi(path.read_bytes(), decrypt=True)
    if expected is not None:
        require(plain == expected)
    counts = validate(json.loads(plain))
    print("Verified:", path.name, path.stat().st_size, "bytes")
    print("Tables:", len(counts), "rows:", sum(counts.values()), "accounts:", len(GRANTS_82))


def create():
    require(DEST.drive.upper() == "E:" and DEST.resolve() == DEST)
    path = DEST / (datetime.now(timezone.utc).strftime("legacy-%Y%m%dT%H%M%SZ-")
                   + secrets.token_hex(4) + ".dpapi")
    git = ["git", "-C", str(ROOT)]
    run(git + ["check-ignore", "-q", "--", str(path)])
    require(not run(git + ["ls-files", "--", str(DEST)]))
    source = snapshot()
    require(snapshot() == source)
    data = dict(format="atlas-windows-8-3-v1", created_utc=datetime.now(timezone.utc).isoformat(),
                source=source, access=dict(
                    provenance="ENV-001 8-2 owner VERIFIED; only atlas_app rechecked at export",
                    host="localhost", db_pattern=DB, partial_revokes=False,
                    privileges=GRANTS_82, grant_option=False, locked=False,
                    global_privileges=["USAGE"], roles=[], dynamic_privileges=[], proxy_links=[],
                    password_policy="Provision new login secrets independently. No MySQL auth hashes.",
                    scope_warning="Unescaped underscores. Recheck scope before any grant."))
    validate(data)
    plain = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    blob = dpapi(plain)
    require(blob and dpapi(blob, decrypt=True) == plain)
    DEST.mkdir(parents=True, exist_ok=True)
    require(DEST.resolve() == DEST)
    with path.open("xb") as f:
        f.write(blob)
    verify(path, plain)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--create", action="store_true")
    mode.add_argument("--verify", metavar="FILENAME")
    args = parser.parse_args()
    try:
        if args.create:
            create()
        else:
            require(re.fullmatch(r"legacy-\d{8}T\d{6}Z-[a-f0-9]{8}\.dpapi", args.verify))
            verify(DEST / args.verify)
    except Exception as error:
        # Never print connector errors, SQL, source records or subprocess output.
        sys.exit("Archive failed: " + type(error).__name__)
