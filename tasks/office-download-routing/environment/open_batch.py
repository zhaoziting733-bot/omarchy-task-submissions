"""Print the proposed desktop launches for a selection of downloads."""

import json
import sys

from office_kind import detect


def choose_desktop(item, defaults, apps):
    probe = item["probe"]
    kind = detect(item["path"], probe)
    for layer in defaults:
        for mime in (kind, probe):
            for desktop in layer.get(mime, []):
                app = apps.get(desktop)
                if app and mime in app["accepts"]:
                    return desktop
    return "ask.desktop"


def expand(argv, paths):
    command = []
    for argument in argv:
        if argument == "%f":
            command.append(paths[0])
        elif argument == "%F":
            command.extend(paths)
        else:
            command.append(argument)
    return command


def plan(selection):
    apps = selection["apps"]
    # Collect each application's downloads to avoid launching it repeatedly.
    batches = {}
    for item in selection["items"]:
        desktop = choose_desktop(item, selection["defaults"], apps)
        batches.setdefault(desktop, []).append(item["path"])

    return [expand(apps[desktop]["argv"], paths) for desktop, paths in batches.items()]


if __name__ == "__main__":
    json.dump(plan(json.load(sys.stdin)), sys.stdout)
    sys.stdout.write("\n")
