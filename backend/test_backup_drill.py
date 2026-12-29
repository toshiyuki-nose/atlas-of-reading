import subprocess
import unittest
from unittest.mock import patch

import backup_drill as drill


class DrillTests(unittest.TestCase):
    def test_refuse_path_before_docker_run(self):
        with patch.object(drill, "local_only"), patch.object(drill, "docker") as docker:
            with self.assertRaises(ValueError):
                drill.verify("../20260101-000000-01234567.dpapi")
            docker.assert_not_called()

    def test_invalid_link_prevents_dump(self):
        with patch.object(drill, "client", return_value=b"8 8 0 10 1 1 1 2 2 2 1 0 2") as client:
            with self.assertRaises(ValueError):
                drill.snapshot("test", source=True)
            client.assert_called_once()

    def test_wrong_or_nonempty_target_blocks_import(self):
        cid = b"a" * 64
        for answer in (b"wrong", b"atlas_restore aaaaaaaaaaaa atlas_restore@% 1 books"):
            with patch.object(drill, "local_only"), patch.object(drill, "read_backup"), \
                    patch.object(drill, "docker", side_effect=[cid, b"mysqld", cid, b""]) as docker, \
                    patch.object(drill, "client", return_value=answer) as client:
                with self.assertRaises(ValueError):
                    drill.verify("fixture")
                client.assert_called_once()
                docker.assert_called_with("stop", "-t", "40", cid.decode())

    def test_tampering_fails_decryption(self):
        protected = bytearray(drill.protect(b"test fixture"))
        protected[-1] ^= 1
        with self.assertRaises(subprocess.CalledProcessError):
            drill.protect(protected, decrypt=True)

    def test_only_redundant_charset_is_ignored(self):
        col = b"  `title` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NULL,"
        short = col.replace(b" CHARACTER SET utf8mb4", b"")
        self.assertEqual(drill.canonical(col), short)
        for change in (col.replace(b"200", b"201"), col.replace(b"general", b"unicode"),
                       col.replace(b" NULL", b" NOT NULL")):
            self.assertNotEqual(drill.canonical(change), short)
        insert = b"INSERT INTO notes VALUES ('" + col + b"');"
        self.assertEqual(drill.canonical(insert), insert)
        text = b"  `description` text CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci,"
        self.assertEqual(drill.canonical(text), text.replace(b" CHARACTER SET utf8mb4", b""))
