"""Preflight не должен загружать пакеты под неподдерживаемым Python."""

import importlib.util
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "setup_env", Path(__file__).resolve().parents[1] / "scripts/setup_env.py"
)
setup_env = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup_env)


class SetupEnvTests(unittest.TestCase):
    def test_supported_versions(self):
        for version in ("3.11", "3.12", "3.13"):
            with self.subTest(version=version), patch.object(
                setup_env.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, version)
            ):
                setup_env.check_python("python")

    def test_unsupported_versions(self):
        for version in ("3.10", "3.14", "3.15", "4.0"):
            with self.subTest(version=version), patch.object(
                setup_env.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, version)
            ):
                with self.assertRaisesRegex(ValueError, "3.11–3.13"):
                    setup_env.check_python("python")

    def test_unsupported_python_stops_before_install(self):
        with patch("sys.argv", ["setup_env.py"]), patch.object(
            setup_env.shutil, "which", return_value="python"
        ), patch.object(setup_env, "check_python", side_effect=ValueError("unsupported")), patch.object(
            setup_env.subprocess, "run"
        ) as run:
            self.assertEqual(setup_env.main(), 1)
            run.assert_not_called()
