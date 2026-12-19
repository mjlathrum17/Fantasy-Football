import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from io import BytesIO

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeResponse:
    status = 200
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self): return b'[{"player":"Test Player"}]'


class CfbdIngestionTests(unittest.TestCase):
    def test_fetch_json_uses_bearer_auth_and_year(self):
        module = load_module("ingest_cfbd", SCRIPTS / "ingest_cfbd.py")
        captured = {}
        def fake_urlopen(request, timeout):
            captured["url"] = request.full_url
            captured["auth"] = request.get_header("Authorization")
            captured["timeout"] = timeout
            return FakeResponse()
        with patch.object(module, "urlopen", fake_urlopen):
            payload, status = module.fetch_json("/stats/player/season", 2024, "test-secret")
        self.assertEqual(json.loads(payload)[0]["player"], "Test Player")
        self.assertEqual(status, 200)
        self.assertIn("year=2024", captured["url"])
        self.assertEqual(captured["auth"], "Bearer test-secret")
        self.assertEqual(captured["timeout"], 45)

    def test_missing_api_key_fails_before_any_request(self):
        module = load_module("ingest_cfbd", SCRIPTS / "ingest_cfbd.py")
        with patch.dict(os.environ, {}, clear=True):
            with patch.object(module, "urlopen") as request:
                with patch("sys.argv", ["ingest_cfbd.py"]):
                    self.assertEqual(module.main(), 2)
                request.assert_not_called()


class NflverseAuditTests(unittest.TestCase):
    def test_csv_headers_and_release_metadata_are_recorded(self):
        module = load_module("audit_nflverse_inputs", SCRIPTS / "audit_nflverse_inputs.py")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            csv_path = root / "draft.csv"
            csv_path.write_text("season,round,pick\n2024,1,1\n", encoding="utf-8")
            metadata_path = root / "metadata.json"
            metadata_path.write_text(json.dumps({
                "dataset": "draft_picks",
                "release_url": "https://github.com/nflverse/nflverse-data/releases/tag/draft_picks",
                "license_url": "https://github.com/nflverse/nflverse",
                "license": "CC-BY-4.0",
                "attribution": "nflverse",
                "upstreamProvider": "documented provider",
                "reviewedAt": "2026-12-19"
            }), encoding="utf-8")
            output = root / "audit.json"
            with patch("sys.argv", ["audit", "--metadata", str(metadata_path), "--output", str(output), str(csv_path)]):
                self.assertEqual(module.main(), 0)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["files"][0]["columns"], ["season", "round", "pick"])

    def test_share_alike_data_is_rejected_by_default(self):
        module = load_module("audit_nflverse_inputs", SCRIPTS / "audit_nflverse_inputs.py")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            csv_path = root / "charting.csv"
            csv_path.write_text("a\n1\n", encoding="utf-8")
            metadata_path = root / "metadata.json"
            metadata_path.write_text(json.dumps({
                "dataset": "ftn_charting",
                "release_url": "https://example.com/release",
                "license_url": "https://example.com/license",
                "license": "CC-BY-SA-4.0",
                "attribution": "provider"
            }), encoding="utf-8")
            with patch("sys.argv", ["audit", "--metadata", str(metadata_path), str(csv_path)]):
                with self.assertRaises(SystemExit):
                    module.main()


if __name__ == "__main__":
    unittest.main()
