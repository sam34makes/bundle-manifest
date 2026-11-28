import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class BundleTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        self.manifest = self.root / "manifest.json"

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "bundle_manifest", *map(str, args)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def snapshot(self):
        result = self.cli("snapshot", self.bundle)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.manifest.write_bytes(result.stdout.encode("utf-8"))
        return json.loads(result.stdout)

    def test_snapshot_deterministic_and_verifies_nested_binary_file(self):
        (self.bundle / "sub").mkdir()
        content = b"\x00\xff\xab"
        (self.bundle / "sub" / "data.bin").write_bytes(content)
        (self.bundle / "empty.txt").touch()
        data = self.snapshot()
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["algorithm"], "sha256")
        self.assertEqual(list(data["files"]), ["empty.txt", "sub/data.bin"])
        self.assertEqual(
            data["files"]["sub/data.bin"],
            {"size": 3, "sha256": hashlib.sha256(content).hexdigest()},
        )
        self.assertEqual(
            self.cli("snapshot", self.bundle).stdout, self.manifest.read_bytes().decode("utf-8")
        )
        self.assertEqual(self.cli("verify", self.bundle, self.manifest).returncode, 0)

    def test_verification_reports_missing_extra_and_same_size_edits(self):
        for name in ("gone.txt", "edited.txt"):
            (self.bundle / name).write_bytes(b"alpha")
        self.snapshot()
        (self.bundle / "gone.txt").unlink()
        (self.bundle / "edited.txt").write_bytes(b"omega")
        (self.bundle / "extra.txt").touch()
        result = self.cli("verify", self.bundle, self.manifest, "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(
            json.loads(result.stdout),
            {
                "version": 1,
                "ok": False,
                "missing": ["gone.txt"],
                "extra": ["extra.txt"],
                "changed": ["edited.txt"],
            },
        )
        self.assertNotIn("omega", result.stdout)

    def test_rejects_manifest_with_ambiguous_or_unsafe_paths(self):
        entry = {"size": 0, "sha256": hashlib.sha256(b"").hexdigest()}
        for path in ("../outside", "/absolute", "dir//file", r"dir\file"):
            with self.subTest(path=path):
                self.manifest.write_text(
                    json.dumps(
                        {
                            "version": 1,
                            "algorithm": "sha256",
                            "files": {path: entry},
                        }
                    ),
                    encoding="utf-8",
                )
                result = self.cli("verify", self.bundle, self.manifest, "--format", "json")
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
        self.manifest.write_text(
            '{"version":1,"version":1,"algorithm":"sha256","files":{}}', encoding="utf-8"
        )
        self.assertEqual(self.cli("verify", self.bundle, self.manifest).returncode, 2)

    def test_rejects_symlink_without_reading_target(self):
        outside = self.root / "outside.txt"
        outside.write_text("outside private value", encoding="utf-8")
        self.snapshot()
        try:
            (self.bundle / "link.txt").symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("Creating symbolic links is unavailable on this platform.")
        for result in (
            self.cli("snapshot", self.bundle),
            self.cli("verify", self.bundle, self.manifest),
        ):
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("outside private value", result.stderr)

    def test_rejects_manifest_stored_inside_bundle(self):
        self.snapshot()
        internal = self.bundle / "manifest.json"
        internal.write_bytes(self.manifest.read_bytes())
        result = self.cli("verify", self.bundle, internal)
        self.assertEqual(result.returncode, 2)
        self.assertIn("outside", result.stderr)


if __name__ == "__main__":
    unittest.main()
