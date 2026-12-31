"""Restore an approved Windows DPAPI archive only into a fresh, offline tmpfs."""
import argparse
import hashlib
import json
import re
import secrets
import subprocess
import sys
import time

import backup_drill as drill
import backup_windows as archive
from backup_windows import require


def load(filename, digest):
    require(re.fullmatch(r"legacy-\d{8}T\d{6}Z-[a-f0-9]{8}\.dpapi", filename))
    path = archive.DEST / filename
    require(path.resolve() == path and path.is_file() and not path.is_symlink())
    blob = path.read_bytes()
    require(hashlib.sha256(blob).hexdigest() == digest.lower())
    data = json.loads(archive.dpapi(blob, decrypt=True))
    archive.validate(data)
    access = data["access"]
    require(access["host"] == "localhost" and access["db_pattern"] == archive.DB)
    require(all(not access[k] for k in ("locked", "grant_option", "roles",
                                       "dynamic_privileges", "proxy_links", "partial_revokes")))
    require(access["global_privileges"] == ["USAGE"])
    source = data["source"]
    require(source["internal_foreign_keys"] == 10 and source["version"] == "9.2.0")
    require(source["live_app_privileges"] == [[p, "NO"] for p in archive.GRANTS_82["atlas_app"]])
    for name, table in source["tables"].items():
        require(table["ddl"].startswith(f"CREATE TABLE `{name}` ("))
        require(not any(x in table["ddl"] for x in (";", "/*", "--", "\\", "\x00")))
        require(table["ddl"].endswith("COLLATE=utf8mb4_general_ci"))
        for col, kind in table["columns"]:
            require(re.fullmatch("[a-z_]+", col) and kind in
                    ("bigint", "datetime", "varchar", "year", "text"))
    return source


def literal(value):
    if value is None:
        return "NULL"
    return "CONVERT(X'" + value.encode("utf-8").hex() + "' USING utf8mb4)"


def inserts(tables):
    sql = ["START TRANSACTION;"]
    for name in archive.TABLES:
        table = tables[name]
        variables = [f"@p{i}" for i in range(len(table["columns"]))]
        markers = ",".join("?" for _ in variables)
        sql.append(f"PREPARE ins FROM 'INSERT INTO `{name}` VALUES ({markers})';")
        for row in table["rows"]:
            require(len(row) == len(variables))
            params = [v + "=" + literal(x) for v, x in zip(variables, row)]
            sql.extend(["SET " + ",".join(params) + ";",
                        "EXECUTE ins USING " + ",".join(variables) + ";"])
        sql.append("DEALLOCATE PREPARE ins;")
    sql.append("COMMIT;")
    return "\n".join(sql)


def check_container(cid, name):
    require(re.fullmatch("[0-9a-f]{64}", cid))
    details = drill.docker("inspect", "--format",
        "{{.Name}} {{.Image}} {{.HostConfig.NetworkMode}} {{.HostConfig.LogConfig.Type}} "
        "{{.HostConfig.AutoRemove}} {{json .HostConfig.PortBindings}} "
        "{{range .Mounts}}{{.Type}}:{{.Destination}} {{end}}", cid)
    fields = details.decode().split()
    require(fields[:5] == ["/" + name, drill.IMAGE, "none", "none", "true"])
    require(fields[5] in ("{}", "null"))
    tmpfs = json.loads(drill.docker("inspect", "--format", "{{json .HostConfig.Tmpfs}}", cid))
    require(set(tmpfs) == {"/var/lib/mysql", "/tmp"})
    require(all(item in {"tmpfs:/var/lib/mysql", "tmpfs:/tmp"} for item in fields[6:]))


