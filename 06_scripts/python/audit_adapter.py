#!/usr/bin/env python3
"""Project-local character-run adapter for rendered PDF collision QA.

Cairo can place unrelated labels in one PDF text trace, including labels on
different baselines and tick labels separated by large empty gaps. The vendored
auditor's union of a whole trace can consequently cover text-free regions. This
adapter replaces text extraction and uses recovered oriented glyph quadrilaterals
for rotated text comparisons. Collision thresholds and exit-code contract remain
unchanged. An unmodified upstream report and explicit differences are retained.

This is a QA extractor, not a renderer, an OCR engine or an exemption mechanism.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from itertools import combinations
from pathlib import Path
from typing import Any


UPSTREAM_PATH = Path(__file__).resolve().parents[1] / "qa_tools" / "audit_figure_collisions.py"
_spec = importlib.util.spec_from_file_location("_figure_studio_collision_upstream", UPSTREAM_PATH)
if _spec is None or _spec.loader is None:
    raise RuntimeError(f"Cannot load vendored collision auditor: {UPSTREAM_PATH}")
upstream = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = upstream
_spec.loader.exec_module(upstream)

try:
    import pymupdf as fitz
except ImportError:
    import fitz


def _projection(point, direction):
    return float(point[0]) * direction[0] + float(point[1]) * direction[1]


def _rect_projection(rect, direction):
    x0, y0, x1, y1 = rect
    values = [_projection(p, direction) for p in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))]
    return min(values), max(values)


def _character(character):
    try:
        code = int(character[0])
        return chr(code) if 0 <= code <= 0x10FFFF else "\ufffd"
    except (TypeError, ValueError, OverflowError):
        return "\ufffd"


def _is_rotated(direction):
    return abs(direction[0]) > 1e-6 and abs(direction[1]) > 1e-6


def _oriented_run(ink, direction):
    """Rectangle in the actual writing frame, enclosing all recovered glyphs.

    Texttrace character rectangles have fontsize height, irrespective of font
    ascender/descender. Recover with that documented height, without changing
    PyMuPDF's process-global small-glyph setting.
    """
    normal = (-direction[1], direction[0])
    vertices = [p for c in ink for p in c["quad"]]
    along = [_projection(p, direction) for p in vertices]
    across = [_projection(p, normal) for p in vertices]
    bounds = min(along), min(across), max(along), max(across)
    a0, n0, a1, n1 = bounds
    polygon = [(a * direction[0] + n * normal[0], a * direction[1] + n * normal[1])
               for a, n in ((a0, n0), (a1, n0), (a1, n1), (a0, n1))]
    return polygon, bounds


def _polygon_area(polygon):
    return abs(sum(p[0] * q[1] - q[0] * p[1]
                   for p, q in zip(polygon, polygon[1:] + polygon[:1]))) / 2 if polygon else 0.0


def _polygon_intersection(subject, clip):
    """Convex polygon clipping; no bbox subtraction or label exemption."""
    output = list(subject)
    for a, b in zip(clip, clip[1:] + clip[:1]):
        incoming, output = output, []
        if not incoming:
            break
        cross = lambda p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        start = incoming[-1]
        for end in incoming:
            cs, ce = cross(start), cross(end)
            if (cs >= -1e-9) != (ce >= -1e-9):
                proportion = cs / (cs - ce)
                output.append((start[0] + proportion * (end[0] - start[0]),
                               start[1] + proportion * (end[1] - start[1])))
            if ce >= -1e-9:
                output.append(end)
            start = end
    return output


def split_trace(trace: dict[str, Any]):
    """Return contiguous physical runs, retaining independent overprinted text.

    Split conditions are extraction boundaries, not collision tolerances:
    (1) baseline changes by more than 0.25 pt;
    (2) origin backtracks by more than 0.1 pt along the writing direction;
    (3) the next glyph starts more than 0.75 em beyond the previous glyph box.
    Whitespace has no visible ink and is excluded from run bounding rectangles.
    Glyphs on different baselines are never unioned into the same rectangle.
    """
    raw_direction = trace.get("dir", (1.0, 0.0))
    norm = math.hypot(*raw_direction)
    direction = tuple(float(v) / norm for v in raw_direction) if norm else (1.0, 0.0)
    normal = (-direction[1], direction[0])
    size = max(float(trace.get("size") or 0), 1.0)
    runs, current = [], []
    previous = None
    counts = {"baseline_splits": 0, "gap_splits": 0, "backtrack_splits": 0}
    for char in trace.get("chars", ()):
        if len(char) < 4:
            raise ValueError("Text trace character lacks origin/bbox; collision QA is not auditable")
        text = _character(char)
        origin = tuple(float(v) for v in char[2])
        bbox = upstream.normalize_rect(char[3])
        if not all(math.isfinite(v) for v in (*origin, *bbox)):
            raise ValueError("Nonfinite character geometry; collision QA is not auditable")
        quad_span = {**trace, "ascender": 1.0, "descender": 0.0}
        quad = fitz.recover_char_quad(direction, quad_span, tuple(char))
        record = {"text": text, "origin": origin, "bbox": bbox,
                  "quad": [tuple(p) for p in (quad.ul, quad.ur, quad.lr, quad.ll)]}
        if previous is not None:
            baseline_jump = abs(_projection(origin, normal) - _projection(previous["origin"], normal))
            advance = _projection(origin, direction) - _projection(previous["origin"], direction)
            next_start = _rect_projection(bbox, direction)[0]
            previous_end = _rect_projection(previous["bbox"], direction)[1]
            reason = ("baseline_splits" if baseline_jump > 0.25 else
                      "backtrack_splits" if advance < -0.1 else
                      "gap_splits" if next_start - previous_end > max(1.0, size * 0.75) else None)
            if reason:
                if current:
                    runs.append(current)
                current = []
                counts[reason] += 1
        current.append(record)
        previous = record
    if current:
        runs.append(current)
    visible = []
    for run in runs:
        ink = [c for c in run if c["text"] and not c["text"].isspace()]
        if not ink:
            continue
        bbox = upstream.union_rects(c["bbox"] for c in ink)
        polygon, local_bounds = _oriented_run(ink, direction)
        visible.append({"text": "".join(c["text"] for c in run).strip(), "bbox": bbox,
                        "baseline_origin": ink[0]["origin"], "direction": direction,
                        "glyph_count": len(ink), "polygon": polygon, "local_bounds": local_bounds})
    return visible, counts


def extract_pdf_geometry(path: Path):
    pages = upstream.extract_pdf_geometry(path)
    diagnostics = []
    with fitz.open(path) as document:
        for page, geometry in zip(document, pages):
            trace_rows, text_rows = [], []
            oriented = {}
            raw_trace_count = 0
            split_counts = {"baseline_splits": 0, "gap_splits": 0, "backtrack_splits": 0}
            for trace in page.get_texttrace():
                raw_trace_count += 1
                runs, counts = split_trace(trace)
                for key, value in counts.items():
                    split_counts[key] += value
                for run in runs:
                    index = len(trace_rows)
                    trace_rows.append(upstream.TraceBox(index=index, text=run["text"], bbox=run["bbox"]))
                    if upstream.rect_intersection(run["bbox"], geometry.bbox) is not None:
                        oriented[len(text_rows)] = run
                        text_rows.append(upstream.TextBox(index=len(text_rows), text=run["text"], bbox=run["bbox"]))
            diagnostics.append({"page": geometry.page, "upstream_visible_text_box_count": len(geometry.texts),
                                "raw_text_trace_count": raw_trace_count,
                                "adapted_visible_text_run_count": len(text_rows),
                                "adapted_text_trace_count": len(trace_rows),
                                "rotated_text_run_count": sum(_is_rotated(r["direction"]) for r in oriented.values()),
                                **split_counts})
            geometry.texts = text_rows
            geometry.traces = trace_rows
            geometry.oriented_text = oriented
    return pages, diagnostics


def _refine_rotated_findings(report, pages, *, text_inset_pt, min_overlap_ratio):
    """Recompute comparisons involving oblique text in the real writing frame.

    Axis-aligned boxes cannot represent 45-degree labels: their empty corners
    overlap even when the physical words are far apart. Use oriented polygons
    at the same area-ratio threshold; do not suppress genuine rotated collisions.
    Fill/image-edge warnings and page clipping keep the upstream checks.
    """
    refined, diagnostics = [], []
    for page in pages:
        rotated = {i for i, run in page.oriented_text.items() if _is_rotated(run["direction"])}
        keys = {(t.text, tuple(t.bbox)) for t in page.texts if t.index in rotated}
        for finding in report["findings"]:
            if finding["page"] != page.page:
                continue
            primary = (finding["text"], tuple(finding["text_bbox"])) in keys
            secondary = (finding.get("other_text"), tuple(finding.get("other_bbox") or ())) in keys
            if (finding["kind"] == "text-text" and (primary or secondary)) or (finding["kind"] == "text-stroke" and primary):
                continue
            refined.append(finding)
        compared, collided = 0, 0
        for first, second in combinations(page.texts, 2):
            if first.index not in rotated and second.index not in rotated:
                continue
            compared += 1
            one, two = page.oriented_text[first.index]["polygon"], page.oriented_text[second.index]["polygon"]
            denominator = min(_polygon_area(one), _polygon_area(two))
            ratio = _polygon_area(_polygon_intersection(one, two)) / denominator if denominator else 0
            if ratio < min_overlap_ratio:
                continue
            collided += 1
            refined.append({"severity": "FAIL", "kind": "text-text", "page": page.page,
                            "message": f"Oriented text rectangles overlap by {ratio:.1%} of the smaller rectangle",
                            "text": first.text, "text_bbox": first.bbox,
                            "other_text": second.text, "other_bbox": second.bbox,
                            "object_count": 1, "object_indexes": (), "geometry": "oriented-glyph-quad",
                            "text_polygon": one, "other_polygon": two, "overlap_ratio": ratio})
        for text in page.texts:
            if text.index not in rotated:
                continue
            run = page.oriented_text[text.index]
            direction, bounds = run["direction"], run["local_bounds"]
            normal = (-direction[1], direction[0])
            inner = upstream.rect_inset(bounds, text_inset_pt)
            hit = []
            for stroke in page.strokes:
                expanded = upstream.rect_expand(inner, max(0.0, stroke.width) / 2)
                segments = [tuple((_projection(p, direction), _projection(p, normal)) for p in segment)
                            for segment in stroke.segments]
                if any(upstream.segment_intersects_rect(segment, expanded) for segment in segments):
                    hit.append(stroke)
            if hit:
                refined.append({"severity": "FAIL", "kind": "text-stroke", "page": page.page,
                                "message": f"Oriented text is crossed by {len(hit)} stroked path(s)",
                                "text": text.text, "text_bbox": text.bbox, "other_text": None,
                                "other_bbox": upstream.union_rects(s.bbox for s in hit),
                                "object_count": len(hit), "object_indexes": tuple(s.index for s in hit),
                                "geometry": "oriented-glyph-quad", "text_polygon": run["polygon"]})
        diagnostics.append({"page": page.page, "rotated_pair_comparisons": compared,
                            "rotated_text_collisions": collided})
    report["findings"] = sorted(refined, key=lambda f: (0 if f["severity"] == "FAIL" else 1, f["page"], f["kind"], f["text_bbox"]))
    report["summary"]["fail"] = sum(f["severity"] == "FAIL" for f in refined)
    report["summary"]["warn"] = sum(f["severity"] == "WARN" for f in refined)
    report["verdict"] = ("NOT AUDITABLE" if not report["auditable"] else
                         "FIX BEFORE DELIVERY" if report["summary"]["fail"] else
                         "REVIEW REQUIRED" if report["summary"]["warn"] else "PASS")
    return diagnostics


def _signature(finding):
    return json.dumps({k: finding.get(k) for k in ("severity", "kind", "page", "text", "other_text", "text_bbox", "other_bbox")}, sort_keys=True)


def audit_pdf(path: Path | str, *, text_inset_pt=0.6, min_overlap_ratio=0.05,
              clipping_tolerance_pt=0.5):
    """Return adapted report including the unchanged upstream audit for comparison."""
    path = Path(path)
    params = dict(text_inset_pt=text_inset_pt, min_overlap_ratio=min_overlap_ratio,
                  clipping_tolerance_pt=clipping_tolerance_pt)
    original = upstream.audit_pdf(path, **params)
    pages, diagnostics = extract_pdf_geometry(path)
    report = {"pdf": str(path), **upstream.audit_geometries(pages, **params)}
    rotated_diagnostics = _refine_rotated_findings(report, pages, text_inset_pt=text_inset_pt,
                                                  min_overlap_ratio=min_overlap_ratio)
    original_signatures = {_signature(f) for f in original["findings"]}
    adapted_signatures = {_signature(f) for f in report["findings"]}
    difference = {"pdf": str(path), "upstream_verdict": original["verdict"],
                  "adapted_verdict": report["verdict"],
                  "upstream_summary": original["summary"], "adapted_summary": report["summary"],
                  "thresholds_unchanged": report["thresholds"] == original["thresholds"],
                  "upstream_only_findings": [f for f in original["findings"] if _signature(f) not in adapted_signatures],
                  "adapted_only_findings": [f for f in report["findings"] if _signature(f) not in original_signatures],
                  "interpretation": "Text extraction and rotated-text geometry are refined. A finding absent after refinement is not automatically proven false; final-size visual review remains required."}
    report["adapter"] = {"name": "character-baseline-run-oriented-v2", "upstream_module": "audit_figure_collisions.py",
                         "scope": "Text-run extraction and oriented glyph-quad comparisons; collision thresholds are unchanged. Fill/image-edge and clipping checks remain upstream.",
                         "extraction_diagnostics": diagnostics,
                         "oriented_geometry_diagnostics": rotated_diagnostics,
                         "upstream_verdict": original["verdict"], "upstream_summary": original["summary"]}
    report["upstream_report"] = original
    report["difference_report"] = difference
    return report


def exit_code(result, strict=False):
    return upstream.exit_code(result, strict=strict)


def write_reports(result, json_out: Path | str):
    output = Path(json_out)
    output.parent.mkdir(parents=True, exist_ok=True)
    stem = output.with_suffix("")
    upstream_out = stem.with_name(stem.name + ".upstream.json")
    difference_out = stem.with_name(stem.name + ".difference.json")
    for path, content in ((upstream_out, result["upstream_report"]),
                          (difference_out, result["difference_report"]), (output, result)):
        path.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"adapted_report": str(output), "upstream_report": str(upstream_out), "difference_report": str(difference_out)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--overlay-pdf", type=Path)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--text-inset-pt", type=float, default=0.6)
    parser.add_argument("--min-overlap-ratio", type=float, default=0.05)
    parser.add_argument("--clipping-tolerance-pt", type=float, default=0.5)
    args = parser.parse_args(argv)
    try:
        result = audit_pdf(args.pdf, text_inset_pt=args.text_inset_pt,
                           min_overlap_ratio=args.min_overlap_ratio,
                           clipping_tolerance_pt=args.clipping_tolerance_pt)
        if args.json_out:
            write_reports(result, args.json_out)
        if args.overlay_pdf:
            upstream.write_overlay_pdf(args.pdf, args.overlay_pdf, result["findings"])
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else upstream.render_text(result, strict=args.strict))
        return exit_code(result, strict=args.strict)
    except Exception as exc:
        result = {"pdf": str(args.pdf), "auditable": False, "verdict": "NOT AUDITABLE", "error": f"{type(exc).__name__}: {exc}"}
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=2))
        print(json.dumps(result, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
