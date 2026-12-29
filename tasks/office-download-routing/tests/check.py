"""Black-box checks for office discovery and ordered desktop argument lists."""

import hashlib
import itertools
import json
import os
import random
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

APP = Path("/app")
ZIP = "application/zip"
BIN = "application/octet-stream"
PDF = "application/pdf"
ASK = "ask.desktop"
REL = "_rels/.rels"
CT = "[Content_Types].xml"
RNS = "http://schemas.openxmlformats.org/package/2006/relationships"
CNS = "http://schemas.openxmlformats.org/package/2006/content-types"
OFFICE = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
)
PREFIX = "application/vnd.openxmlformats-officedocument."
DOC = PREFIX + "wordprocessingml.document"
XLS = PREFIX + "spreadsheetml.sheet"
PPT = PREFIX + "presentationml.presentation"
PART = "xl/workbook.xml"
MAIN = {
    DOC: '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>',
    XLS: '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheets/></workbook>',
    PPT: '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>',
}


def rel(target, mode="", kind=OFFICE, tag="Relationship", rid="r1"):
    attr = f' TargetMode="{mode}"' if mode else ""
    return f'<{tag} Type="{kind}" Id="{rid}" Target="{target}"{attr}/>'


def override(part, kind=XLS, tag="Override"):
    return f'<{tag} ContentType="{kind}.main+xml" PartName="{part}"/>'


def xml(root, ns, contents):
    return (
        f'<?xml version="1.0" encoding="UTF-8"?><{root} xmlns="{ns}" '
        f'xmlns:ext="urn:other" xmlns:p="{ns}">{contents}</{root}>'
    )


def manifests(target=PART, kind=XLS):
    return [
        (REL, xml("Relationships", RNS, rel(target))),
        (CT, xml("Types", CNS, override("/" + target, kind))),
        (target, MAIN[kind]),
    ]


def package(path, members):
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", message="Duplicate name:", category=UserWarning
        )
        with ZipFile(path, "x", compression=ZIP_DEFLATED) as z:
            for name, data in members:
                z.writestr(name, data)
    return str(path)


def snapshot(root):
    # Ignore access times. Detect extraction debris, rewrites and renames.
    result = {}
    for p in [root, *root.rglob("*")]:
        info = p.lstat()
        if p.is_symlink():
            data = os.readlink(p)
        elif p.is_file():
            data = hashlib.sha256(p.read_bytes()).digest()
        else:
            data = None
        result[p.relative_to(root)] = (
            info.st_mode,
            info.st_ino,
            info.st_mtime_ns,
            data,
        )
    return result


