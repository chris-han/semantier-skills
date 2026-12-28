"""Stage reviewed local Git objects for the existing offline Marketplace mount."""
import argparse
import json
from pathlib import Path
import re
import subprocess

import yaml
from hermes_cli.semantier_plugin_catalog import approved_application_releases, verify_release_tree


def stage(root, destination):
    # The handoff is a new, unpublished directory. Never update a serving tree.
    destination.mkdir(exist_ok=False)
    index = (root / "marketplace/index.json").read_bytes()
    catalog = json.loads(index)
    if catalog["source"] != "static-index":
        raise ValueError("Expected the first-party offline index")
    for row in catalog["skills"]:
        if "application" not in row:
            continue
        name = row["name"]
        path = "plugins/" + name
        if (not re.fullmatch("[a-z0-9][a-z0-9_-]*", name)
                or row["id"] != "chris-han/semantier-skills/" + path
                or row["repo"] != "https://github.com/chris-han/semantier-skills"):
            raise ValueError("Unexpected application owner")
        releases, device_declarations = approved_application_releases(row, with_operations=True)
        for release in releases:
            ref = release["package_ref"]
            if (not re.fullmatch("[a-f0-9]{40}", ref) or release["path"] != path
                    or release["id"] != row["id"] or release["source"] != "custom-marketplace"):
                raise ValueError("Invalid release identity")
            folder = destination / "releases" / ref / path
            folder.mkdir(parents=True)
            entries = subprocess.check_output(["git", "ls-tree", "-rz", ref + ":" + path], cwd=root)
            for entry in entries.rstrip(b"\0").split(b"\0"):
                info, relative = entry.decode().split("\t", 1)
                mode, kind, sha = info.split()
                if (kind != "blob" or mode != "100644" or "\\" in relative
                        or any(part in ("", ".", "..", ".git", "__pycache__") for part in relative.split("/"))):
                    raise ValueError("Invalid release member")
                target = folder / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(subprocess.check_output(["git", "cat-file", "blob", sha], cwd=root))
            operations = device_declarations.get(ref, ())
            verify_release_tree(release, yaml.safe_load((folder / "plugin.yaml").read_bytes()), folder, device_operations=operations, strict_manifest=True)
            if ref == row["package_ref"]:
                verify_release_tree(release, yaml.safe_load((root / path / "plugin.yaml").read_bytes()), root / path, device_operations=operations, strict_manifest=True)
    # This is the releases overlay only, paired with the unchanged reviewed index.
    if index != (root / "marketplace/index.json").read_bytes():
        raise ValueError("Catalog changed during staging")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    stage(Path(__file__).resolve().parents[1], parser.parse_args().destination)
