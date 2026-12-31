import unittest
from unittest.mock import patch

import verify_windows_restore as drill


class RestoreTests(unittest.TestCase):
    def test_reject_path_and_wrong_digest_before_decrypting(self):
        name = "legacy-20261230T000000Z-00000000.dpapi"
        with patch.object(drill.archive, "dpapi") as decrypt:
            with self.assertRaises(ValueError):
                drill.load("../" + name, "0" * 64)
            with patch("pathlib.Path.is_file", return_value=True), \
                    patch("pathlib.Path.read_bytes", return_value=b"fixture"):
                with self.assertRaises(ValueError):
                    drill.load(name, "0" * 64)
            decrypt.assert_not_called()

    def test_reject_shared_or_networked_target(self):
        base = f"/fake {drill.drill.IMAGE} none none true {{}}"
        for fields in (base.replace(" none ", " bridge ", 1), base + " volume:/var/lib/mysql",
                       base.replace("{}", '{"3306/tcp":1}'), base.replace("/fake", "/other")):
            with patch.object(drill.drill, "docker", side_effect=[
                    fields.encode(), b'{"/tmp":"rw","/var/lib/mysql":"rw"}']):
                with self.assertRaises(ValueError):
                    drill.check_container("a" * 64, "fake")

    def test_prepared_parameters(self):
        sample = "架空の本 ' \\ \n"
        tables = {name: {"columns": [["v", "text"]], "rows": [[sample], [""], [None]]}
                  for name in drill.archive.TABLES}
        sql = drill.inserts(tables)
        self.assertNotIn(sample, sql)
        self.assertIn(sample.encode().hex(), sql)
        self.assertIn("CONVERT(X'' USING utf8mb4)", sql)
        self.assertIn("@p0=NULL", sql)
        self.assertEqual(sql.count("EXECUTE ins USING"), 24)
        self.assertNotIn("FOREIGN_KEY_CHECKS", sql.upper())

    def test_changed_cell_fails_even_with_same_count(self):
        ddl = "CREATE TABLE `users` (v TEXT)"
        source = {"schema_ddl": "fixture", "tables": {
            "users": {"ddl": ddl, "columns": [["v", "text"]], "rows": [["A"]]}}}
        results = iter(["db\tfixture", "users\t" + ddl, "V42"])
        with self.assertRaises(ValueError):
            drill.compare(source, lambda _: next(results))
