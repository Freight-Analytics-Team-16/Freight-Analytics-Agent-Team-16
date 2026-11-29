"""Task 42: read one sheet of an .xlsx workbook as the text its cells store, without converting numbers to floats.

openpyxl and pandas turn every number cell into a Python float. Amounts must be Decimals and IDs text (task 42), so
this reader takes each cell's stored value from the sheet XML as written (`<v>1234.5</v>` stays the string "1234.5")
and its type (number, shared or inline text, boolean, error, formula text). Only the standard library is used
(zipfile + xml.etree); the file is opened read-only and never modified.

  read_sheet(path) -> Sheet(name, rows, date_cells, epoch_1904)

`rows` is a list of rows; each row is a list of Cell (value text or None, type). `date_cells` holds the (row, column)
of number cells whose number format is a date or time format, so a date column can tell an Excel date from a plain
number. Formulas are read through their cached value, as Excel saved it.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "rel": "http://schemas.openxmlformats.org/package/2006/relationships"}
M = "{" + NS["m"] + "}"
# built-in number formats that are dates or times (ECMA-376 part 1, 18.8.30)
BUILTIN_DATE_FORMATS = set(range(14, 23)) | set(range(45, 48)) | {27, 30, 36, 50, 57}
MAX_UNCOMPRESSED = 400_000_000      # zip-bomb guard: refuse a workbook that expands beyond this


class NotAWorkbook(ValueError):
    """The file is not an .xlsx workbook (wrong type, damaged, password protected, or too large when expanded)."""


@dataclass
class Cell:
    value: str | None        # the stored text; None for an empty cell
    type: str                # 'n' number, 's' text, 'b' boolean, 'e' error, 'empty'


@dataclass
class Sheet:
    name: str
    rows: list[list[Cell]]
    date_cells: set[tuple[int, int]] = field(default_factory=set)    # (row index, column index), 0-based
    epoch_1904: bool = False
    sheet_names: list[str] = field(default_factory=list)


def sniff(data: bytes) -> str:
    """What the first bytes say the file is: 'zip' (an Office Open XML package, e.g. .xlsx), 'ole' (an Excel 97-2003
    .xls or a password-protected workbook), 'text' (CSV or another text file) or 'unknown'."""
    if data[:4] == b"PK\x03\x04":
        return "zip"
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "ole"
    head = data[:2048]
    try:
        head.decode("utf-8")
        return "text" if head and b"\x00" not in head else "unknown"
    except UnicodeDecodeError:
        return "unknown"


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _row_index(ref: str) -> int:
    return int(re.search(r"\d+", ref).group(0)) - 1


def _text(el) -> str:
    """All text of an element's <t> runs (rich text keeps only its characters)."""
    return "".join(t.text or "" for t in el.iter(M + "t"))


def _date_styles(z: zipfile.ZipFile) -> set[int]:
    """Indexes of cell styles (`s` attribute) whose number format is a date or time format."""
    try:
        root = ET.fromstring(z.read("xl/styles.xml"))
    except KeyError:
        return set()
    custom = {}
    nf = root.find("m:numFmts", NS)
    for f in (nf if nf is not None else []):
        code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", f.get("formatCode", ""))   # drop quoted text, colours, escapes
        custom[int(f.get("numFmtId"))] = bool(re.search(r"[dmyhs]", code, re.I))
    out = set()
    xfs = root.find("m:cellXfs", NS)
    for i, xf in enumerate(xfs if xfs is not None else []):
        fid = int(xf.get("numFmtId", "0"))
        if fid in BUILTIN_DATE_FORMATS or custom.get(fid):
            out.add(i)
    return out


def read_sheet(path: Path | str, sheet: str | int = 0) -> Sheet:
    """The cells of one sheet (`sheet`: its 0-based position or its name), as stored. Raises NotAWorkbook for anything
    that is not a readable .xlsx package."""
    path = Path(path)
    if not zipfile.is_zipfile(path):
        raise NotAWorkbook("not a zip package")
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        raise NotAWorkbook(f"damaged zip package ({e})") from e
    with z:
        if sum(i.file_size for i in z.infolist()) > MAX_UNCOMPRESSED:
            raise NotAWorkbook("the workbook expands to more than 400 MB")
        names = set(z.namelist())
        if "xl/workbook.xml" not in names:
            raise NotAWorkbook("the package has no workbook (xl/workbook.xml); it is not an .xlsx file")
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        pr = wb.find("m:workbookPr", NS)
        epoch_1904 = pr is not None and pr.get("date1904") in ("1", "true")
        sheets = [(s.get("name"), s.get("{" + NS["r"] + "}id")) for s in wb.find("m:sheets", NS)]
        if not sheets:
            raise NotAWorkbook("the workbook has no sheet")
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = {r.get("Id"): r.get("Target") for r in rels.findall("rel:Relationship", NS)}
        if isinstance(sheet, int):
            name, rid = sheets[sheet]
        else:
            name, rid = next(s for s in sheets if s[0] == sheet)
        t = target[rid].lstrip("/")
        sheet_path = t if t.startswith("xl/") else "xl/" + t
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
                shared.append(_text(si))
        date_styles = _date_styles(z)
        rows: dict[int, dict[int, Cell]] = {}
        date_cells: set[tuple[int, int]] = set()
        with z.open(sheet_path) as f:
            for _, el in ET.iterparse(f):
                if el.tag != M + "c":
                    continue
                ref = el.get("r")
                ri, ci = _row_index(ref), _col_index(ref)
                typ = el.get("t", "n")
                v = el.find("m:v", NS)
                if typ == "inlineStr":
                    is_ = el.find("m:is", NS)
                    cell = Cell(_text(is_) if is_ is not None else "", "s")
                elif v is None or v.text is None:
                    cell = Cell(None, "empty")
                elif typ == "s":
                    cell = Cell(shared[int(v.text)], "s")
                elif typ in ("str", "d"):        # formula text, ISO date text
                    cell = Cell(v.text, "s")
                elif typ == "b":
                    cell = Cell(v.text, "b")
                elif typ == "e":
                    cell = Cell(v.text, "e")
                else:
                    cell = Cell(v.text.strip(), "n")
                    if int(el.get("s", "0")) in date_styles:
                        date_cells.add((ri, ci))
                rows.setdefault(ri, {})[ci] = cell
                el.clear()
    width = max((max(r) + 1 for r in rows.values() if r), default=0)
    last = max(rows, default=-1)
    grid = [[rows.get(i, {}).get(j, Cell(None, "empty")) for j in range(width)] for i in range(last + 1)]
    return Sheet(name=name, rows=grid, date_cells=date_cells, epoch_1904=epoch_1904,
                 sheet_names=[s[0] for s in sheets])


def serial_to_datetime(text: str, epoch_1904: bool = False) -> datetime:
    """An Excel date serial (stored text, e.g. '44740.5729166667') as a datetime, rounded to the second, with Decimal
    arithmetic only. The 1900 system counts the non-existent 29 February 1900, so serials from 61 on are one day
    late; the usual base 1899-12-30 absorbs that for every date after February 1900."""
    d = Decimal(text)
    base = datetime(1904, 1, 1) if epoch_1904 else datetime(1899, 12, 30)
    seconds = (d * 86400).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN)
    return base + timedelta(seconds=int(seconds))


def number_text(text: str) -> str:
    """A number cell as the text a person sees for an ID: integral values without exponent or '.0'
    ('1.2345E+6' -> '1234500', '1234567.0' -> '1234567'); other values as stored."""
    d = Decimal(text)
    if d == d.to_integral_value():
        return str(d.quantize(Decimal("1")))
    return text