def compare(source, query):
    tables = source["tables"]
    require(query("SHOW CREATE DATABASE atlas_of_reading;").split("\t", 1)[1]
            == source["schema_ddl"])
    for name in archive.TABLES:
        saved = tables[name]
        ddl = query(f"SHOW CREATE TABLE `{name}`;").split("\t", 1)[1]
        require(drill.canonical(ddl.encode()) == drill.canonical(saved["ddl"].encode()))
        # A leading marker keeps empty strings distinct from NULL and line breaks.
        cols = ",".join(f"IF(`{c}` IS NULL,'N',CONCAT('V',HEX(CAST(`{c}` AS BINARY))))"
                        for c, _ in saved["columns"])
        order = ",".join(f"`{c}`" for c, _ in saved["columns"][:2 if name in archive.TABLES[5:] else 1])
        lines = query(f"SELECT {cols} FROM `{name}` ORDER BY {order};").splitlines()
        expected = ["\t".join("N" if v is None else "V" + v.encode().hex().upper()
                              for v in row) for row in saved["rows"]]
        require(lines == expected)
    require(tuple(drill.TABLES) == archive.TABLES)
    counts = list(map(int, query(drill.CHECK).split()))
    require(counts == [8, 8, 0, 10, 0] + [tables[t]["count"] for t in archive.TABLES])
    require(query("SELECT @@foreign_key_checks;") == "1")
    print("Verified schema, 8 tables,", sum(counts[5:]), "rows, 10 FKs, 0 invalid links")
    print("Verified access metadata for 3 accounts; no archived grants applied")


def restore(source):
    drill.local_only()
    name = "atlas-legacy-drill-" + secrets.token_hex(8)
    init = """
    set -eu
    umask 077
    openssl rand -hex 32 > /dev/shm/restore-key
    exec docker-entrypoint.sh mysqld --skip-networking --mysqlx=OFF --skip-log-bin \
        --general-log=OFF --slow-query-log=OFF --performance-schema=OFF \
        --innodb-buffer-pool-size=32M --innodb-redo-log-capacity=16M \
        --max-connections=5 --table-open-cache=64 --table-definition-cache=400 \
        --character-set-server=utf8mb4 --collation-server=utf8mb4_general_ci
    """
    cid = drill.docker("run", "--detach", "--rm", "--pull=never", "--network=none",
        "--name", name, "--log-driver=none", "--memory=448m", "--memory-swap=448m",
        "--cpus=0.75", "--tmpfs", "/var/lib/mysql:rw,size=256m",
        "--tmpfs", "/tmp:rw,size=32m", "-e", "MYSQL_RANDOM_ROOT_PASSWORD=yes",
        "-e", "MYSQL_ROOT_HOST=localhost", "-e", "MYSQL_PASSWORD_FILE=/dev/shm/restore-key",
        "-e", "MYSQL_DATABASE=" + archive.DB, "-e", "MYSQL_USER=" + drill.RESTORE,
        "--entrypoint", "sh", drill.IMAGE, "-c", init).decode().strip()
    require(re.fullmatch("[0-9a-f]{64}", cid))
    print("Temporary container:", name, flush=True)

    def query(sql):
        args = drill.MYSQL + ["--raw", "--skip-reconnect", archive.DB]
        return drill.client(cid, args, sql.encode()).decode().rstrip("\r\n")

    try:
        check_container(cid, name)
        for _ in range(100):
            if drill.docker("exec", cid, "cat", "/proc/1/comm").strip() == b"mysqld":
                try:
                    result = query("SELECT DATABASE(),@@hostname,CURRENT_USER(),"
                                   "@@skip_networking,@@log_bin,@@foreign_key_checks; SHOW TABLES;")
                    break
                except subprocess.CalledProcessError:
                    pass
            time.sleep(1)
        else:
            raise TimeoutError()
        require(result.split() == [archive.DB, cid[:12], drill.RESTORE + "@%", "1", "0", "1"])
        print("Verified offline target", query("SELECT VERSION();"), flush=True)
        query("\n".join(t["ddl"] + ";" for t in source["tables"].values()))
        query(inserts(source["tables"]))
        compare(source, query)
    finally:
        if drill.docker("ps", "-q", "--no-trunc", "--filter", "id=" + cid).strip() == cid.encode():
            drill.docker("stop", "-t", "40", cid)
        for _ in range(15):
            if not drill.docker("ps", "-aq", "--filter", "id=" + cid).strip():
                print("Temporary container removed")
                break
            time.sleep(1)
        else:
            raise RuntimeError("Removal not verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("filename")
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    started = time.monotonic()
    try:
        restore(load(args.filename, args.sha256))
    except Exception as exc:
        sys.exit("Drill failed: " + type(exc).__name__)
    print("Elapsed seconds", round(time.monotonic() - started, 1))
