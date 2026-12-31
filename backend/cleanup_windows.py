"""ENV-001 8-6. One-time local operation. No DDL unless --execute."""
import argparse
import getpass
import hashlib
import json
import socket
import sys

import backup_windows as b

DB = "atlas_of_reading"
USERS = ("atlas_admin", "atlas_app", "atlas_ro")
NAMES = "('atlas_admin','atlas_app','atlas_ro')"
DROP_DB = "DROP DATABASE `atlas_of_reading`"
DROP_USERS = "DROP USER 'atlas_admin'@'localhost', 'atlas_app'@'localhost', 'atlas_ro'@'localhost'"


def archive(digest):
    b.require(b.DEST.drive.upper() == "E:" and b.DEST.resolve() == b.DEST)
    matches = []
    for path in b.DEST.glob("legacy-*.dpapi"):
        b.require(path.resolve() == path and not path.is_symlink())
        blob = path.read_bytes()
        if hashlib.sha256(blob).hexdigest() == digest.lower():
            matches.append(blob)
    b.require(len(matches) == 1)
    data = json.loads(b.dpapi(matches[0], decrypt=True))
    counts = b.validate(data)
    b.require(len(counts) == 8 and sum(counts.values()) == 11)
    return data["source"]


def compare(digest):
    saved = archive(digest)
    b.require(json.loads(json.dumps(b.snapshot())) == saved)
    print("PASS: encrypted archive and live snapshot match (8 tables, 11 rows).")


def identity(q):
    host, port, version, account, partial, perf, roles, uuid = q(
        "SELECT @@hostname, @@port, VERSION(), CURRENT_USER(), @@global.partial_revokes, "
        "@@global.performance_schema, @@global.mandatory_roles, @@server_uuid")[0]
    b.require(host.lower() == socket.gethostname().lower() and port == 3306
              and version == "9.2.0" and account == "root@localhost"
              and partial == 0 and perf == 1 and not roles and uuid)
    b.require(q("SHOW STATUS LIKE 'Ssl_cipher'")[0][1])
    return uuid


def inventory(q, present):
    expected = set(USERS) if present else set()
    b.require(q("SELECT schema_name FROM information_schema.schemata WHERE schema_name LIKE %s",
                (DB,)) == ([(DB,)] if present else []))
    b.require(set(q("SELECT table_name,engine FROM information_schema.tables WHERE table_schema=%s",
                    (DB,))) == ({(t, "InnoDB") for t in b.TABLES} if present else set()))
    b.require(set(q(f"SELECT User,Host,account_locked FROM mysql.user WHERE User IN {NAMES}"))
              == {(u, "localhost", "N") for u in expected})
    b.require(set(q(f"SELECT User,Host,Db FROM mysql.db WHERE User IN {NAMES} OR %s LIKE Db",
                    (DB,))) == {(u, "localhost", DB) for u in expected})
    join = (" JOIN mysql.user u ON p.grantee=CONCAT(QUOTE(u.User),'@',QUOTE(u.Host)) "
            f"WHERE u.User IN {NAMES}")
    b.require(set(q("SELECT u.User,p.table_schema,p.privilege_type,p.is_grantable "
                    "FROM information_schema.schema_privileges p" + join))
              == {(u, DB, p, "NO") for u in expected for p in b.GRANTS_82[u]})
    b.require(not q("SELECT 1 FROM information_schema.user_privileges p" + join +
                    " AND (p.privilege_type <> 'USAGE' OR p.is_grantable <> 'NO')"))
    for table in ("tables_priv", "columns_priv", "procs_priv"):
        b.require(not q(f"SELECT 1 FROM mysql.{table} WHERE User IN {NAMES} OR Db=%s", (DB,)))
    for table, fields in (("global_grants", ("User",)), ("role_edges", ("FROM_USER", "TO_USER")),
                          ("default_roles", ("User", "DEFAULT_ROLE_USER")),
                          ("proxies_priv", ("User", "Proxied_user"))):
        condition = " OR ".join(f"{field} IN {NAMES}" for field in fields)
        b.require(not q(f"SELECT 1 FROM mysql.{table} WHERE {condition}"))
    # Keep the 8-5 baseline: no non-system stored objects, even opaque definitions.
    for table, field in (("views", "table_schema"), ("routines", "routine_schema"),
                         ("events", "event_schema"), ("triggers", "trigger_schema")):
        b.require(not q(f"SELECT 1 FROM information_schema.{table} WHERE {field} NOT IN "
                        "('mysql','sys','performance_schema','information_schema') LIMIT 1"))
    b.require(not q("SELECT 1 FROM information_schema.referential_constraints WHERE "
                    "(constraint_schema=%s) <> (unique_constraint_schema=%s)", (DB, DB)))
    b.require(not q("SELECT 1 FROM performance_schema.replication_connection_configuration"))
    b.require(not q("SELECT 1 FROM performance_schema.threads WHERE TYPE='FOREGROUND' "
                    "AND PROCESSLIST_ID<>CONNECTION_ID() AND (PROCESSLIST_DB=%s "
                    f"OR PROCESSLIST_USER IN {NAMES} OR PROCESSLIST_COMMAND LIKE 'Binlog Dump%' "
                    "OR LOCATE(%s,LOWER(PROCESSLIST_INFO))>0)", (DB, DB)))


def unrelated(q):
    return (set(q("SELECT schema_name FROM information_schema.schemata WHERE schema_name<>%s",
                  (DB,))), set(q(f"SELECT User,Host FROM mysql.user WHERE User NOT IN {NAMES}")))


def run(q, digest, execute=False, verify_only=False):
    server = identity(q)
    before = unrelated(q)
    if not verify_only:
        compare(digest)
        inventory(q, True)
        print("PASS: administrator preflight.")
        if not execute:
            return
        print("Starting DROP DATABASE. On any interruption do not retry.", flush=True)
        q(DROP_DB)
        print("Database dropped. Starting DROP USER.", flush=True)
        q(DROP_USERS)
        print("Three accounts dropped. Checking results.", flush=True)
    inventory(q, False)
    b.require(identity(q) == server and unrelated(q) == before)
    b.check_service()
    archive(digest)
    print("VERIFIED: database, tables, accounts and grants absent. MySQL92 and backup OK.")
    if execute and not verify_only:
        print("PASS: other schema and account names unchanged.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--sha256", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true")
    mode.add_argument("--verify-only", action="store_true")
    mode.add_argument("--snapshot-only", action="store_true")
    args = parser.parse_args()
    if args.snapshot_only:
        compare(args.sha256)
        return
    archive(args.sha256)
    b.check_service()
    b.require(sys.stdin.isatty() and sys.stdin is sys.__stdin__)
    print("MySQL92 / atlas_of_reading / atlas_admin, atlas_app, atlas_ro @localhost")
    print("DELETE AFTER CHECKS" if args.execute else "READ ONLY")
    password = getpass.getpass("Local MySQL root password: ")
    b.require(password)
    b.check_service()
    with b.mysql.connector.connect(host="127.0.0.1", port=3306, user="root", password=password,
                                   connection_timeout=6, autocommit=True, ssl_disabled=False,
                                   allow_local_infile=False) as conn, conn.cursor() as cursor:
        def query(sql, params=()):
            cursor.execute(sql, params)
            return cursor.fetchall() if cursor.with_rows else []

        query("SET SESSION lock_wait_timeout=5")
        run(query, args.sha256, args.execute, args.verify_only)


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print("STOP: check last completed step. Do not retry deletion.",
              type(exc).__name__, getattr(exc, "errno", None))
        sys.exit(1)