def run(root, case, rows, defaults, apps):
    # The oracle receives explicit expected desktop IDs. It never parses ZIP/XML.
    items = [{"path": path, "probe": probe} for path, probe, _ in rows]
    payload = {"items": items, "defaults": defaults, "apps": apps}
    expected = []
    for desktop, group in itertools.groupby(rows, key=lambda x: x[2]):
        args = apps[desktop]["argv"]
        paths = [row[0] for row in group]
        field = "%F" if "%F" in args else "%f"
        i = args.index(field)
        for batch in [paths] if field == "%F" else [[p] for p in paths]:
            expected.append(args[:i] + batch + args[i + 1 :])
    before = snapshot(root), snapshot(APP)
    proc = subprocess.run(
        [sys.executable, str(APP / "open_batch.py")],
        input=json.dumps(payload),
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
        cwd=root,
        timeout=4,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    if before != (snapshot(root), snapshot(APP)):
        raise AssertionError(f"{case}: files or directories changed")
    if proc.returncode:
        raise AssertionError(f"{case}: exit {proc.returncode}: {proc.stderr[-300:]}")
    try:
        actual = json.loads(proc.stdout)
    except ValueError as exc:
        raise AssertionError(f"{case}: stdout must be one JSON value") from exc
    if not isinstance(actual, list):
        raise TypeError(f"{case}: expected a JSON array")
    for n, (got, want) in enumerate(itertools.zip_longest(actual, expected)):
        if got != want:
            raise AssertionError(
                f"{case} command {n}: expected {str(want)[:280]}, got {str(got)[:280]}"
            )
    if len(actual) != len(expected):
        raise AssertionError(f"{case}: wrong number of commands")


def no_evidence(root):
    """Each variant lacks at least one required package fact."""
    r, c, part = manifests()
    yield package(root / "plain.docx", [("memo.txt", "notes"), part])
    broken = root / "incomplete.pptx"
    broken.write_bytes(b"PK\x03\x04incomplete")
    yield str(broken)
    wrong_root = xml("Else", RNS, rel(PART))
    wrong_types = xml("Else", CNS, override("/" + PART))
    variants = [
        [c, part],
        [r, part],
        [r, c],
        [r, c, ("xl/Workbook.xml", MAIN[XLS])],
        [r, c, (PART + "/", "")],
        [
            (REL, xml("Relationships", RNS, rel(PART + "/"))),
            (CT, xml("Types", CNS, override("/" + PART + "/"))),
            (PART + "/", ""),
        ],
        [r, c, part, part],
        [r, r, c, part],
        [r, c, c, part],
        [("dir/" + REL, r[1]), c, part],
        [r, ("dir/" + CT, c[1]), part],
        [(REL, r[1][:-2]), c, part],
        [r, (CT, c[1][:-1]), part],
        [(REL, wrong_root), c, part],
        [r, (CT, wrong_types), part],
        [(REL, xml("ext:Relationships", RNS, rel(PART))), c, part],
        [r, (CT, xml("ext:Types", CNS, override("/" + PART))), part],
    ]
    for body in [
        rel(PART, "External"),
        rel(PART, kind=OFFICE + "Other"),
        rel(PART, tag="ext:Relationship"),
        "<box>" + rel(PART) + "</box>",
        rel(PART) + rel("missing.xml", "Internal", rid="r2"),
        rel(PART) + rel(PART, rid="r2"),
        "<!--" + rel(PART) + "-->",
    ]:
        variants.append([(REL, xml("Relationships", RNS, body)), c, part])
    selected = override("/" + PART)
    for body in [
        override(PART),
        override("/xl/Workbook.xml"),
        override("/other.xml"),
        selected + selected,
        selected + override("/" + PART, DOC),
        override("/" + PART, tag="ext:Override"),
        "<box>" + selected + "</box>",
        selected.replace(".main+xml", ".main+xml.other"),
        f'<Default Extension="xml" ContentType="{XLS}.main+xml"/>',
        "<!--" + selected + "-->",
    ]:
        variants.append([r, (CT, xml("Types", CNS, body)), part])
    for i, members in enumerate(variants):
        yield package(root / f"receipt {i}.xlsx", members)


def main(root):
    rng = random.Random(728143)
    desk = {
        m: f"opener-{rng.getrandbits(40):x}.desktop"
        for m in (DOC, XLS, PPT, ZIP, BIN, PDF)
    }

    def app(types, *args):
        return {"accepts": list(types), "argv": list(args)}

    apps = {
        ASK: app([], "chooser", "%F", "--last"),
        desk[DOC]: app([DOC], "write", "--single", "%f", "literal%f"),
        desk[XLS]: app([XLS], "suite", "--title=100%F", "%F", "--end"),
        desk[PPT]: app([PPT], "suite", "--title=100%F", "%F", "--end"),
        desk[ZIP]: app([ZIP], "folio", "%F"),
        desk[BIN]: app([BIN], "binary", "%f"),
        desk[PDF]: app([PDF], "pdf", "%F", "two words"),
        "other.desktop": app([XLS, DOC, PPT, BIN, ZIP], "shared", "%F", "--new-window"),
    }
    defaults = [
        {ZIP: [desk[ZIP]], BIN: [desk[BIN]], XLS: [], PDF: [desk[PDF]]},
        {
            m: ["gone.desktop", desk[ZIP], desk[m], "other.desktop"]
            for m in (DOC, XLS, PPT)
        },
        {m: ["other.desktop"] for m in (DOC, XLS, PPT)},
    ]
    run(root, "empty", [], defaults, apps)
    samples = []
    for i in range(18):
        kind = (XLS, PPT, DOC)[i % 3]
        probe = (ZIP, BIN)[i % 2]
        target = f"custom-{rng.getrandbits(40):x}/Sub/part.xml"
        rels = [
            rel("other.xml", "External", rid="r2"),
            rel("else.xml", kind="urn:other", rid="r3"),
            rel("wrong.xml", tag="ext:Relationship", rid="r4"),
            rel(
                ("/" if i % 2 else "") + target,
                "Internal" if i % 4 < 2 else "",
                tag=("p:" if i % 3 else "") + "Relationship",
            ),
        ]
        types = [
            override("/" + target, DOC, "ext:Override"),
            override("/other.xml", PPT),
            override("/" + target, kind, "p:Override" if i % 2 else "Override"),
        ]
        rng.shuffle(rels)
        rng.shuffle(types)
        members = [
            (REL, xml("p:Relationships", RNS, "".join(rels))),
            (CT, xml("p:Types", CNS, "".join(types))),
            ("other.xml", MAIN[PPT]),
            (target, MAIN[kind]),
        ]
        rng.shuffle(members)
        path = package(root / f"会議 %f [v{i}] 'copy' %F.zip", members)
        samples.append((path, probe, desk[kind]))
    sheet = package(root / "report.pptx", manifests())
    x = (sheet, ZIP, desk[XLS])
    # These manifests have no default namespace. Unqualified siblings are decoys.
    prefixed = [
        (
            REL,
            f'<z:Relationships xmlns:z="{RNS}">'
            + rel("ignored.xml")
            + rel("word/document.xml", "Internal", tag="z:Relationship", rid="r2")
            + "</z:Relationships>",
        ),
        (
            CT,
            f'<k:Types xmlns:k="{CNS}">'
            + override("/word/document.xml", PPT)
            + override("/word/document.xml", DOC, "k:Override")
            + "</k:Types>",
        ),
        ("word/document.xml", MAIN[DOC]),
        ("word/media/photo.bin", rng.randbytes(262144)),
    ]
    samples.append((package(root / "export 2026", prefixed), BIN, desk[DOC]))
    run(root, "office detection", [x, *samples], defaults, apps)
    invalid = [
        (p, ZIP if i % 2 else BIN, desk[ZIP if i % 2 else BIN])
        for i, p in enumerate(no_evidence(root))
    ]
    run(root, "preserve ordinary files", invalid, defaults, apps)
    doc, slides = samples[2], samples[1]
    authoritative = [
        (sheet, PDF, desk[PDF]),
        (sheet, DOC, desk[DOC]),
        (sheet, "text/plain", ASK),
        (sheet, "image/png", ASK),
        (sheet, "application/x-zip-compressed", ASK),
    ]
    run(
        root,
        "adjacency and identity",
        [x, x, samples[3], slides, x, doc, doc, *authoritative, x],
        defaults,
        apps,
    )
    run(
        root,
        "fallback",
        [(sheet, ZIP, desk[ZIP]), (sheet, BIN, ASK)],
        [{XLS: [desk[ZIP]], ZIP: [desk[ZIP]], BIN: [desk[XLS]]}],
        apps,
    )
    run(root, "no layers", [(sheet, ZIP, ASK), (doc[0], BIN, ASK)], [], apps)
    # An archive handler wins at the desktop layer only if the search
    # for a document handler fails across every layer.
    deep = [
        {ZIP: [desk[ZIP]], BIN: [], XLS: ["gone.desktop"]},
        {XLS: [desk[ZIP]], PPT: [desk[DOC]], BIN: [desk[XLS]]},
        {XLS: [desk[XLS]], BIN: ["gone.desktop", desk[BIN]]},
    ]
    run(
        root,
        "distribution layer and original type fallback",
        [(sheet, ZIP, desk[XLS]), (slides[0], BIN, desk[BIN])],
        deep,
        apps,
    )
    shared = [
        {XLS: ["other.desktop"], ZIP: ["other.desktop"], DOC: ["other.desktop"]},
        {XLS: [desk[XLS]], DOC: [desk[DOC]]},
    ]
    run(
        root,
        "mixed probes same desktop",
        [
            (sheet, BIN, "other.desktop"),
            (invalid[1][0], ZIP, "other.desktop"),
            (doc[0], BIN, "other.desktop"),
        ],
        shared,
        apps,
    )
    # The same name and the same ZIP inventory can yield different answers.
    # Change only the root target. Both overrides are compatible with their
    # respective parts, but an unrelated part cannot establish an association.
    twins = []
    parts = ["word/document.xml", "xl/workbook.xml", "aux/data.xml"]
    for target, expected in zip(parts, (desk[DOC], desk[XLS], desk[ZIP]), strict=True):
        folder = root / f"{rng.getrandbits(40):x}"
        folder.mkdir()
        name = folder / "Q4.docx"
        members = [
            (REL, xml("Relationships", RNS, rel(target))),
            (
                CT,
                xml(
                    "Types",
                    CNS,
                    override("/" + parts[0], DOC) + override("/" + parts[1], XLS),
                ),
            ),
            (parts[0], MAIN[DOC]),
            (parts[1], MAIN[XLS]),
            (parts[2], "<meta/>"),
        ]
        twins.append((package(name, members), ZIP, expected))
    run(root, "identical inventory", [*twins, *reversed(twins)], defaults, apps)
    pool = [*samples, *authoritative, *invalid]
    run(root, "mixed selection", rng.choices(pool, k=90), defaults, apps)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="office routing ") as tmp:
        main(Path(tmp).resolve())
    print("All office routing checks passed")
