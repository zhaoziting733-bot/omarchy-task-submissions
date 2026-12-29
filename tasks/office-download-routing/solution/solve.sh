#!/bin/bash
set -eu
cd /app
cat > office_kind.py <<'PY_KIND'
"""Classify the offline fixture from the package's published entry point."""

from collections import Counter
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

RELS = "_rels/.rels"
TYPES = "[Content_Types].xml"
R = "{http://schemas.openxmlformats.org/package/2006/relationships}"
C = "{http://schemas.openxmlformats.org/package/2006/content-types}"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
PREFIX = "application/vnd.openxmlformats-officedocument."
KINDS = {
    PREFIX + kind + ".main+xml": PREFIX + kind
    for kind in ("wordprocessingml.document", "spreadsheetml.sheet", "presentationml.presentation")
}


def package_kind(archive: ZipFile) -> str | None:
    names = Counter(archive.namelist())
    if names[RELS] != 1 or names[TYPES] != 1:
        return None
    rels = ET.fromstring(archive.read(RELS))
    if rels.tag != R + "Relationships":
        return None
    main = [
        entry for entry in rels.findall(R + "Relationship")
        if entry.get("Type") == OFFICE and entry.get("TargetMode", "Internal") == "Internal"
    ]
    if len(main) != 1:
        return None
    name = main[0].get("Target", "").removeprefix("/")
    if not name or name.endswith("/") or names[name] != 1:
        return None

    types = ET.fromstring(archive.read(TYPES))
    if types.tag != C + "Types":
        return None
    records = [
        entry for entry in types.findall(C + "Override")
        if entry.get("PartName") == "/" + name
    ]
    if len(records) != 1:
        return None
    return KINDS.get(records[0].get("ContentType", ""))


def detect(path: str, probe: str) -> str:
    if probe not in ("application/octet-stream", "application/zip"):
        return probe
    try:
        with ZipFile(path) as archive:
            return package_kind(archive) or probe
    except (OSError, BadZipFile, ET.ParseError, LookupError, ValueError):
        return probe
PY_KIND
cat > open_batch.py <<'PY_OPEN'
"""Preserve the order of a selection, including repeated files and app changes."""

import json
import sys
from itertools import groupby

from office_kind import detect


def choose(item, apps, defaults):
    probe = item["probe"]
    detected = detect(item["path"], probe)
    for kind in dict.fromkeys((detected, probe)):
        for layer in defaults:
            for app in layer.get(kind, []):
                if app in apps and kind in apps[app]["accepts"]:
                    return app
    return "ask.desktop"


def plan(request):
    apps = request["apps"]
    selected = (
        (choose(item, apps, request["defaults"]), item["path"]) for item in request["items"]
    )
    for app, run in groupby(selected, key=lambda row: row[0]):
        args = apps[app]["argv"]
        many = "%F" in args
        index = args.index("%F" if many else "%f")
        before, after = args[:index], args[index + 1:]
        paths = [path for _, path in run]
        if many:
            yield [*before, *paths, *after]
        else:
            for path in paths:
                yield [*before, path, *after]


if __name__ == "__main__":
    json.dump(list(plan(json.load(sys.stdin))), sys.stdout)
    print()
PY_OPEN
