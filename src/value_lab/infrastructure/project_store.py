"""Atomic JSON v1 project store (see docs/PROJECT_FORMAT.md). Stdlib only."""
from __future__ import annotations

import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping

__all__ = ["ProjectFormatError", "load_project", "save_project",
           "SUPPORTED_MAJOR", "REQUIRED_FIELDS"]

SUPPORTED_MAJOR = 1
REQUIRED_FIELDS: tuple[str, ...] = (
    "schema_version", "project_id", "name", "created_at", "updated_at",
    "synthetic", "company", "observations", "assumptions", "scenarios",
    "settings", "provenance", "analyst_comment",
)


class ProjectFormatError(ValueError):
    """Invalid or unsupported project file / payload."""


def _reject_constant(name: str) -> Any:
    raise ProjectFormatError(f"non-standard JSON constant not allowed: {name}")


def _check_finite(obj: Any, where: str = "$") -> None:
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ProjectFormatError(f"non-finite number at {where}")
    elif isinstance(obj, Mapping):
        for k, v in obj.items():
            if not isinstance(k, str):
                raise ProjectFormatError(f"non-string key at {where}")
            _check_finite(v, f"{where}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _check_finite(v, f"{where}[{i}]")


def _validate(payload: Any) -> None:
    if not isinstance(payload, Mapping):
        raise ProjectFormatError("project root must be a JSON object")
    missing = [f for f in REQUIRED_FIELDS if f not in payload]
    if missing:
        raise ProjectFormatError(f"missing required fields: {', '.join(missing)}")
    version = payload["schema_version"]
    if not isinstance(version, str):
        raise ProjectFormatError("schema_version must be a string")
    major_s, _, minor_s = version.partition(".")
    if not (major_s.isdigit() and minor_s.isdigit()):
        raise ProjectFormatError(f"malformed schema_version: {version!r}")
    if int(major_s) != SUPPORTED_MAJOR:
        raise ProjectFormatError(f"unsupported schema major version: {version!r}")


def load_project(path: Path) -> dict[str, Any]:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ProjectFormatError(f"file is not valid UTF-8: {exc}") from exc
    try:
        data = json.loads(text, parse_constant=_reject_constant)
    except json.JSONDecodeError as exc:
        raise ProjectFormatError(f"broken JSON: {exc}") from exc
    _validate(data)
    _check_finite(data)
    return data


def _serialize(payload: Mapping[str, Any]) -> bytes:
    _validate(payload)
    _check_finite(payload)
    try:
        text = json.dumps(payload, allow_nan=False, ensure_ascii=False,
                          indent=2, sort_keys=True)
    except (TypeError, ValueError) as exc:
        raise ProjectFormatError(f"payload is not serializable: {exc}") from exc
    return (text + "\n").encode("utf-8")


def save_project(path: Path, payload: Mapping[str, Any]) -> None:
    path = Path(path)
    data = _serialize(payload)  # validate fully before touching disk
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp",
                               dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise
    if hasattr(os, "O_DIRECTORY"):
        try:
            dfd = os.open(str(path.parent), os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except OSError:
            pass
