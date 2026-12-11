"""Office DLC: Excel through COM (comtypes, dynamic dispatch: no generated wrappers).

The workbook field: empty = the workbook in front in Excel; a name = an open workbook with that name;
a path = that file (opened if it isn't). Cells take A1 notation and {vars}.
"""
import os

from core import graph
from core.registry import ActionType

XL_UP = -4162


def _excel():
    import comtypes
    import comtypes.client as cc
    comtypes.CoInitialize()   # each macro runs on its own thread
    try:
        return cc.GetActiveObject("Excel.Application", dynamic=True)
    except OSError:
        xl = cc.CreateObject("Excel.Application", dynamic=True)
        xl.Visible = True
        return xl


def _book(step, ctx, open_it=True):
    xl, want = _excel(), ctx.expand(step.get("workbook", "")).strip().strip('"')
    if not want:
        if xl.Workbooks.Count == 0:
            raise RuntimeError("Excel has no workbook open: add an Open workbook step, or type the file in Workbook")
        return xl.ActiveWorkbook
    for i in range(1, xl.Workbooks.Count + 1):
        wb = xl.Workbooks(i)
        if want.lower() in (wb.Name.lower(), wb.FullName.lower()):
            return wb
    path = os.path.expandvars(want)
    if open_it and os.path.exists(path):
        return xl.Workbooks.Open(os.path.abspath(path))
    raise RuntimeError(f"No open workbook or file called '{want}'")


def _sheet(step, ctx):
    wb, name = _book(step, ctx), ctx.expand(step.get("sheet", "")).strip()
    return wb.Worksheets(name) if name else wb.ActiveSheet


def _clean(v):
    return int(v) if isinstance(v, float) and v.is_integer() else ("" if v is None else v)


def _var(step, default):
    return step.get("name", default).strip().strip("{}") or default


def run_open(step, ctx):
    _excel().Visible = True
    _book({**step, "workbook": step.get("path", "")}, ctx)


def run_read(step, ctx):
    ctx.vars[_var(step, "cell")] = _clean(_sheet(step, ctx).Range(ctx.expand(step.get("cell", "A1"))).Value2)


def run_write(step, ctx):
    v = step.get("value", "")
    v = v if isinstance(v, (int, float)) else ctx.expand(str(v))
    n = graph._num(v)
    _sheet(step, ctx).Range(ctx.expand(step.get("cell", "A1"))).Value2 = n if n is not None else v


def run_next_row(step, ctx):
    ws, col = _sheet(step, ctx), ctx.expand(step.get("column", "A")).strip() or "A"
    last = ws.Cells(ws.Rows.Count, ws.Range(f"{col}1").Column).End(XL_UP)
    ctx.vars[_var(step, "row")] = last.Row + (1 if last.Value2 not in (None, "") else 0)


def run_macro(step, ctx):
    _excel().Run(ctx.expand(step.get("macro", "")))


def run_save(step, ctx):
    wb = _book(step, ctx, open_it=False)
    as_ = ctx.expand(step.get("save_as", "")).strip()
    wb.SaveAs(os.path.abspath(os.path.expandvars(as_))) if as_ else wb.Save()


BOOK = {"key": "workbook", "label": "Workbook (empty = the one in front; or a name / file path)", "type": "text", "default": ""}
SHEET = {"key": "sheet", "label": "Sheet (empty = the active one)", "type": "text", "default": ""}


def register(registry):
    G = "Excel"
    registry.add(ActionType("x_open", "Open workbook", "table", G, run_open, [
        {"key": "path", "label": "File (.xlsx, .xlsm, .csv)", "type": "text", "default": r"%USERPROFILE%\Documents\Book1.xlsx"}], "{path}"))
    registry.add(ActionType("x_read", "Read cell", "table", G, run_read, [
        BOOK, SHEET, {"key": "cell", "label": "Cell ({vars} work, e.g. B{row})", "type": "text", "default": "A1"},
        {"key": "name", "label": "Save to variable", "type": "text", "default": "cell"}], "{cell} → {name}"))
    registry.add(ActionType("x_write", "Write cell", "table", G, run_write, [
        BOOK, SHEET, {"key": "cell", "label": "Cell ({vars} work, e.g. A{row})", "type": "text", "default": "A1"},
        {"key": "value", "label": "Value ({vars} work, or wire one in)", "type": "text", "default": "{answer}"}], "{cell} = {value}"))
    registry.add(ActionType("x_next_row", "Next empty row", "table", G, run_next_row, [
        BOOK, SHEET, {"key": "column", "label": "Column", "type": "text", "default": "A"},
        {"key": "name", "label": "Save row number to variable", "type": "text", "default": "row"}], "column {column} → {name}"))
    registry.add(ActionType("x_macro", "Run Excel macro", "play", G, run_macro, [
        {"key": "macro", "label": "Macro name (VBA, in an open workbook)", "type": "text", "default": "Module1.MyMacro"}], "{macro}"))
    registry.add(ActionType("x_save", "Save workbook", "save", G, run_save, [
        BOOK, {"key": "save_as", "label": "Save as (empty = save)", "type": "text", "default": ""}], "{workbook}"))
    graph.OUTPUTS["x_read"] = {"value": lambda s, c: c.vars.get(_var(s, "cell"))}
    graph.OUTPUTS["x_next_row"] = {"row": lambda s, c: c.vars.get(_var(s, "row"))}
