"""Exercise the distribution formats used by WoodWorkingWizard releases."""
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from package_release import ADDIN_ID, NAME, package


class PackageTests(unittest.TestCase):
    def distribution(self, location, prefix="", extra=None):
        manifest = {"autodeskProduct": "Fusion360", "type": "addin", "id": ADDIN_ID, "version": "2.2.0"}
        with zipfile.ZipFile(location, "w") as archive:
            archive.writestr(f"{prefix}{NAME}.manifest", json.dumps(manifest))
            archive.writestr(f"{prefix}{NAME}.py", "def run(context): pass\n")
            archive.writestr(f"{prefix}resources/icon.png", b"fixture")
            if extra:
                archive.writestr(extra, b"fixture")

    def test_flat_and_wrapped_distributions(self):
        for prefix in ("", f"{NAME}/"):
            with self.subTest(prefix=prefix), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "Distribution-2.2.0.zip"
                self.distribution(source, prefix)
                result = package(source, "v2.2.0", Path(directory))
                with zipfile.ZipFile(result) as archive:
                    self.assertTrue(all(path.startswith(f"{NAME}/") for path in archive.namelist()))
                    self.assertEqual(archive.read(f"{NAME}/resources/icon.png"), b"fixture")
                    self.assertIn(f"{NAME}/LICENSE", archive.namelist())

    def test_rejects_mismatched_version_and_unsafe_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "Distribution.zip"
            self.distribution(source)
            with self.assertRaisesRegex(ValueError, "version"):
                package(source, "v2.2.1", Path(directory))
            self.distribution(source, extra="../unexpected.py")
            with self.assertRaisesRegex(ValueError, "Unsupported distribution path"):
                package(source, "v2.2.0", Path(directory))
