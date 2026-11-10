"""Inventory XLS structure; does not normalize financial facts. Requires xlrd."""
from pathlib import Path
import io
import json
import sys
import xlrd

root = Path(__file__).resolve().parents[1]
records = []
for path in sorted((root / 'data/raw/boeing').rglob('*.xls')):
    record = {'file': path.relative_to(root).as_posix()}
    messages = io.StringIO()
    try:
        book = xlrd.open_workbook(path, logfile=messages)
        record['sheets'] = [{'name': s.name, 'rows': s.nrows, 'cols': s.ncols}
                            for s in book.sheets()]
        record['warnings'] = messages.getvalue().splitlines()
        book.release_resources()
    except Exception as exc:
        record['error'] = str(exc)
    records.append(record)
output = root / 'docs/workbook_inventory.json'
output.write_text(json.dumps(records, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
failures = sum('error' in r for r in records)
print(f'Books: {len(records)}; failed: {failures}; with warnings: {sum(bool(r.get("warnings")) for r in records)}')
print(output)
sys.exit(1 if failures or not records else 0)
