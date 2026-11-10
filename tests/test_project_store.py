import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from value_lab.infrastructure import project_store
from value_lab.infrastructure.project_store import (
    ProjectFormatError, load_project, save_project, REQUIRED_FIELDS)


def payload():
    return {
        "schema_version": "1.0", "project_id": "00000000-0000-0000-0000-000000000001",
        "name": "Проект «Тест» 日本 🚀", "created_at": "2026-01-01T00:00:00+03:00",
        "updated_at": "2026-01-02T00:00:00+03:00", "synthetic": True,
        "company": {"company_id": "x", "name": "Компания"},
        "observations": [{"a": [1, 2.5, None, {"b": "ü"}]}],
        "assumptions": [], "scenarios": [{"years": {"2027": {"k": -0.0}}}],
        "settings": {"display_currency": "USD", "display_scale": "million"},
        "provenance": {"mapping_version": None, "code_version": "0.1.0"},
        "analyst_comment": "строка\nс переносом",
        "future_field": {"nested": [True, False, "ключ"]},
    }


class ProjectStoreTests(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.dir = Path(self._d.name)
        self.path = self.dir / "sub" / "p.valuelab.json"

    def tearDown(self):
        self._d.cleanup()

    def write_raw(self, text):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding="utf-8")

    def test_roundtrip_unicode_nested_unknown_fields(self):
        p = payload()
        save_project(self.path, p)
        loaded = load_project(self.path)
        self.assertEqual(loaded, p)
        self.assertEqual(loaded["future_field"], p["future_field"])
        raw = self.path.read_bytes()
        self.assertTrue(raw.endswith(b"\n"))
        self.assertIn("日本".encode(), raw)  # ensure_ascii=False
        save_project(self.path, loaded)
        self.assertEqual(load_project(self.path), p)

    def test_missing_required_field(self):
        for f in REQUIRED_FIELDS:
            p = payload(); del p[f]
            with self.subTest(field=f):
                self.write_raw(json.dumps(p))
                with self.assertRaises(ProjectFormatError):
                    load_project(self.path)
                with self.assertRaises(ProjectFormatError):
                    save_project(self.dir / "o.json", p)

    def test_broken_json(self):
        self.write_raw('{"schema_version": "1.0",')
        with self.assertRaises(ProjectFormatError):
            load_project(self.path)

    def test_root_not_object(self):
        for text in ("[]", '"s"', "1", "null"):
            self.write_raw(text)
            with self.assertRaises(ProjectFormatError):
                load_project(self.path)

    def test_unsupported_major_version(self):
        for v in ("2.0", "0.9", "x", 1):
            p = payload(); p["schema_version"] = v
            self.write_raw(json.dumps(p))
            with self.assertRaises(ProjectFormatError):
                load_project(self.path)
        # save rejects too and does not overwrite
        good = payload(); save_project(self.path, good)
        before = self.path.read_bytes()
        bad = payload(); bad["schema_version"] = "2.0"
        with self.assertRaises(ProjectFormatError):
            save_project(self.path, bad)
        self.assertEqual(self.path.read_bytes(), before)

    def test_minor_version_accepted(self):
        p = payload(); p["schema_version"] = "1.7"
        save_project(self.path, p)
        self.assertEqual(load_project(self.path)["schema_version"], "1.7")

    def test_nan_infinity_rejected_on_load(self):
        base = json.dumps(payload())
        for c in ("NaN", "Infinity", "-Infinity"):
            self.write_raw(base[:-1] + f', "v": {c}}}')
            with self.subTest(c=c), self.assertRaises(ProjectFormatError):
                load_project(self.path)

    def test_nan_infinity_rejected_on_save(self):
        for v in (float("nan"), float("inf"), float("-inf")):
            p = payload(); p["observations"] = [{"x": [v]}]
            with self.subTest(v=v), self.assertRaises(ProjectFormatError):
                save_project(self.path, p)
            self.assertFalse(self.path.exists())

    def _assert_no_tmp(self):
        self.assertEqual([x.name for x in self.path.parent.iterdir()], [self.path.name])

    def test_serialization_error_keeps_old_file(self):
        save_project(self.path, payload())
        before = self.path.read_bytes()
        bad = payload(); bad["observations"] = [object()]
        with self.assertRaises(ProjectFormatError):
            save_project(self.path, bad)
        self.assertEqual(self.path.read_bytes(), before)
        self._assert_no_tmp()

    def test_write_failure_removes_tmp_and_keeps_old(self):
        save_project(self.path, payload())
        before = self.path.read_bytes()
        p = payload(); p["name"] = "new"
        with mock.patch.object(project_store.os, "replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                save_project(self.path, p)
        self.assertEqual(self.path.read_bytes(), before)
        self._assert_no_tmp()

    def test_deterministic_bytes(self):
        p = payload()
        save_project(self.path, p); a = self.path.read_bytes()
        save_project(self.path, copy.deepcopy(p)); b = self.path.read_bytes()
        reordered = dict(reversed(list(p.items())))
        save_project(self.path, reordered); c = self.path.read_bytes()
        self.assertEqual(a, b); self.assertEqual(a, c)

    def test_input_not_mutated(self):
        p = payload(); snap = copy.deepcopy(p)
        save_project(self.path, p)
        self.assertEqual(p, snap)


if __name__ == "__main__":
    unittest.main()
