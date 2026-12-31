import unittest
from unittest.mock import patch, Mock, call

import cleanup_windows as c


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.q = Mock()
        for name in ("identity", "inventory", "archive", "compare", "unrelated", "b.check_service"):
            p = patch("cleanup_windows." + name)
            setattr(self, name.split(".")[-1], p.start())
            self.addCleanup(p.stop)
        output = patch("builtins.print")
        output.start()
        self.addCleanup(output.stop)

    def test_default_read_only(self):
        c.run(self.q, "digest")
        self.q.assert_not_called()
        self.inventory.assert_called_once_with(self.q, True)

    def test_abort_on_preflight_failure(self):
        for check in (self.identity, self.compare, self.inventory):
            check.side_effect = ValueError
            with self.assertRaises(ValueError):
                c.run(self.q, "digest", execute=True)
            check.side_effect = None
            self.q.assert_not_called()

    def test_only_approved_targets_then_verify(self):
        c.run(self.q, "digest", execute=True)
        self.assertEqual(self.q.call_args_list, [
            call("DROP DATABASE `atlas_of_reading`"),
            call("DROP USER 'atlas_admin'@'localhost', 'atlas_app'@'localhost', 'atlas_ro'@'localhost'")])
        self.assertEqual(self.inventory.call_args_list, [call(self.q, True), call(self.q, False)])
        self.archive.assert_called_once_with("digest")
        self.check_service.assert_called_once()

    def test_no_retry(self):
        self.q.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            c.run(self.q, "digest", execute=True)
        self.q.assert_called_once_with(c.DROP_DB)

    def test_verify_only(self):
        c.run(self.q, "digest", verify_only=True)
        self.q.assert_not_called()
        self.compare.assert_not_called()
        self.inventory.assert_called_once_with(self.q, False)

    def test_unrelated_change_fails_verification(self):
        self.unrelated.side_effect = [1, 2]
        with self.assertRaises(ValueError):
            c.run(self.q, "digest", execute=True)


class InventoryTests(unittest.TestCase):
    def test_residual_session_or_grant_rejected(self):
        c.inventory(lambda *args: [], False)
        for table in ("mysql.db", "performance_schema.threads", "mysql.role_edges",
                      "referential_constraints", "mysql.user"):
            with self.assertRaises(ValueError):
                c.inventory(lambda sql, *args: [(1,)] if table in sql else [], False)
