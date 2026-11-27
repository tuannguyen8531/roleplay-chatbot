"""Regression checks for the unified backend validation command."""

import subprocess
import unittest
from unittest.mock import patch

from src.cli.test import main
from src.paths import PROJECT_ROOT


class ValidationTests(unittest.TestCase):
    def test_default_runs_all_stages_and_reports_failure(self):
        results = [
            subprocess.CompletedProcess([], 0, stdout="All checks passed!", stderr=""),
            subprocess.CompletedProcess([], 0, stdout="Files already formatted", stderr=""),
            subprocess.CompletedProcess([], 1, stdout="Type error", stderr=""),
            subprocess.CompletedProcess([], 0, stdout="16 passed", stderr=""),
        ]
        with patch("src.cli.test.subprocess.run", side_effect=results) as run, patch("builtins.print") as output:
            status = main([])
        self.assertEqual(status, 1)
        self.assertEqual([call.args[0][2] for call in run.call_args_list], ["ruff", "ruff", "pyright", "pytest"])
        self.assertTrue(all(call.kwargs["cwd"] == PROJECT_ROOT for call in run.call_args_list))
        self.assertTrue(any("FAIL pyright" in str(call) for call in output.call_args_list))
        self.assertTrue(any("PASS pytest" in str(call) for call in output.call_args_list))

    def test_fix_and_pytest_arguments(self):
        success = subprocess.CompletedProcess([], 0, stdout="ok", stderr="")
        with patch("src.cli.test.subprocess.run", return_value=success) as run, patch("builtins.print"):
            self.assertEqual(main(["--fix", "--", "--ignore=tests/api", "-k", "chat"]), 0)
        commands = [call.args[0] for call in run.call_args_list]
        self.assertIn("--fix", commands[0])
        self.assertNotIn("--unsafe-fixes", commands[0])
        self.assertNotIn("--check", commands[1])
        self.assertEqual(commands[-1][-3:], ["--ignore=tests/api", "-k", "chat"])

    def test_skip_flags_run_only_selected_stage(self):
        success = subprocess.CompletedProcess([], 0, stdout="ok", stderr="")
        with patch("src.cli.test.subprocess.run", return_value=success) as run, patch("builtins.print"):
            self.assertEqual(main(["--no-lint", "--no-format", "--no-pyright", "--", "-k", "chat"]), 0)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][2], "pytest")
        self.assertEqual(run.call_args.args[0][-2:], ["-k", "chat"])
