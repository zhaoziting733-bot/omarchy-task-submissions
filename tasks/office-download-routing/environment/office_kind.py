"""Resolve generic download types before looking up a desktop association."""

from pathlib import Path
from zipfile import BadZipFile, ZipFile

OFFICE = "application/vnd.openxmlformats-officedocument."
FORMATS = (
    (".docx", "word/document.xml", OFFICE + "wordprocessingml.document"),
    (".xlsx", "xl/workbook.xml", OFFICE + "spreadsheetml.sheet"),
    (".pptx", "ppt/presentation.xml", OFFICE + "presentationml.presentation"),
)


def detect(path: str, probe: str) -> str:
    """Try the download name, then the usual layout of an Office archive."""
    if probe not in {"application/octet-stream", "application/zip"}:
        return probe

    suffix = Path(path).suffix.lower()
    for extension, _, mime in FORMATS:
        if extension == suffix:
            return mime

    if probe == "application/zip":
        try:
            with ZipFile(path) as archive:
                names = set(archive.namelist())
            for _, main_part, mime in FORMATS:
                if main_part in names:
                    return mime
        except (BadZipFile, OSError):
            pass
    return probe
