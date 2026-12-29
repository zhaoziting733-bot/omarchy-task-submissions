# A download opens in the wrong app

I selected the expense sheets and their receipts in the download bubble.
Omarchy handed the first sheet to the browser and the next one to Folio as
an archive. Choosing a spreadsheet app for *every* ZIP breaks my ordinary
downloads. Also, with several files selected, one app gets just the first
name and another jumps ahead of the receipts.

Fix `/app/office_kind.py` and `/app/open_batch.py`. Run `python /app/demo.py`
for an example. Only those two repair files travel to the verifier. This is
a small offline model of the handoff. Plan launches, never execute them.

## Interface

`python /app/open_batch.py` reads one JSON object from stdin. Return a JSON
array of command argument arrays on stdout, exit zero. Use Python 3.12's
standard library. Leave the supplied files and directories untouched.

- `items` is an ordered list of objects with `path` (existing absolute file
  name) and `probe` (the MIME type reported by the system). Repeats matter.
- `defaults` is a list of maps, most specific desktop first, user and
  distribution layers later. Each map associates a MIME type with an ordered
  list of desktop IDs. An empty list contributes no choices.
- `apps` maps installed desktop IDs to objects with `accepts` (list of MIME
  types) and `argv` (a list of literal strings with exactly one standalone
  file field, either `%f` or `%F`). The ID `ask.desktop` is always present.
  Use it as a last resort, regardless of its accepts list.

## Distinguish office packages from other downloads

Only inspect **application/zip** and **application/octet-stream**. Other
probe types are authoritative. The outer filename is never evidence.
These fixtures use this subset of the Office Open XML package format.

1. A candidate ZIP needs exactly one `_rels/.rels` and one
   `[Content_Types].xml` at its root. A broken archive or malformed manifest
   gives no evidence. Read the manifests directly in memory. Other members
   can be large and only their *names* are relevant.
2. In `_rels/.rels`, look at direct `Relationship` children of
   `Relationships` in the package relationships namespace below. Keep only
   those of the exact officeDocument Type with TargetMode missing or
   `Internal`. Require exactly one such relationship. Target names are
   simple slash-separated member paths with an optional single leading
   slash. Drop that slash for ZIP lookup. Match case exactly and require
   exactly one non-directory member of that name.
3. In `[Content_Types].xml`, use only direct `Override` children of `Types`
   in the content-types namespace. Require exactly one whose `PartName`
   equals a slash followed by the target member name. The selected
   `ContentType` must equal one of the entries below. Ignore unrelated
   overrides, extensions, default types, comments and foreign namespaces.
   Prefix spelling and element order do not matter.

| XML name | Value |
| --- | --- |
| Package relationships namespace | `http://schemas.openxmlformats.org/package/2006/relationships` |
| Content-types namespace | `http://schemas.openxmlformats.org/package/2006/content-types` |
| officeDocument Type | `http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument` |

Use `application/vnd.openxmlformats-officedocument.` as the prefix for
**both** columns.

| Main part ContentType suffix | Detected MIME suffix |
| --- | --- |
| `wordprocessingml.document.main+xml` | `wordprocessingml.document` |
| `spreadsheetml.sheet.main+xml` | `spreadsheetml.sheet` |
| `presentationml.presentation.main+xml` | `presentationml.presentation` |

## Route the selection

Try the detected office type across **all** defaults layers first. Then try
the original probe across all layers. For each type, use the first ID in
layer and list order that is installed and accepts that exact type. Use
`ask.desktop` if all choices fail.

Group only adjacent items with the same **chosen desktop ID**. With `%F`,
replace the field in place with every path in the group. With `%f`, emit one
command per item. Keep any other arguments verbatim, including text such as
`--title=100%F`. Preserve order, duplicate occurrences and each path as one
argument even when it contains spaces or punctuation. No items means `[]`.
