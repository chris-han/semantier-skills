"""Download and replay immutable SKFEF datasets in the active Hermes profile."""
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from zipfile import BadZipFile, ZipFile

_CATALOG = Path(__file__).with_name("datasets.json")
_MEMBER = re.compile(r"[A-Za-z0-9_-]+(?:[./-][A-Za-z0-9_-]+)*")
_MAX_BYTES = 16 * 1024 * 1024
_RESERVED = re.compile(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", re.IGNORECASE)


class _HttpsRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("Dataset redirect must use HTTPS")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _catalog():
    return json.loads(_CATALOG.read_bytes())["datasets"]


def _entry(args):
    for entry in _catalog():
        if (entry["id"], entry["version"]) == (args.get("id"), args.get("version")):
            return entry
    raise ValueError("Unknown dataset or version")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _download(entry):
    url = entry["download_url"]
    length = entry["bytes"]
    if urlsplit(url).scheme != "https" or not 0 < length <= _MAX_BYTES:
        raise ValueError("Invalid dataset catalog route")
    with build_opener(_HttpsRedirects()).open(url, timeout=30) as response:
        if response.status != 200:
            raise ValueError("Dataset server did not return complete bytes")
        return response.read(length + 1)


def _members(entry, blob):
    if len(blob) != entry["bytes"] or _sha(blob) != entry["sha256"]:
        raise ValueError("Dataset ZIP size or SHA-256 mismatch")
    with ZipFile(io.BytesIO(blob)) as archive:
        info = archive.infolist()
        names = [row.filename for row in info]
        if (len(names) != len({name.casefold() for name in names}) or
                sum(row.file_size for row in info) > _MAX_BYTES or
                any(not _MEMBER.fullmatch(name) or any(
                    part in {".", ".."} or _RESERVED.fullmatch(part.split(".", 1)[0])
                    for part in name.split("/")
                ) or name == "package.zip" for name in names)):
            raise ValueError("Dataset ZIP has invalid members")
        files = {name: archive.read(name) for name in names}
    manifest = json.loads(files["manifest.json"])
    if (manifest["schema"], manifest["id"], manifest["version"], manifest["entrypoint"]) != (
            "skfef.dataset.v1", entry["id"], entry["version"], "tools/replay.py"):
        raise ValueError("Dataset manifest identity mismatch")
    payload = {k: v for k, v in files.items() if k != "manifest.json"}
    expected = {name: {"bytes": len(data), "sha256": _sha(data)} for name, data in payload.items()}
    if expected != manifest["members"] or manifest["entrypoint"] not in payload:
        raise ValueError("Dataset manifest member mismatch")
    return files


def _validate_install(entry, root):
    members = _members(entry, (root / "package.zip").read_bytes())
    if any((root / name).read_bytes() != data for name, data in members.items()):
        raise ValueError("Installed dataset bytes have changed")
    return members


def _install(entry, root):
    if root.exists():
        _validate_install(entry, root)
        return "ALREADY_INSTALLED"
    blob = _download(entry)
    members = _members(entry, blob)
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".skfef-", dir=root.parent) as temporary:
        staging = Path(temporary) / "package"
        staging.mkdir()
        (staging / "package.zip").write_bytes(blob)
        for name, data in members.items():
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        try:
            staging.rename(root)
        except OSError:
            if not root.exists():
                raise
            _validate_install(entry, root)
            return "ALREADY_INSTALLED"
    return "INSTALLED"


def _replay(entry, root):
    members = _validate_install(entry, root)
    # Run the verified copy in an isolated process. A temporary member tree
    # avoids executing profile-edited bytes between verification and dispatch.
    with tempfile.TemporaryDirectory(prefix="skfef-replay-") as temporary:
        work = Path(temporary)
        for name, data in members.items():
            path = work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        result = subprocess.run([sys.executable, "-I", str(work / "tools/replay.py")],
                                cwd=work, check=True, capture_output=True, timeout=25)
        return json.loads(result.stdout)


def manage_dataset(args, **kwargs):
    try:
        action = args.get("action")
        if action == "list":
            return json.dumps({"status": "CATALOG", "datasets": _catalog()})
        entry = _entry(args)
        from hermes_constants import get_hermes_home

        root = get_hermes_home() / "datasets" / entry["id"] / entry["version"]
        if action == "install":
            return json.dumps({"status": _install(entry, root), "id": entry["id"],
                               "version": entry["version"], "bytes": entry["bytes"],
                               "sha256": entry["sha256"]})
        if action == "replay":
            return json.dumps({"status": "REPLAYED", "result": _replay(entry, root)})
        raise ValueError("Unknown dataset action")
    except (OSError, ValueError, KeyError, BadZipFile, subprocess.SubprocessError) as exc:
        return json.dumps({"status": "DATASET_ERROR", "reason": str(exc)})


def setup_cli(parser):
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list", help="Show published dataset versions")
    for action in ("install", "replay"):
        command = commands.add_parser(action)
        command.add_argument("id")
        command.add_argument("dataset_version", metavar="version")


def dataset_cli(args):
    payload = manage_dataset({"action": args.action, "id": getattr(args, "id", None),
                              "version": getattr(args, "dataset_version", None)})
    print(payload)
    return int(json.loads(payload)["status"] == "DATASET_ERROR")
