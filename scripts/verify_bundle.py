"""Verify immutable starter-kit files. Standard library only."""
from pathlib import Path
import hashlib
import sys

root = Path(__file__).resolve().parents[1]
manifest = root / 'MANIFEST.sha256'
if not manifest.is_file():
    sys.exit('Missing MANIFEST.sha256')
errors = []
count = 0
for line in manifest.read_text(encoding='utf-8').splitlines():
    digest, relative = line.split('  ', 1)
    path = root / relative
    if not path.is_file():
        errors.append(f'MISSING: {relative}')
    elif hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        errors.append(f'CHANGED: {relative}')
    count += 1
print(f'Checked {count} immutable source files; errors: {len(errors)}')
for error in errors:
    print(error)
sys.exit(1 if errors else 0)
