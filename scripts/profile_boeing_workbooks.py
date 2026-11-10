"""VL-SA-001: structural profile of Boeing XLS workbooks.

Read-only. Does NOT extract financial data and does NOT pick a consolidated form.
Keyword "candidates" are hints for manual mapping only.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

SCHEMA_VERSION = "vl-sa-001/1"
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/boeing"
HEADER_ROWS = 8
MAX_HEADERS = 12
KEYWORDS = {
    "income": ["income", "operations", "earnings", "revenue"],
    "balance": ["balance", "financial position", "assets", "liabilities"],
    "cash": ["cash flow", "cash_flow", "cash flows"],
    "consolidated": ["consolidated"],
}


def find_workbook(year: int) -> Path | None:
    expected = RAW / "Отчеты Боинг Метт" / str(year) / f"{year}.xls"
    if expected.is_file():
        return expected
    hits = sorted(p for p in RAW.rglob("*.xls") if str(year) in p.as_posix())
    return hits[0] if hits else None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def profile_grid(name: str, rows: list[list[object]], header_rows: int = HEADER_ROWS) -> dict:
    """Pure function: profile a sheet given as list of row value lists."""
    nrows = len(rows)
    ncols = max((len(r) for r in rows), default=0)
    headers = []
    for r, row in enumerate(rows[:header_rows]):
        for c, v in enumerate(row):
            if isinstance(v, str) and v.strip() and not re.fullmatch(r"[\d\s.,()%$-]+", v.strip()):
                headers.append({"row": r, "col": c, "text": " ".join(v.split())[:160]})
    headers = headers[:MAX_HEADERS]
    hay = (name + " " + " ".join(h["text"] for h in headers)).lower()
    matched = {k: sorted({w for w in ws if w in hay}) for k, ws in KEYWORDS.items()}
    return {
        "name": name, "rows": nrows, "cols": ncols, "header_texts": headers,
        "candidate_keywords": {k: v for k, v in matched.items() if v},
    }


def duplicate_groups(names: list[str]) -> list[list[str]]:
    """Group sheet names that differ only by trailing digits/case/underscores."""
    groups = defaultdict(list)
    for n in names:
        groups[re.sub(r"[\d_\s]+$", "", n).lower()].append(n)
    return [v for v in groups.values() if len(v) > 1]


def profile_workbook(path: Path) -> dict:
    import xlrd
    log = io.StringIO()
    rec = {"file": path.relative_to(ROOT).as_posix(), "sha256": sha256(path)}
    book = xlrd.open_workbook(str(path), logfile=log, on_demand=True)
    try:
        sheets = []
        for i in range(book.nsheets):
            s = book.sheet_by_index(i)
            grid = [s.row_values(r) for r in range(min(s.nrows, HEADER_ROWS))]
            p = profile_grid(s.name, grid)
            p["rows"], p["cols"], p["index"] = s.nrows, s.ncols, i
            sheets.append(p)
            book.unload_sheet(i)
    finally:
        book.release_resources()
    rec["warnings"] = [l for l in log.getvalue().splitlines() if l.strip()]
    rec["sheet_count"] = len(sheets)
    rec["sheets"] = sheets
    rec["ambiguous_duplicate_names"] = duplicate_groups([s["name"] for s in sheets])
    rec["candidates"] = {k: [s["name"] for s in sheets if k in s["candidate_keywords"]] for k in KEYWORDS}
    return rec


def summary_md(data: dict) -> str:
    out = ["# VL-SA-001 Workbook profile", "",
           f"schema_version: `{data['schema_version']}`", "",
           "Кандидаты — только совпадения ключевых слов, НЕ утверждение о консолидированной форме. "
           "Сверка с PDF не выполнялась.", ""]
    for y, b in data["workbooks"].items():
        out += [f"## {y}", f"- file: `{b['file']}`", f"- sha256: `{b['sha256']}`",
                f"- sheets: {b['sheet_count']}; OLE/xlrd warnings: {len(b['warnings'])}"]
        for k, v in b["candidates"].items():
            out.append(f"- candidates[{k}]: {', '.join(v) or '—'}")
        out.append("- неоднозначные дубликаты названий листов:")
        out += [f"  - {', '.join(g)}" for g in b["ambiguous_duplicate_names"]] or ["  - нет"]
        out.append("")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="+", type=int, required=True)
    ap.add_argument("--output", required=True)
    a = ap.parse_args(argv)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    data = {"schema_version": SCHEMA_VERSION, "workbooks": {}, "missing": []}
    for y in a.years:
        p = find_workbook(y)
        if p is None:
            data["missing"].append(y)
            continue
        data["workbooks"][str(y)] = profile_workbook(p)
    (out / "workbook_profile.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "summary.md").write_text(summary_md(data) + "\n", encoding="utf-8")
    n = sum(b["sheet_count"] for b in data["workbooks"].values())
    print(f"books={len(data['workbooks'])} sheets={n} missing={data['missing']}")
    return 1 if data["missing"] else 0


if __name__ == "__main__":
    sys.exit(main())
