"""Exercise real shell processes with a directory-sensitive Go stand-in."""

import os
from collections import Counter
import re
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

APP = Path("/app")
SHIM = r"""#!/bin/bash
set -eu
name=${PWD##*/}
printf '%s|%s\n' "$name" "$1" >>"$TRACE"
if [[ $MODE == link ]]; then
  for previous in "$BASE"/*; do
    live="$BIN/${previous##*/}"
    cmp -s "$previous" "$live" || echo 'early change' >>"$TRACE"
    if [[ ( -x $previous && ! -x $live ) || ( ! -x $previous && -x $live ) ]]; then
      echo 'early mode change' >>"$TRACE"
    fi
  done
  for published in "$BIN"/*-core; do
    [[ ! -f $published || -f $BASE/${published##*/} ]] || echo 'early addition' >>"$TRACE"
  done
fi
profile=$(cat .selected)
if [[ $profile == inactive ]]; then
  echo "mise ERROR inactive tool in $name" >&2
  exit 1
fi
if [[ $1 == version && $# == 1 ]]; then
  echo 'go version go1.27.5 linux/arm64'
  echo 'probe chatter' >&2
  exit 0
fi
if [[ $# != 5 || $1 != build || $2 != -trimpath || $3 != -o || $5 != . || ${CGO_ENABLED-} != 0 ]]; then
  echo 'wrong invocation' >>"$TRACE"
  exit 2
fi
case $profile in
  active) printf 'built %s' "$name" >"$4"; chmod +x "$4" ;;
  broken)
    printf 'fragment' >"$4"
    chmod +x "$4"
    echo "$name.go:4: missing return" >&2
    exit 1 ;;
  noexec) printf 'not executable' >"$4"; chmod -x "$4" ;;
  empty) exit 0 ;;
  *) exit 2 ;;
esac
"""


def put(path, content, executable=False):
    path.write_text(content)
    path.chmod(0o755 if executable else 0o644)


def tree(root):
    return {
        str(p.relative_to(root)): (p.read_text(), os.access(p, os.X_OK)) if p.is_file() else None
        for p in root.rglob("*")
    }


def trial(mode, same, modules, *, missing=False, caller="active"):
    # Each module supplies a tool profile, previous binary state and package state.
    with TemporaryDirectory(prefix="core run ") as scratch:
        d = Path(scratch)
        root, packages, tools = d / "my [dev]", d / "system bin", d / "shims"
        local, sources = root / "bin", root / "cmd"
        for p in [local, sources, packages, tools, d / "caller"]:
            p.mkdir(parents=True)
        put(d / "caller/.selected", caller)
        put(root / ".selected", caller)
        put(local / "other-core", "mine", True)
        put(local / ".notes", "preserve this")
        (sources / "not a module").mkdir()
        for name, (profile, old, package) in modules.items():
            folder = sources / name
            folder.mkdir()
            put(folder / "go.mod", f"module {name}\n")
            put(folder / ".selected", profile)
            for parent, state, text in [(local, old, "old"), (packages, package, "pkg")]:
                if state != "-":
                    put(parent / (name + "-core"), f"{text} {name}", state == "x")

        previous = tree(local)
        shutil.copytree(local, d / "before")
        trace = d / "trace"
        trace.touch()
        if not missing:
            put(tools / "go", SHIM, True)
        search = f"{tools}:/usr/bin:/bin"
        assert not missing or shutil.which("go", path=search) is None, "Fixture needs a Go-free image"

        def outside_bin():
            return {p: v for p, v in tree(d).items()
                    if p != "trace" and not p.startswith("my [dev]/bin/")}

        fixed_inputs = outside_bin()
        result = subprocess.run(
            ["/bin/bash", str(APP / "rebuild.sh"), mode, str(root), str(packages),
             "d7a", "d7a" if same else "1ef"],
            cwd=d / "caller", capture_output=True, text=True, timeout=3,
            env=dict(PATH=search, LC_ALL="C", HOME=str(d), TMPDIR=str(d),
                     BIN=str(local), TRACE=str(trace), BASE=str(d / "before"), MODE=mode),
        )
        log = result.stderr.splitlines()
        for noise in ("mise ERROR", "go version go", "probe chatter", "command not found"):
            assert noise not in result.stdout + result.stderr, (noise, result.stderr)
        assert fixed_inputs == outside_bin(), "Changed inputs or left temporary files"
        expected = previous.copy()
        calls, messages = [], []
        stopped = False
        for name, (profile, old, package) in sorted(modules.items()):
            core = f"{name}-core"
            if not missing:
                calls.append(f"{name}|version")
                if profile != "inactive":
                    calls.append(f"{name}|build")
                    if profile == "broken":
                        assert f"{name}.go:4: missing return" in log, "Lost compiler error"
                    if profile == "active":
                        expected[core] = (f"built {name}", True)
                        continue
            if mode == "update" and same and old == "x":
                messages.append(f"{core}: kept")
            elif package == "x":
                messages.append(f"{core}: packaged")
                expected.pop(core, None)
            elif mode == "update":
                messages.append(f"{core}: pending")
                expected.pop(core, None)
            else:
                messages.append(f"{core}: unavailable")
                expected = previous
                stopped = True
                break
        assert (result.returncode != 0) == stopped, (result.returncode, log)
        status = Counter(m for m in log if re.fullmatch(r".+-core: (kept|packaged|pending|unavailable)", m))
        required = messages[-1:] if stopped else messages
        assert Counter(required) <= status <= Counter(messages), (messages, log)
        actual = trace.read_text().splitlines()
        assert actual == calls, ("probe or build order, or early publish", actual, calls)
        assert tree(local) == expected, (tree(local), expected)


def run():
    cases = 0
    for mode in ("update", "link"):
        for same in (True, False):
            for caller in ("active", "inactive"):
                trial(mode, same, {
                    "alpha": ("inactive", "x", "x"),
                    "beta": ("active", "-", "x"),
                    "delta": ("broken", "x", "x"),
                    "render core": ("active", "x", "-"),
                }, caller=caller)
                cases += 1
            for profile in ("broken", "inactive", "empty", "noexec"):
                for old, package in [("x", "-"), ("file", "file"), ("-", "x")]:
                    trial(mode, same, {
                        "audio": ("active", "x", "-"),
                        "display": ("inactive", "x", "x"),
                        "input": ("active", "-", "-"),
                        "theme": (profile, old, package),
                        "video": ("active", "x", "x"),
                    })
                    cases += 1
            trial(mode, same, {})
            trial(mode, same, {"one": ("active", "x", "x"), "two": ("active", "-", "-")}, missing=True)
            trial(mode, same, {"one": ("active", "x", "x")}, missing=True)
            trial(mode, same, {"audio": ("active", "-", "-"), "status": ("active", "x", "x")},
                  caller="inactive")
            trial(mode, same, {"editor": ("broken", "x", "-"), "panel": ("active", "-", "-")})
            cases += 5
    print(f"{cases} rebuild scenarios passed")


if __name__ == "__main__":
    run()
