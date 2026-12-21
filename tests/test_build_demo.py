"""Configuration regression tests; use only dummy public values."""
import json
from pathlib import Path
import tempfile
import unittest

from scripts.build_demo import configure_google_drive


class BuildConfigurationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.demo, self.dist = root / "demo", root / "dist"
        self.demo.mkdir()
        self.dist.mkdir()
        self.config = self.dist / "jupyter-lite.json"
        self.config.write_text(json.dumps({
            "jupyter-lite-schema-version": 0,
            "jupyter-config-data": {"otherSetting": "preserved"}}))
        self.local = {"googleDriveClientId": "local-client",
                      "googleDriveApiKey": "local-key", "googleDriveAppId": "123"}

    def write_local(self):
        (self.demo / "jupyter-lite.json").write_text(json.dumps({
            "jupyter-config-data": self.local}))

    def read_runtime(self):
        data = json.loads(self.config.read_text())
        self.assertEqual(data["jupyter-lite-schema-version"], 0)
        self.assertEqual(data["jupyter-config-data"]["otherSetting"], "preserved")
        return data["jupyter-config-data"]

    def test_local_configuration_survives_missing_generated_values(self):
        self.write_local()
        configure_google_drive(self.demo, self.dist, {})
        runtime = self.read_runtime()
        for key, value in self.local.items():
            self.assertEqual(runtime[key], value)

    def test_environment_overrides_local_configuration(self):
        self.write_local()
        configure_google_drive(self.demo, self.dist, {
            "GOOGLE_DRIVE_CLIENT_ID": " env-client ",
            "GOOGLE_DRIVE_API_KEY": "env-key", "GOOGLE_DRIVE_APP_ID": "456"})
        runtime = self.read_runtime()
        self.assertEqual(runtime["googleDriveClientId"], "env-client")
        self.assertEqual(runtime["googleDriveApiKey"], "env-key")
        self.assertEqual(runtime["googleDriveAppId"], "456")

    def test_partial_environment_does_not_modify_generated_file(self):
        self.write_local()
        before = self.config.read_bytes()
        with self.assertRaises(RuntimeError):
            configure_google_drive(self.demo, self.dist, {"GOOGLE_DRIVE_APP_ID": "456"})
        self.assertEqual(self.config.read_bytes(), before)

    def test_unconfigured_build_removes_stale_values(self):
        self.write_local()
        configure_google_drive(self.demo, self.dist, {})
        (self.demo / "jupyter-lite.json").unlink()
        configure_google_drive(self.demo, self.dist, {})
        self.assertEqual(self.read_runtime(), {"otherSetting": "preserved"})


if __name__ == "__main__":
    unittest.main()
