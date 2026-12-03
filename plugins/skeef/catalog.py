"""Read-only SKEEF portfolio discovery over the generated research catalog."""
from __future__ import annotations

import json
from pathlib import Path

from .datasets import dataset_cli

_CATALOG = Path(__file__).with_name("skeef_catalog.json")


def load_catalog() -> dict:
    catalog = json.loads(_CATALOG.read_bytes())
    if catalog.get("schema") != "skeef.plugin-catalog.v2":
        raise ValueError("Unsupported SKEEF plugin catalog")
    return catalog


def _matches(entry: dict, identifier: str) -> bool:
    return identifier in {
        entry["id"],
        f'{entry["id"]}@{entry["version"]}',
        entry.get("historical_identity"),
    }


def inspect_catalog(args, **kwargs) -> str:
    try:
        catalog = load_catalog()
        action = args.get("action", "list")
        if action == "list":
            group = args.get("group")
            entries = [row for row in catalog["entries"] if not group or row["group"] == group]
            return json.dumps({"status": "CATALOG", "framework": catalog["framework"],
                               "generated_from": catalog["generated_from"], "entries": entries},
                              ensure_ascii=False)
        if action == "show":
            identifier = args.get("id")
            entry = next((row for row in catalog["entries"] if _matches(row, identifier)), None)
            if entry is None:
                raise ValueError("Unknown SKEEF catalog entry")
            return json.dumps({"status": "FOUND", "entry": entry}, ensure_ascii=False)
        raise ValueError("Unknown catalog action")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return json.dumps({"status": "CATALOG_ERROR", "reason": str(exc)})


class _CatalogCli:
    @staticmethod
    def setup(parser) -> None:
        commands = parser.add_subparsers(dest="action", required=True)
        listing = commands.add_parser("list", help="List the unified benchmark portfolio")
        listing.add_argument("--group", choices=("tender-law", "skillflow", "workflow-rsi", "action-knowledge"))
        show = commands.add_parser("show", help="Inspect one dataset, protocol or completed study")
        show.add_argument("id")
        for action in ("install", "replay"):
            command = commands.add_parser(action, help=f"{action.title()} a supported immutable dataset package")
            command.add_argument("id")
            command.add_argument("dataset_version", metavar="version")
            if action == "install":
                command.add_argument("--archive", dest="archive_path")

    @staticmethod
    def run(args) -> int:
        if args.action in {"list", "show"}:
            payload = inspect_catalog({"action": args.action, "id": getattr(args, "id", None),
                                       "group": getattr(args, "group", None)})
            print(payload)
            return int(json.loads(payload)["status"] == "CATALOG_ERROR")
        return dataset_cli(args)


catalog_cli = _CatalogCli()
