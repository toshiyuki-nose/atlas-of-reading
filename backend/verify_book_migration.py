"""BOOK-001: synthetic data only, in a new offline tmpfs MySQL 8.4 container."""
import re
import secrets
import subprocess
import sys
import time

import backup_drill as drill
from backup_drill import require
from verify_windows_restore import check_container

DB = "atlas_book_001_test"
SQL = drill.ROOT / "database"
MIGRATION = SQL / "migrations" / "book_001"
FIXTURE = """
INSERT INTO users (id,name,email,password_hash) VALUES
(1,'A','a@example.invalid','unused'),(2,'B','b@example.invalid','unused');
INSERT INTO books (id,user_id,title,subtitle,isbn,language,published_year) VALUES
(1,1,'書名だけ','  ',NULL,'',NULL),
(2,1,'同名','副題📚','0-TEST','ja',2020),
(3,1,'同名',NULL,'0-TEST',NULL,2020),
(4,2,'別の利用者',NULL,NULL,NULL,1985);
INSERT INTO authors (id,name) VALUES (1,'著者');
INSERT INTO book_authors VALUES (2,1);
INSERT INTO themes (id,user_id,name) VALUES (1,1,'直接'),(2,1,'メモ');
INSERT INTO book_themes VALUES (2,1);
INSERT INTO notes (id,user_id,book_id,location,content) VALUES
(1,1,2,'p.10','本文'),(2,1,NULL,NULL,'独立');
INSERT INTO note_themes VALUES (1,1),(1,2),(2,2);
"""


def rejects(query, sql, errno):
    try:
        query(sql)
    except subprocess.CalledProcessError as exc:
        require(f"ERROR {errno} ".encode() in exc.stderr)
        return
    raise AssertionError("unexpected SQL success")


def verify(query, hostname):
    ddl = SQL / "DDL" / "tables"
    query("\n".join((ddl / (t + ".sql")).read_text(encoding="utf-8")
                    for t in drill.TABLES) + FIXTURE)

    def original():
        rows = []
        for table in drill.TABLES:
            columns = ("id,user_id,title,subtitle,isbn,language,published_year,category,"
                       "created_at,updated_at" if table == "books" else "*")
            rows.append(query(f"SELECT {columns} FROM {table} ORDER BY 1,2;"))
        return rows

    before = original()
    # Hostname is the validated hexadecimal prefix of our own Docker ID.
    guard = (MIGRATION / "00_preflight.sql").read_text(encoding="utf-8")
    schema = (MIGRATION / "01_schema.sql").read_text(encoding="utf-8")
    fill = (MIGRATION / "02_backfill.sql").read_text(encoding="utf-8")
    prefix = f"SET @verified_container = '{hostname}';\n" + guard + "\n"
    rejects(query, "SET @verified_container = 'wrong';\n" + guard + "\n" + schema, 3819)
    for values in ("'　',NULL", "'invalid',0"):
        rejects(query, "START TRANSACTION; INSERT INTO books (user_id,title,published_year) "
                f"VALUES (1,{values});\n" + prefix, 3819)
    rejects(query, "START TRANSACTION; INSERT INTO notes (user_id,book_id,content) "
            "VALUES (2,1,'invalid');\n" + prefix, 3819)
    query(prefix + schema)
    rejects(query, prefix + schema, 3819)
    require(query(prefix + fill) == "3")
    require(query(prefix + fill) == "0")
    require(original() == before)
    require(query("SELECT COUNT(*) FROM book_copies;") == "0")
    require(query("SELECT COUNT(*) FROM book_editions WHERE book_id=1 OR "
                  "published_month IS NOT NULL OR published_day IS NOT NULL OR "
                  "isbn_normalized IS NOT NULL;") == "0")
    require(query("SELECT book_id,published_year FROM book_editions ORDER BY book_id;")
            == "2\t2020\n3\t2020\n4\t1985")
    print("PASS: identity, links, 8 original tables, 3 editions, 0 copies, repeat +0")

    edition = "INSERT INTO book_editions (user_id,book_id,published_year,published_month,"
    rejects(query, edition + "published_day) VALUES (2,2,2024,1,1);", 1452)
    for date in ("NULL,1,NULL", "2024,NULL,1", "0,NULL,NULL", "2024,13,1", "2024,1,32"):
        rejects(query, edition + f"published_day) VALUES (1,2,{date});", 3819)
    rejects(query, "INSERT INTO books (user_id,title) VALUES (1,'　 ');", 3819)
    require(query("START TRANSACTION; INSERT INTO books (user_id,title) VALUES "
                  "(1,REPEAT('本',300)); SELECT CHAR_LENGTH(title) FROM books "
                  "WHERE id=LAST_INSERT_ID(); ROLLBACK;") == "300")
    rejects(query, "INSERT INTO books (user_id,title) VALUES (1,REPEAT('本',301));", 1406)
    rejects(query, "INSERT INTO book_editions (user_id,book_id,page_count) VALUES (1,2,0);", 3819)
    rejects(query, "INSERT INTO book_editions (user_id,book_id,legacy_book_id) "
            "VALUES (1,2,3);", 3819)
    rejects(query, "INSERT INTO book_editions (user_id,book_id,legacy_book_id) "
            "VALUES (1,2,2);", 1062)
    copies = ("INSERT INTO book_copies (user_id,edition_id,holding_status) "
              "SELECT {},id,'{}' FROM book_editions WHERE legacy_book_id=2;")
    rejects(query, copies.format(2, "owned"), 1452)
    rejects(query, copies.format(1, "other"), 3819)
    query(copies.format(1, "owned") + copies.format(1, "borrowed") +
          "INSERT INTO book_editions (user_id,book_id,format) VALUES (1,2,'ebook'),(1,2,'print');")
    require(query(prefix + fill) == "0")
    require(query("SELECT COUNT(*) FROM book_copies;") == "2")
    require(query("SELECT COUNT(*) FROM book_editions;") == "5")
    print("PASS: owner boundaries, dates, title, pages, multiple editions and copies")

    query("INSERT INTO books (id,user_id,title,language) VALUES "
          "(100,1,'conflict','ja'),(101,1,'new','en');"
          "INSERT INTO book_editions (user_id,book_id,legacy_book_id,language) "
          "VALUES (1,100,100,'JA');")
    rejects(query, prefix + fill, 3819)
    require(query("SELECT book_id,language FROM book_editions WHERE book_id>=100;") == "100\tJA")
    print("PASS: case-only conflict stops migration and rolls back pending rows")


