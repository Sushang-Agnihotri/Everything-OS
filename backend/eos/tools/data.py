"""Spreadsheet work. Source files are never modified; results are new files."""
import csv
import json
import re
from pathlib import Path

from .. import core
from . import P, tool
from .documents import read_csv_rows


def read_table(path, sheet=""):
    p = core.safe_path(path, True)
    if p.suffix.lower() in (".csv", ".tsv"):
        rows = read_csv_rows(p)
        if p.suffix.lower() == ".tsv":
            rows = [r[0].split("\t") for r in rows if r]
    elif p.suffix.lower() == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        ws = wb[sheet] if sheet else wb.worksheets[0]
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
    else:
        raise ValueError("Use a .xlsx, .csv or .tsv file")
    rows = [r for r in rows if any(v not in (None, "") for v in r)]
    if not rows:
        return [], []
    head = [str(h).strip() if h not in (None, "") else f"column_{i + 1}" for i, h in enumerate(rows[0])]
    return head, [{h: (r[i] if i < len(r) else None) for i, h in enumerate(head)} for r in rows[1:]]


def _cell(v):
    if isinstance(v, (dict, list)):
        v = json.dumps(v, ensure_ascii=False)
    # stop spreadsheet formula injection from scraped or imported text
    if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) and not re.fullmatch(r"[+-]?[\d\s.,()-]+", v):
        return "'" + v
    return v


def write_table(rows, name, head=None) -> str:
    head = head or list(dict.fromkeys(k for r in rows for k in r))
    name = Path(name).name or "data.xlsx"
    if not name.lower().endswith((".xlsx", ".csv")):
        name += ".xlsx"
    out = core.unique(core.OUTPUTS / name)
    core.OUTPUTS.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() == ".csv":
        with out.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow([_cell(h) for h in head])
            w.writerows([[_cell(r.get(h)) for h in head] for r in rows])
    else:
        import openpyxl
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append([_cell(h) for h in head])
        for r in rows:
            ws.append([_cell(r.get(h)) for h in head])
        for i, h in enumerate(head, 1):
            c = ws.cell(1, i)
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
            width = max([len(str(h))] + [len(str(r.get(h) or "")) for r in rows[:200]])
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 60)
        ws.freeze_panes = "A2"
        if head:
            ws.auto_filter.ref = ws.dimensions
        wb.save(out)
    return str(out)


def _need(head, *cols):
    for c in cols:
        if c not in head:
            raise ValueError(f"Column '{c}' not found. Columns: {', '.join(head)}")


@tool("data.preview", "Preview a spreadsheet", "Columns, row count, blanks and sample rows.", "read",
      (P("file", "path", required=True), P("sheet", default="")))
def preview(file, sheet):
    head, rows = read_table(file, sheet)
    return {"columns": head, "row_count": len(rows), "rows": rows[:50],
            "blanks": {h: sum(1 for r in rows if r[h] in (None, "")) for h in head}}


@tool("data.clean", "Clean and de-duplicate", "Trim spaces, drop duplicate rows and rows missing required columns.", "write",
      (P("file", "path", required=True), P("unique_by", "list", "Duplicate key columns (blank = whole row)", default=[]),
       P("required_columns", "list", default=[]), P("output", default="cleaned.xlsx")))
def clean(file, unique_by, required_columns, output):
    head, rows = read_table(file)
    _need(head, *unique_by, *required_columns)
    seen, keep, dupes, invalid = set(), [], 0, 0
    for r in rows:
        r = {h: (" ".join(v.split()) if isinstance(v, str) else v) for h, v in r.items()}
        if any(r[c] in (None, "") for c in required_columns):
            invalid += 1
            continue
        key = tuple(re.sub(r"\W+", "", str(r[c] or "").lower()) for c in (unique_by or head))
        if any(key) and key in seen:
            dupes += 1
            continue
        seen.add(key)
        keep.append(r)
    return {"file": write_table(keep, output, head), "kept": len(keep), "duplicates_removed": dupes,
            "invalid_removed": invalid}


def _num(v):
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return None


@tool("data.summarize", "Summarise by column (pivot + chart)", "Group rows and count/sum/average, with an Excel bar chart.",
      "write", (P("file", "path", required=True), P("group_by", required=True), P("value", default=""),
                P("operation", default="count", options=["count", "sum", "average"]), P("output", default="summary.xlsx")))
def summarize(file, group_by, value, operation, output):
    head, rows = read_table(file)
    _need(head, group_by, *([value] if value else []))
    if operation != "count" and not value:
        raise ValueError("Choose a value column for sum/average")
    groups = {}
    for r in rows:
        groups.setdefault(str(r[group_by] or "(blank)").strip(), []).append(_num(r[value]) if value else 1)
    label = "count" if operation == "count" else f"{operation} of {value}"
    result = []
    for k, vals in groups.items():
        nums = [v for v in vals if v is not None]
        n = len(vals) if operation == "count" else sum(nums) / (len(nums) or 1) if operation == "average" else sum(nums)
        result.append({group_by: k, label: round(n, 2)})
    result.sort(key=lambda r: -r[label])
    out = write_table(result, output, [group_by, label])
    if out.endswith(".xlsx") and result:
        import openpyxl
        from openpyxl.chart import BarChart, Reference
        wb = openpyxl.load_workbook(out)
        ws = wb.active
        chart = BarChart()
        chart.title = f"{label} by {group_by}"
        last = min(len(result), 25) + 1
        chart.add_data(Reference(ws, min_col=2, min_row=1, max_row=last), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=last))
        chart.width, chart.legend = 24, None
        ws.add_chart(chart, "D2")
        wb.save(out)
    return {"file": out, "rows": result}


@tool("data.merge", "Merge spreadsheets", "Stack rows from several files; columns are matched by name.", "write",
      (P("files", "list", "Files (one per line)", required=True), P("output", default="merged.xlsx")))
def merge(files, output):
    head, rows = [], []
    for f in files:
        h, r = read_table(f)
        head += [c for c in h if c not in head]
        rows += r
    return {"file": write_table(rows, output, head), "row_count": len(rows)}


@tool("data.extract", "Extract columns", "Copy selected columns into a new file.", "write",
      (P("file", "path", required=True), P("columns", "list", "Columns (one per line)", required=True),
       P("output", default="columns.xlsx")))
def extract(file, columns, output):
    head, rows = read_table(file)
    _need(head, *columns)
    return {"file": write_table(rows, output, columns), "row_count": len(rows)}


@tool("data.export", "Save rows to Excel/CSV", "Write a list of records (JSON) to a spreadsheet.", "write",
      (P("rows", "text", "Rows (JSON array)", required=True), P("output", default="export.xlsx")))
def export(rows, output):
    data = json.loads(rows)
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), [data])
    data = [r if isinstance(r, dict) else {"value": r} for r in data]
    if not data:
        raise ValueError("There are no rows to save")
    return {"file": write_table(data, output), "row_count": len(data)}
