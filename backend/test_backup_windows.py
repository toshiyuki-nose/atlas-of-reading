import copy
import subprocess
import unittest
from unittest.mock import patch

import backup_windows as backup


def fixture():
    tables = {
        name: dict(ddl=f"CREATE TABLE `{name}` (v TEXT)", columns=[["v", "text"]],
                   rows=[[None], [""], ["読書"]], count=3)
        for name in backup.TABLES
    }
    return {"format": "atlas-windows-8-3-v1",
            "source": {"database": backup.DB, "tables": tables},
            "access": {"privileges": copy.deepcopy(backup.GRANTS_82)}}


class LegacyArchiveTests(unittest.TestCase):
    def test_scope(self):
        data = fixture()
        self.assertEqual(sum(backup.validate(data).values()), 24)
        data["source"]["database"] = "atlas_of_reading_test"
        with self.assertRaises(ValueError):
            backup.validate(data)

    def test_incomplete_data(self):
        for mutation in ("account", "table", "row", "column"):
            with self.subTest(mutation=mutation):
                data = fixture()
                tables = data["source"]["tables"]
                if mutation == "account":
                    del data["access"]["privileges"]["atlas_admin"]
                elif mutation == "table":
                    del tables["users"]
                elif mutation == "row":
                    tables["books"]["rows"].pop()
                else:
                    tables["books"]["rows"][0].pop()
                with self.assertRaises(ValueError):
                    backup.validate(data)

    def test_wrong_config_never_connects(self):
        with patch.object(backup, "dotenv_values", return_value={"DB_PORT": "13307"}), \
                patch.object(backup.mysql.connector, "connect") as connect:
            with self.assertRaises(ValueError):
                backup.snapshot()
            connect.assert_not_called()

    @unittest.skipUnless(backup.PS.exists(), "Windows DPAPI required")
    def test_protected_round_trip(self):
        plain = b"synthetic only"
        cipher = backup.dpapi(plain)
        self.assertNotEqual(plain, cipher)
        self.assertEqual(backup.dpapi(cipher, decrypt=True), plain)
        with self.assertRaises(subprocess.CalledProcessError):
            backup.dpapi(cipher[:-1] + bytes([cipher[-1] ^ 1]), decrypt=True)
