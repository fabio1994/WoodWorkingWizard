"""Wrap a WoodWorkingWizard distribution for Fusion's AddIns directory."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
import tempfile
import unicodedata
import zipfile


NAME = "WoodWorkingWizard"
ADDIN_ID = "com.fabio.woodworkingwizard"
MAX_ZIP = 150 * 1024**2
MAX_EXPANDED = 450 * 1024**2
RELEASE_TAG = re.compile(r"v?(\d+(?:\.\d+){1,3})", re.ASCII)
RESERVED = re.compile(r"CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]", re.I)


def distribution_files(archive):
    entries = archive.infolist()
    if len(entries) > 15_000 or sum(entry.file_size for entry in entries) > MAX_EXPANDED:
        raise ValueError("Distribution exceeds the package size limits.")
    seen = {}
    files = {}
    for entry in entries:
        name = entry.orig_filename.removesuffix("/")
        parts = name.split("/")
        if stat.S_ISLNK(entry.external_attr >> 16) or any(
            part in ("", ".", "..")
            or part.endswith((" ", "."))
            or re.search(r'[\x00-\x1f<>:"\\|?*]', part)
            or RESERVED.fullmatch(part.split(".", 1)[0].rstrip())
            for part in parts
        ):
            raise ValueError(f"Unsupported distribution path: {name!r}")
        for length in range(1, len(parts) + 1):
            prefix = "/".join(parts[:length])
            is_dir = length < len(parts) or entry.is_dir()
            key = unicodedata.normalize("NFC", prefix.casefold())
            if seen.setdefault(key, (prefix, is_dir)) != (prefix, is_dir):
                raise ValueError(f"Conflicting distribution path: {prefix!r}")
        if entry.is_dir():
            continue
        if name in files:
            raise ValueError(f"Duplicate distribution file: {name!r}")
        files[name] = entry
    if files and all(path.startswith(f"{NAME}/") for path in files):
        files = {path.removeprefix(f"{NAME}/"): entry for path, entry in files.items()}
    return files


def package(source, tag, output):
    match = RELEASE_TAG.fullmatch(tag)
    if not match:
        raise ValueError("Use a numeric release tag such as v2.2.0.")
    version = match[1]
    result = output / f"CommunityStore-{NAME}-{version}.zip"
    with zipfile.ZipFile(source) as incoming:
        files = distribution_files(incoming)
        manifest_name = f"{NAME}.manifest"
        manifest_entry = files.get(manifest_name)
        if not manifest_entry or manifest_entry.file_size > 32_768 or f"{NAME}.py" not in files:
            raise ValueError(f"Expected {manifest_name} and {NAME}.py in the distribution folder.")
        manifest = json.loads(incoming.read(manifest_entry).decode("utf-8-sig"))
        if (
            manifest.get("autodeskProduct") not in {"Fusion", "Fusion360"}
            or manifest.get("type") != "addin"
            or manifest.get("id") != ADDIN_ID
            or manifest.get("version") != version
        ):
            raise ValueError("Check the WoodWorkingWizard manifest ID, add-in type and version against the tag.")
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output) as temporary:
            staged = Path(temporary) / result.name
            with zipfile.ZipFile(staged, "w", compression=zipfile.ZIP_DEFLATED) as outgoing:
                for name, entry in sorted(files.items()):
                    with incoming.open(entry) as reader, outgoing.open(f"{NAME}/{name}", "w") as writer:
                        shutil.copyfileobj(reader, writer)
                if "license" not in {name.casefold() for name in files}:
                    license_path = Path(__file__).resolve().parents[1] / "LICENSE"
                    outgoing.write(license_path, f"{NAME}/LICENSE")
            if staged.stat().st_size > MAX_ZIP:
                raise ValueError("Packaged ZIP exceeds the download size limit.")
            with staged.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            staged.replace(result)
    result.with_suffix(".zip.sha256").write_text(f"{digest}  {result.name}\n", encoding="ascii")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("distribution", type=Path)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--output", type=Path, default=Path("dist"))
    args = parser.parse_args()
    print(package(args.distribution, args.tag, args.output))