def main():
    drill.local_only()
    name = "atlas-book-001-" + secrets.token_hex(8)
    init = """
    set -eu
    umask 077
    openssl rand -hex 32 > /dev/shm/restore-key
    exec docker-entrypoint.sh mysqld --skip-networking --mysqlx=OFF --skip-log-bin \
        --performance-schema=OFF --innodb-buffer-pool-size=32M --innodb-redo-log-capacity=16M \
        --max-connections=5 --character-set-server=utf8mb4 --collation-server=utf8mb4_general_ci
    """
    cid = drill.docker("run", "--detach", "--rm", "--pull=never", "--network=none",
        "--name", name, "--log-driver=none", "--memory=512m", "--memory-swap=512m",
        "--cpus=0.75", "--tmpfs", "/var/lib/mysql:rw,size=256m", "--tmpfs", "/tmp:rw,size=32m",
        "-e", "MYSQL_RANDOM_ROOT_PASSWORD=yes", "-e", "MYSQL_ROOT_HOST=localhost",
        "-e", "MYSQL_PASSWORD_FILE=/dev/shm/restore-key", "-e", "MYSQL_DATABASE=" + DB,
        "-e", "MYSQL_USER=" + drill.RESTORE, "--entrypoint", "sh", drill.IMAGE, "-c", init
    ).decode().strip()
    require(re.fullmatch("[0-9a-f]{64}", cid))
    print("Temporary:", name, flush=True)

    def query(sql):
        args = drill.MYSQL + ["--skip-reconnect", DB]
        return drill.client(cid, args, sql.encode()).decode().rstrip("\r\n")

    try:
        check_container(cid, name)
        for _ in range(90):
            if drill.docker("exec", cid, "cat", "/proc/1/comm").strip() == b"mysqld":
                try:
                    identity = query("SELECT DATABASE(),@@hostname,CURRENT_USER(),"
                                     "@@skip_networking,@@log_bin,VERSION(); SHOW TABLES;").split()
                    break
                except subprocess.CalledProcessError:
                    pass
            time.sleep(1)
        else:
            raise TimeoutError()
        require(len(identity) == 6 and identity[:5] == [DB, cid[:12], drill.RESTORE + "@%", "1", "0"]
                and identity[5].startswith("8.4."))
        print("Verified offline MySQL", identity[5], flush=True)
        verify(query, cid[:12])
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
    try:
        main()
    except subprocess.CalledProcessError as error:
        code = re.search(rb"ERROR (\d+).*?at line (\d+)", error.stderr or b"")
        print("STOP: command failed", code.groups() if code else error.returncode)
        sys.exit(1)
