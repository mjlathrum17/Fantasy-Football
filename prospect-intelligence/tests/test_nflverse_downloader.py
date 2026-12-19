import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from io import BytesIO

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "download_nflverse_assets.py"


class FakeResponse:
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self): return b"season,round,pick\n2025,1,1\n"


def load_module():
    spec = importlib.util.spec_from_file_location("download_nflverse_assets", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NflverseDownloaderTests(unittest.TestCase):
    def test_downloads_pinned_csv_and_writes_checksum_receipt(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = {
                "source": "nflverse-data",
                "license": "CC-BY-4.0",
                "licenseUrl": "https://github.com/nflverse/nflverse",
                "releasePages": {"draft_picks": "https://github.com/nflverse/nflverse-data/releases/tag/draft_picks"},
                "assets": [{
                    "dataset": "draft_picks",
                    "releaseTag": "draft_picks",
                    "url": "https://github.com/nflverse/nflverse-data/releases/download/draft_picks/draft_picks.csv"
                }]
            }
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with patch.object(module, "urlopen", return_value=FakeResponse()):
                with patch("sys.argv", ["download", "--manifest", str(manifest_path), "--output-dir", str(root / "out")]):
                    self.assertEqual(module.main(), 0)
            receipt = json.loads((root / "out" / "download-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["files"][0]["file"], "draft_picks.csv")
            self.assertEqual(len(receipt["files"][0]["sha256"]), 64)

    def test_rejects_share_alike_license(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = {
                "source": "nflverse-data",
                "license": "CC-BY-SA-4.0",
                "licenseUrl": "https://github.com/nflverse/nflverse",
                "releasePages": {"ftn": "https://github.com/nflverse/nflverse-data/releases/tag/ftn"},
                "assets": [{"releaseTag": "ftn", "url": "https://github.com/nflverse/nflverse-data/releases/download/ftn/file.csv"}]
            }
            path = root / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with patch("sys.argv", ["download", "--manifest", str(path), "--output-dir", str(root / "out")]):
                with self.assertRaises(SystemExit):
                    module.main()


if __name__ == "__main__":
    unittest.main()
