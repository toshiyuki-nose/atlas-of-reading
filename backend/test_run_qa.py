import os
import subprocess
import unittest
from unittest.mock import patch

import run_qa


@patch("run_qa.shutil.which", return_value="npm")
@patch("run_qa.subprocess.run")
class RunnerTests(unittest.TestCase):
    def setUp(self):
        output = patch("builtins.print")
        output.start()
        self.addCleanup(output.stop)

    @patch.dict(os.environ, ATLAS_ENV="mysql-test")
    def test_default_ignores_inherited_database(self, command, npm):
        run_qa.run()
        self.assertEqual(command.call_count, 3)
        for call in command.call_args_list:
            self.assertNotIn("ATLAS_ENV", call.kwargs["env"])
            self.assertTrue(call.kwargs["check"])
        self.assertEqual(os.environ["ATLAS_ENV"], "mysql-test")

    def test_only_integration_child_selects_mysql(self, command, npm):
        run_qa.run(True)
        self.assertEqual([c.kwargs["env"].get("ATLAS_ENV") for c in command.call_args_list],
                         [None, None, None, "mysql-test"])
        self.assertEqual(command.call_args.args[0][-1], "test_mysql_constraints")

    def test_stop_on_first_failure(self, command, npm):
        command.side_effect = subprocess.CalledProcessError(1, "test")
        with self.assertRaises(subprocess.CalledProcessError):
            run_qa.run(True)
        command.assert_called_once()
