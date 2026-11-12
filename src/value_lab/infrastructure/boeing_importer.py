"""Импортёр отчётности Boeing 2005–2024 (XLS EDGAR Online + статический HTML) -> Observation / FilingCoverageRow."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import xlrd

from ..domain.observations import FilingCoverageRow, Observation
from ..domain.results import DomainError, Issue

MAPPING_VERSION = "boeing_10k_v1"
COMPANY_ID = "BA"
DEFAULT_RAW_ROOT = Path("data/raw/boeing/Отчеты Боинг Метт")
REPO_ROOT = Path(__file__).resolve().parents[3]

CORE_METRICS = (
    "revenue", "ebit", "interest_expense", "ebt", "income_tax", "net_income",
    "cash_and_equivalents", "short_term_investments", "current_assets", "ppe_net", "goodwill",
    "intangibles_net", "total_assets", "short_term_debt", "current_liabilities", "long_term_debt",
    "shareholders_equity", "total_equity", "depreciation_amortization", "cfo", "capex", "cfi", "cff",
)

_IS = "XLS:INCOME_STATEMENT"
_H_BS = "HTML:Consolidated Statements of Financial Position"
_H_CF = "HTML:Consolidated Statements of Cash Flows"


def source_map(y: int) -> tuple[str, str, str]:
    if y == 2005:
        return (_IS, "XLS:BALANCE_SHEET2", "XLS:CASH_FLOW2")
    if 2006 <= y <= 2009:
        return (_IS, "XLS:BALANCE_SHEET", "XLS:CASH_FLOW2")
    if y in (2010, 2011):
        return ("XLS:INCOME_STATEMENT2", "XLS:BALANCE_SHEET", "XLS:CASH_FLOW2")
    if y == 2012:
        return ("XLS:INCOME_STATEMENT2", "XLS:BALANCE_SHEET", "XLS:CASH_FLOW")
    if y == 2018:
        return (_IS, "XLS:BALANCE_SHEET", _H_CF)
    if 2013 <= y <= 2019:
        return (_IS, "XLS:BALANCE_SHEET", "XLS:CASH_FLOW")
    if 2020 <= y <= 2024:
        return (_IS, _H_BS, _H_CF)
    raise DomainError(f"Нет карты источников для {y}")


# (metric_id, [regex по нормализованной метке, по приоритету])
RULES: dict[str, list[tuple[str, list[str]]]] = {
    "IS": [
        ("revenue", [r"total revenues"]),
        ("cost_of_revenue", [r"total costs and expenses"]),
        ("gross_profit", [r"gross profit"]),
        ("sga", [r"general and administrative expense"]),
        ("rd", [r"research and development expense(, net.*)?"]),
        ("ebit", [r"(\(loss\)/earnings|earnings/\(loss\)|earnings|loss|\(loss\)/gain) from (continuing )?operations"]),
        ("interest_expense", [r"interest and debt expense"]),
        ("ebt", [r"(\(loss\)/earnings |earnings/\(loss\) |earnings |loss )before income taxes"]),
        ("income_tax", [r"income tax (expense|benefit/\(expense\)|\(expense\)/benefit|\(expense\)|benefit)"]),
        ("net_income", [r"net (\(loss\)/earnings|earnings/\(loss\)|earnings|loss)"]),
    ],
    "BS": [
        ("cash_and_equivalents", [r"cash and cash equivalents"]),
        ("short_term_investments", [r"short-term (and other )?investments"]),
        ("accounts_receivable", [r"accounts receivable, net"]),
        ("inventories", [r"inventories.*"]),
        ("current_assets", [r"total current assets"]),
        ("ppe_net", [r"property, plant and equipment, net"]),
        ("goodwill", [r"goodwill"]),
        ("intangibles_net", [r"(acquired intangible assets|other acquired intangibles), net"]),
        ("total_assets", [r"total assets"]),
        ("accounts_payable", [r"accounts payable.*"]),
        ("customer_advances", [r"advances and (billings in excess of related costs|progress billings)"]),
        ("short_term_debt", [r"short-term debt and current portion of long-term debt"]),
        ("current_liabilities", [r"total current liabilities"]),
        ("pension_liability", [r"accrued pension plan liability.*"]),
        ("retiree_health_care", [r"accrued retiree health care"]),
        ("long_term_debt", [r"long-term debt"]),
        ("total_liabilities", [r"total liabilities"]),
        ("shareholders_equity", [r"total shareholders' (equity|deficit)( \(deficit\))?", r"total shareholders' (equity|deficit)/(equity|deficit)"]),
        ("noncontrolling_interest", [r"noncontrolling interests?"]),
        ("total_equity", [r"total equity"]),
        ("total_liabilities_and_equity", [r"total liabilities and (shareholders' )?equity"]),
    ],
    "CF": [
        ("depreciation_amortization", [r"depreciation and amortization"]),
        ("cfo", [r"net cash [^,]*? operating activities(, total)?"]),
        ("capex", [r"property, plant and equipment,? additions", r"payments to acquire property, plant and equipment"]),
        ("cfi", [r"net cash [^,]*? investing activities(, total)?"]),
        ("cff", [r"net cash [^,]*? financing activities(, total)?"]),
        ("fx_on_cash", [r"effect of exchange rate changes on cash and cash equivalents"]),
        ("net_change_in_cash", [r"net .*(increase|decrease).* in cash.*"]),
        ("cash_beginning", [r"cash & cash equivalents, including restricted, at beginning of year",
                            r"cash and cash equivalents at beginning of year"]),
        ("cash_ending", [r"cash & cash equivalents, including restricted, at end of year",
                         r"cash and cash equivalents at end of year"]),
    ],
}
STOCK_METRICS = {"BS"}  # остатки -> as_of_date


def _norm(s: str) -> str:
    s = s.lower().replace("\xa0", " ")
    s = re.sub(r"[^a-z0-9 ,/()&$.%\-]", "'", s)
    s = re.sub(r"'+", "'", s)
    return " ".join(s.split())


@dataclass(slots=True)
class Row:
    index: int
    label: str          # исходная метка (склеенная для переносов)
    values: dict[int, tuple[float, int, str]]  # год -> (значение, col, исходная строка)
    has_label: bool = True


@dataclass(slots=True)
class Table:
    name: str
    rel_path: str
    sha: str
    scale: str
    rows: list[Row]
    years: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class BoeingDatasetBundle:
    observations: tuple[Observation, ...]
    coverage: tuple[FilingCoverageRow, ...]
    mapping_version: str


# ---------------------------------------------------------------- парсинг
def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _iso(text: str) -> str:
    # EDGAR exports use English month abbreviations regardless of the user's
    # LC_TIME. Do not use strptime('%b') or change the process-global locale.
    text = text.replace(".", "").strip()
    match = re.fullmatch(r"([A-Za-z]{3})\s+(\d{1,2}),\s*(\d{4})", text)
    months = {
        name: number for number, name in enumerate(
            ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"),
            start=1,
        )
    }
    if match is None or match.group(1).lower() not in months:
        raise DomainError(f"Неизвестный формат даты EDGAR: {text!r}; ожидается 'Dec 31, 2005'")
    month, day, year = match.groups()
    try:
        return date(int(year), months[month.lower()], int(day)).isoformat()
    except ValueError as exc:
        raise DomainError(f"Недопустимая календарная дата EDGAR: {text!r}") from exc


def read_meta(book: xlrd.Book) -> tuple[str, str]:
    s = book.sheet_by_index(0)
    pe = fd = None
    for r in range(min(s.nrows, 12)):
        for v in s.row_values(r):
            if isinstance(v, str):
                m = re.match(r"\s*Period End:\s*(.+)", v)
                if m:
                    pe = _iso(m.group(1))
                m = re.match(r"\s*Date Filed:\s*(.+)", v)
                if m:
                    fd = _iso(m.group(1))
    if not pe or not fd:
        raise DomainError("Не найдены Period End / Date Filed")
    return pe, fd


def _year_of(v: object) -> int | None:
    if isinstance(v, float) and v == int(v) and 1990 <= v <= 2100:
        return int(v)
    if isinstance(v, str):
        m = re.fullmatch(r"\s*((?:19|20)\d\d)\s*", v)
        if m:
            return int(m.group(1))
    return None


_CONT = re.compile(r"^(?:[a-z$\d])")


def parse_xls_sheet(book: xlrd.Book, sheet: str, rel_path: str, sha: str) -> Table:
    s = book.sheet_by_name(sheet)
    scale = None
    for r in range(min(s.nrows, 16)):
        for v in s.row_values(r):
            if isinstance(v, str) and re.search(r"in millions", v, re.I):
                scale = "million"
    if scale is None:
        raise DomainError(f"{sheet}: масштаб 'in millions' не найден в заголовке")
    hdr = None
    colyear: dict[int, int] = {}
    for r in range(8, min(s.nrows, 24)):
        cy = {c: _year_of(v) for c, v in enumerate(s.row_values(r)) if c > 0 and _year_of(v)}
        if len(cy) >= 1 and (len(cy) >= 2 or True):
            labels = [v for v in s.row_values(r) if isinstance(v, str) and v.strip()]
            if cy and all(isinstance(s.cell_value(r, c), float) or True for c in cy):
                hdr, colyear = r, cy
                break
    if hdr is None:
        raise DomainError(f"{sheet}: не найдена строка годов")
    first_year_col = min(colyear)
    rows: list[Row] = []
    prev_empty_label = ""
    for r in range(hdr + 1, s.nrows):
        vals = s.row_values(r)
        label = ""
        for c in range(first_year_col):
            if isinstance(vals[c], str) and vals[c].strip():
                label = vals[c].strip()
                break
        data: dict[int, tuple[float, int, str]] = {}
        for c, y in colyear.items():
            v = vals[c]
            if isinstance(v, float):
                data[y] = (v, c, repr(v))
        if label in ("-", "") and not data:
            prev_empty_label = ""
            continue
        if label == "-":
            label = ""
        if not data:
            # заголовок раздела либо начало переноса
            prev_empty_label = (prev_empty_label + " " + label).strip() if prev_empty_label and _CONT.match(label) else label
            rows.append(Row(r, label, {}, True))
            continue
        full = label
        if label and prev_empty_label and _CONT.match(label):
            full = prev_empty_label + " " + label
        prev_empty_label = ""
        rows.append(Row(r, full, data, bool(label)))
    return Table(sheet, rel_path, sha, scale, rows, tuple(sorted(set(colyear.values()))))


class _P(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self.stack: list[dict] = []
        self.cell: list[str] | None = None
        self.row: list[str] | None = None
        self.skip = 0

    def handle_starttag(self, t, a):
        a = dict(a)
        if t == "table":
            self.stack.append({"cls": a.get("class"), "rows": []})
        elif t == "tr" and self.stack:
            self.row = []
        elif t in ("td", "th") and self.row is not None:
            self.cell = []
        elif t in ("script", "style"):
            self.skip += 1

    def handle_endtag(self, t):
        if t in ("script", "style"):
            self.skip -= 1
        elif t in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(" ".join("".join(self.cell).replace("\xa0", " ").split()))
            self.cell = None
        elif t == "tr" and self.row is not None and self.stack:
            self.stack[-1]["rows"].append(self.row)
            self.row = None
        elif t == "table" and self.stack:
            tb = self.stack.pop()
            if tb["cls"] == "report":
                self.tables.append(tb["rows"])

    def handle_data(self, d):
        if self.cell is not None and not self.skip:
            self.cell.append(d)


def _decode(b: bytes) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp1252", errors="replace")


def _num(s: str) -> float | None:
    t = re.sub(r"\[\d+\]", "", s).replace("$", "").replace(",", "").strip()
    if not t:
        return None
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()").strip()
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


_DATE = re.compile(r"[A-Z][a-z]{2}\. \d{1,2}, ((?:19|20)\d\d)")


def parse_html_table(path: Path, title_prefix: str, rel_path: str, sha: str) -> Table:
    p = _P()
    p.feed(_decode(path.read_bytes()))
    want = title_prefix.lower()
    for rows in p.tables:
        if not rows or not rows[0]:
            continue
        title = rows[0][0]
        tl = title.lower()
        if not tl.startswith(want) or "parenthetical" in tl:
            continue
        if not re.search(r"\$ in millions", title, re.I):
            raise DomainError(f"{title}: масштаб не 'in Millions'")
        colyear = {i + 1: int(_DATE.search(c).group(1)) for i, c in enumerate(rows[0][1:]) if _DATE.search(c)}
        data_start = 1
        if not colyear and len(rows) > 1:
            colyear = {i + 1: int(_DATE.search(c).group(1)) for i, c in enumerate(rows[1]) if _DATE.search(c)}
            data_start = 2
        if not colyear:
            raise DomainError(f"{title}: не найдены даты столбцов")
        # столбцы данных могут быть разрежены (пустые служебные ячейки): сопоставляем по порядку
        years_in_order = [colyear[c] for c in sorted(colyear)]
        numcols = sorted({c for r in rows[data_start:] for c, cell in enumerate(r) if c > 0 and _num(cell) is not None})
        if len(numcols) == len(years_in_order) and sorted(colyear) != numcols:
            colyear = dict(zip(numcols, years_in_order))
        out: list[Row] = []
        for idx in range(data_start, len(rows)):
            r = rows[idx]
            label = r[0] if r else ""
            vals: dict[int, tuple[float, int, str]] = {}
            for c, y in colyear.items():
                if c < len(r):
                    v = _num(r[c])
                    if v is not None:
                        vals[y] = (v, c, r[c])
            out.append(Row(idx, label, vals, True))
            if "total liabilities and equity" in _norm(label) and "statements of financial position" in tl:
                break
        return Table(title, rel_path, sha, "million", out, tuple(sorted(set(colyear.values()))))
    raise DomainError(f"HTML-таблица '{title_prefix}' не найдена в {path.name}")


# ---------------------------------------------------------------- извлечение
def _find_rows(tbl: Table, patterns: list[str]) -> Row | None:
    for pat in patterns:
        rx = re.compile(pat + r"$")
        for row in tbl.rows:
            if row.values and rx.match(_norm(row.label)):
                return row
    return None


def _find_exact_label(tbl: Table, pat: str) -> list[Row]:
    rx = re.compile(pat)
    return [r for r in tbl.rows if r.values and rx.fullmatch(_norm(r.label))]


@dataclass(slots=True)
class _Ctx:
    report_year: int
    filing_date: str
    period_end: str
    kind: str
    tbl: Table
    out: list[Observation]


def _emit(ctx: _Ctx, metric: str, fy: int, value: float, row: Row, label: str, *, status="reported",
          transformation="identity", orig: str | None = None, col: int | None = None, flags=()) -> None:
    v, c, o = row.values.get(fy, (value, 0, ""))
    stock = ctx.kind == "BS"
    pe_year = f"{fy}-12-31"
    ctx.out.append(Observation(
        company_id=COMPANY_ID, metric_id=metric, fiscal_year=fy, value=value,
        period_start=None if stock else f"{fy}-01-01", period_end=pe_year,
        as_of_date=pe_year if stock else None,
        filing_date=ctx.filing_date, available_at=ctx.filing_date, report_year=ctx.report_year,
        vintage_id=f"BA-10K-{ctx.report_year}",
        restatement_status="initial" if fy == ctx.report_year else "comparative",
        statement_type=ctx.kind, source_relative_path=ctx.tbl.rel_path, source_sha256=ctx.tbl.sha,
        sheet_or_table=ctx.tbl.name, row_index=row.index, col_index=c if col is None else col,
        original_label=label, original_value=o if orig is None else orig,
        transformation=transformation, mapping_version=MAPPING_VERSION, status=status,
        quality_flags=tuple(flags),
    ))


def extract_form(ctx: _Ctx) -> None:
    tbl, kind = ctx.tbl, ctx.kind
    found: dict[str, Row] = {}
    for metric, pats in RULES[kind]:
        row = _find_rows(tbl, pats)
        if row is None:
            continue
        found[metric] = row
    if kind == "IS" and "gross_profit" not in found:
        for i, row in enumerate(tbl.rows):
            if row.values and _norm(row.label) == "total costs and expenses":
                for nxt in tbl.rows[i + 1:i + 2]:
                    if nxt.values and not nxt.has_label:
                        found["gross_profit"] = nxt
    if kind == "BS":
        unnamed = [r for r in tbl.rows if r.values and not r.has_label]
        if "total_assets" not in found and unnamed:
            found["total_assets"] = unnamed[0]
        if "total_liabilities_and_equity" not in found and len(unnamed) >= 2:
            found["total_liabilities_and_equity"] = unnamed[-1]
        # итог 'Total liabilities' не должен совпасть с 'Total liabilities and equity' (regex с $-якорем)
    transforms = {"capex": "reported_cash_outflow_negative"}
    for metric, row in found.items():
        for fy in row.values:
            _emit(ctx, metric, fy, row.values[fy][0], row, row.label, transformation=transforms.get(metric, "identity"))
    if kind == "BS":
        ta = found.get("total_assets")
        if "total_equity" not in found and "shareholders_equity" in found:
            row = found["shareholders_equity"]
            for fy, (v, _, _) in row.values.items():
                _emit(ctx, "total_equity", fy, v, row, row.label, status="derived",
                      transformation="equals_shareholders_equity_pre_2009")
        te = {fy: v for fy, (v, _, _) in (found.get("total_equity") or found.get("shareholders_equity")).values.items()} \
            if ("total_equity" in found or "shareholders_equity" in found) else {}
        if "total_liabilities" not in found and ta is not None:
            for fy, (v, _, _) in ta.values.items():
                if fy in te:
                    _emit(ctx, "total_liabilities", fy, v - te[fy], ta, "Total assets - Total equity", status="derived",
                          transformation="total_assets - total_equity", orig="")
    if kind == "CF":
        if "depreciation_amortization" not in found:
            dep = _find_rows(tbl, [r"depreciation"])
            amo = _find_rows(tbl, [r"amortization of (other )?acquired intangible( assets)?s?"])
            if dep is not None and amo is not None:
                for fy, (dv, _, _) in dep.values.items():
                    if fy in amo.values:
                        _emit(ctx, "depreciation_amortization", fy, dv + amo.values[fy][0], dep,
                              f"{dep.label} + {amo.label}", status="derived",
                              transformation="sum(Depreciation, Amortization of intangibles)", orig="")


def _get(tbl_obs: list[Observation], metric: str, fy: int) -> float | None:
    for o in tbl_obs:
        if o.metric_id == metric and o.fiscal_year == fy:
            return o.value
    return None


def _load_table(raw_root: Path, y: int, spec: str, book: xlrd.Book, xls_path: Path, rel_base: str) -> Table:
    typ, name = spec.split(":", 1)
    if typ == "XLS":
        return parse_xls_sheet(book, name, f"{rel_base}/{y}/{y}.xls", _sha256(xls_path))
    hp = raw_root / str(y) / f"{y}.html"
    return parse_html_table(hp, name, f"{rel_base}/{y}/{y}.html", _sha256(hp))


def _resolve_root(raw_root: Path) -> tuple[Path, str]:
    raw_root = Path(raw_root)
    if not raw_root.is_absolute() and not raw_root.exists() and (REPO_ROOT / raw_root).exists():
        raw_root = REPO_ROOT / raw_root
    try:
        rel = raw_root.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        rel = raw_root.as_posix()
    return raw_root, rel


def import_boeing_corpus(
    raw_root: Path = DEFAULT_RAW_ROOT,
    years: Sequence[int] = tuple(range(2005, 2025)),
) -> BoeingDatasetBundle:
    raw_root, rel_base = _resolve_root(raw_root)
    all_obs: list[Observation] = []
    coverage: list[FilingCoverageRow] = []
    for y in sorted(years):
        xls_path = raw_root / str(y) / f"{y}.xls"
        with open("/dev/null", "w", encoding="utf-8") as devnull:
            book = xlrd.open_workbook(str(xls_path), logfile=devnull)
        period_end, filing = read_meta(book)
        srcs = source_map(y)
        yr_obs: list[Observation] = []
        cov_years: list[tuple[int, ...]] = []
        for kind, spec in zip(("IS", "BS", "CF"), srcs):
            tbl = _load_table(raw_root, y, spec, book, xls_path, rel_base)
            before = len(yr_obs)
            extract_form(_Ctx(y, filing, period_end, kind, tbl, yr_obs))
            cov_years.append(tuple(sorted({o.fiscal_year for o in yr_obs[before:]})))
        all_obs.extend(yr_obs)
        cur = [o for o in yr_obs if o.fiscal_year == y]
        have = {o.metric_id for o in cur if o.value is not None}
        missing = tuple(m for m in CORE_METRICS if m not in have)
        issues: list[Issue] = []
        ta, tle = _get(cur, "total_assets", y), _get(cur, "total_liabilities_and_equity", y)
        bs_diff = None if ta is None or tle is None else round(ta - tle, 6)
        bs_ok = bs_diff is not None and abs(bs_diff) <= 1.0
        if not bs_ok:
            issues.append(Issue("balance_sheet_mismatch", f"total_assets - total_liabilities_and_equity = {bs_diff}"))
        parts = [_get(cur, m, y) for m in ("cfo", "cfi", "cff")]
        nc = _get(cur, "net_change_in_cash", y)
        fx = _get(cur, "fx_on_cash", y)
        if fx is None:
            fx = 0.0
            issues.append(Issue("fx_on_cash_absent", "строка эффекта валютных курсов пуста; в сверке принято 0"))
        cb_diff = None if nc is None or any(p is None for p in parts) else round(sum(parts) + fx - nc, 6)
        cb_ok = cb_diff is not None and abs(cb_diff) <= 2.0
        if not cb_ok:
            issues.append(Issue("cash_bridge_mismatch", f"(cfo+cfi+cff+fx) - net_change_in_cash = {cb_diff}"))
        coverage.append(FilingCoverageRow(
            report_year=y, filing_date=filing, period_end=period_end,
            is_source=srcs[0], bs_source=srcs[1], cf_source=srcs[2],
            years_covered_is=cov_years[0], years_covered_bs=cov_years[1], years_covered_cf=cov_years[2],
            balance_sheet_diff=bs_diff, balance_sheet_ok=bs_ok, cash_bridge_diff=cb_diff, cash_bridge_ok=cb_ok,
            missing_core_metrics=missing, issues=tuple(issues)))
    # restatement_status: сравнение с предыдущей поданной версией того же показателя
    last: dict[tuple[str, int], float | None] = {}
    final: list[Observation] = []
    for o in sorted(all_obs, key=lambda o: (o.report_year,)):
        key = (o.metric_id, o.fiscal_year)
        if o.fiscal_year < o.report_year and key in last and last[key] is not None and o.value is not None \
                and abs(last[key] - o.value) > 1e-9:
            o = replace(o, restatement_status="restated")
        last[key] = o.value
        final.append(o)
    return BoeingDatasetBundle(tuple(final), tuple(coverage), MAPPING_VERSION)
