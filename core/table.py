"""Read a spreadsheet as rows of {column: value}: .csv / .tsv / .txt with the csv module, .xlsx with
zipfile + XML (no Excel or extra library needed). The first row holds the column names."""
import csv
import os
import re
import zipfile
import xml.etree.ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def _col(ref):
    """'C7' -> 2 (zero-based column)."""
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _xlsx(path, sheet=""):
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
        book = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = {r.get("Id"): r.get("Target") for r in rels}
        sheets = [(s.get("name"), target[s.get(f"{{{NS['r']}}}id")]) for s in book.find("m:sheets", NS)]
        pick = next((t for n, t in sheets if n.lower() == sheet.lower()), None) if sheet else sheets[0][1]
        if pick is None:
            raise RuntimeError(f"No sheet called '{sheet}' (sheets: {', '.join(n for n, _ in sheets)})")
        pick = pick.lstrip("/")
        data = ET.fromstring(z.read(pick if pick.startswith("xl/") else "xl/" + pick))
    rows = []
    for r in data.iter(f"{{{NS['m']}}}row"):
        row = {}
        for c in r.findall("m:c", NS):
            t, v = c.get("t"), c.find("m:v", NS)
            if t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter(f"{{{NS['m']}}}t"))
            elif v is None:
                continue
            elif t == "s":
                val = shared[int(v.text)]
            elif t == "b":
                val = "TRUE" if v.text == "1" else "FALSE"
            else:
                val = v.text or ""
                try:   # 3.0 -> "3": numbers read as people typed them
                    f = float(val)
                    val = str(int(f)) if f.is_integer() else val
                except ValueError:
                    pass
            row[_col(c.get("r"))] = val
        if row:
            rows.append([row.get(i, "") for i in range(max(row) + 1)])
    return rows


def read_rows(path, sheet=""):
    """(column names, [ {column: value}, ... ]). Blank rows are skipped."""
    path = os.path.expandvars(str(path).strip().strip('"'))
    if not os.path.exists(path):
        raise RuntimeError(f"Spreadsheet not found: {path}")
    if path.lower().endswith((".xlsx", ".xlsm")):
        grid = _xlsx(path, sheet)
    else:
        with open(path, newline="", encoding="utf-8-sig") as f:
            head = f.readline()
            f.seek(0)
            sep = max(",;\t", key=head.count)   # the header line says which separator (Excel in some languages uses ;)
            grid = list(csv.reader(f, delimiter=sep))
    grid = [r for r in grid if any(str(c).strip() for c in r)]
    if not grid:
        return [], []
    head = [str(h).strip() or f"col{i + 1}" for i, h in enumerate(grid[0])]
    rows = [{h: (r[i] if i < len(r) else "") for i, h in enumerate(head)} for r in grid[1:]]
    return head, rows


def set_row(ctx, n, row):
    """Each column becomes a {variable} (spaces and symbols become _: "First name" -> {First_name}),
    plus {row} = 1, 2, 3..."""
    ctx.vars["row"] = n
    for k, v in row.items():
        ctx.vars[re.sub(r"\W+", "_", k).strip("_") or k] = v
