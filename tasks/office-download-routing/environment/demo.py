"""Reproduce the download-bubble handoff using temporary local files."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

SHEET = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DATA = "application/octet-stream"
ZIP = "application/zip"
PDF = "application/pdf"
HTML = "text/html"
APPS = {
    "browser.desktop": {"accepts": [DATA, HTML], "argv": ["browser", "%F"]},
    "folio.desktop": {"accepts": [ZIP], "argv": ["folio", "--open", "%F"]},
    "calc.desktop": {"accepts": [SHEET], "argv": ["calc", "%F", "--read-only"]},
    "reader.desktop": {"accepts": [PDF], "argv": ["reader", "%f"]},
    "ask.desktop": {"accepts": [], "argv": ["choose-app", "%f"]},
}
DEFAULTS = [
    {DATA: ["browser.desktop"], PDF: ["reader.desktop"], HTML: ["browser.desktop"]},
    {SHEET: ["calc.desktop"], ZIP: ["folio.desktop"]},
]


def workbook(path, part):
    with ZipFile(path, "w") as package:
        package.writestr(
            "_rels/.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            f'Target="{part}"/></Relationships>',
        )
        package.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            f'<Override PartName="/{part}" ContentType="{SHEET}.main+xml"/></Types>',
        )
        package.writestr(
            part,
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<sheets/></workbook>",
        )


def selection(folder):
    workbook(folder / "Meals (June)", "xl/workbook.xml")
    workbook(folder / "Travel.download", "report/expenses.xml")
    for name in ("Cafe #1.pdf", "Taxi #2.pdf"):
        (folder / name).write_bytes(b"%PDF-1.4\n%%EOF\n")
    (folder / "Itinerary.html").write_text("<p>Flight times</p>", encoding="utf-8")
    with ZipFile(folder / "Attachments.zip", "w") as archive:
        archive.writestr("tickets.txt", "Two off-peak returns")

    files = [
        ("Meals (June)", DATA),
        ("Travel.download", ZIP),
        ("Cafe #1.pdf", PDF),
        ("Taxi #2.pdf", PDF),
        ("Itinerary.html", HTML),
        ("Attachments.zip", ZIP),
    ]
    items = [{"path": str(folder / name), "probe": probe} for name, probe in files]
    return {"items": items, "apps": APPS, "defaults": DEFAULTS}


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        request = selection(Path(directory).resolve())
        result = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("open_batch.py"))],
            input=json.dumps(request),
            text=True,
            stdout=subprocess.PIPE,
            check=True,
        )
        print("Selected in order:")
        for item in request["items"]:
            print(" ", Path(item["path"]).name, item["probe"])
        print("Expected: Calc with both sheets, Reader twice, Browser, then Folio.")
        print("Planned arguments:")
        print(json.dumps(json.loads(result.stdout), indent=2))
