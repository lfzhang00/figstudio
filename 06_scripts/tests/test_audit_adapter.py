"""Regression coverage for Cairo extraction and real PDF collision failures."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("collision_adapter", ROOT / "06_scripts/python/audit_adapter.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class CollisionAdapterTests(unittest.TestCase):
    def make_pdf(self, folder, kind):
        path = Path(folder) / (kind + ".pdf")
        document = fitz.open()
        page = document.new_page(width=180, height=100)
        page.insert_text((-3 if kind == "clipping" else 20, 50), "Collision A", fontsize=12)
        if kind == "overlap":
            page.insert_text((25, 52), "Collision B", fontsize=12)
        elif kind == "stroke":
            page.draw_line((15, 45), (110, 45), width=1)
        elif kind == "clean":
            page.insert_text((20, 78), "Clear B", fontsize=12)
        document.save(path)
        document.close()
        return path

    def test_real_overlap_is_not_exempted(self):
        with tempfile.TemporaryDirectory() as folder:
            result = adapter.audit_pdf(self.make_pdf(folder, "overlap"))
        self.assertEqual(adapter.exit_code(result), 1)
        self.assertTrue(any(f["kind"] == "text-text" for f in result["findings"]))

    def test_real_stroke_collision_is_not_exempted(self):
        with tempfile.TemporaryDirectory() as folder:
            result = adapter.audit_pdf(self.make_pdf(folder, "stroke"))
        self.assertEqual(adapter.exit_code(result), 1)
        self.assertTrue(any(f["kind"] == "text-stroke" for f in result["findings"]))

    def test_page_clipping_is_not_exempted(self):
        with tempfile.TemporaryDirectory() as folder:
            result = adapter.audit_pdf(self.make_pdf(folder, "clipping"))
        self.assertEqual(adapter.exit_code(result), 1)
        self.assertTrue(any(f["kind"] == "text-page-clipping" for f in result["findings"]))

    def test_clean_text_passes_unchanged_thresholds(self):
        with tempfile.TemporaryDirectory() as folder:
            result = adapter.audit_pdf(self.make_pdf(folder, "clean"))
        self.assertEqual(adapter.exit_code(result), 0)
        self.assertTrue(result["difference_report"]["thresholds_unchanged"])

    def test_multiline_and_large_gap_trace_are_split(self):
        chars = [(ord("A"), 1, (20, 30), (20, 22, 26, 32)),
                 (ord("B"), 2, (20, 55), (20, 47, 26, 57)),
                 (ord("C"), 3, (90, 55), (90, 47, 96, 57))]
        runs, counts = adapter.split_trace({"size": 10, "dir": (1, 0), "chars": chars})
        self.assertEqual([r["text"] for r in runs], ["A", "B", "C"])
        self.assertEqual(counts["baseline_splits"], 1)
        self.assertEqual(counts["gap_splits"], 1)

    def test_forest_cairo_regression(self):
        path = ROOT / "07_figures/main/forest.pdf"
        if not path.exists():
            self.skipTest("Generate the bundled forest example before this integration regression")
        result = adapter.audit_pdf(path)
        self.assertEqual(result["summary"]["fail"], 0)
        self.assertGreater(sum(d["baseline_splits"] for d in result["adapter"]["extraction_diagnostics"]), 0)

    def rotated_pdf(self, folder, kind):
        path = Path(folder) / (kind + ".pdf")
        document = fitz.open()
        page = document.new_page(width=180, height=140)
        origin = fitz.Point(40, 110)
        page.insert_text(origin, "Region 1", fontsize=12, morph=(origin, fitz.Matrix(45)))
        if kind == "rotated_clean":
            second = fitz.Point(62, 110)
            page.insert_text(second, "Region 2", fontsize=12, morph=(second, fitz.Matrix(45)))
        elif kind == "rotated_overlap":
            second = fitz.Point(41, 110)
            page.insert_text(second, "Region 2", fontsize=12, morph=(second, fitz.Matrix(45)))
        elif kind == "rotated_stroke":
            page.draw_line((37, 96), (59, 96), width=1)
        document.save(path)
        document.close()
        return path

    def test_oblique_bbox_overlap_without_quad_collision_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            result = adapter.audit_pdf(self.rotated_pdf(folder, "rotated_clean"))
        self.assertEqual(adapter.exit_code(result), 0)
        self.assertTrue(result["difference_report"]["thresholds_unchanged"])
        self.assertGreater(result["upstream_report"]["summary"]["fail"], 0)

    def test_true_oblique_overlap_still_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            result = adapter.audit_pdf(self.rotated_pdf(folder, "rotated_overlap"))
        self.assertEqual(adapter.exit_code(result), 1)
        self.assertTrue(any(f["kind"] == "text-text" and f.get("geometry") == "oriented-glyph-quad"
                            for f in result["findings"]))

    def test_true_oblique_stroke_collision_still_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            result = adapter.audit_pdf(self.rotated_pdf(folder, "rotated_stroke"))
        self.assertEqual(adapter.exit_code(result), 1)
        self.assertTrue(any(f["kind"] == "text-stroke" and f.get("geometry") == "oriented-glyph-quad"
                            for f in result["findings"]))


if __name__ == "__main__":
    unittest.main()
