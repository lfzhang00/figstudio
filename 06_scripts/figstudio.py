#!/usr/bin/env python3
"""Figure Studio: R-first scientific figure rendering."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "06_scripts" / "python"))
from contracts import REGISTRY, ContractError, load_style, read_table, sha256, validate_data


def read_json(path):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ContractError("Configuration must be a JSON object")
    return value


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def runtime(name):
    override = os.environ.get("FIGSTUDIO_RSCRIPT" if name == "Rscript" else "FIGSTUDIO_PYTHON")
    if override:
        return override
    local = ROOT / "09_docs" / "runtime.local.json"
    if local.is_file():
        configured = read_json(local).get(name)
        if configured and Path(configured).is_file():
            return configured
    if name == "python":
        return sys.executable
    found = shutil.which(name)
    if found:
        return found
    candidate = Path.home() / "miniconda3" / "envs" / "R4.4" / "bin" / "Rscript"
    if candidate.is_file():
        return str(candidate)
    raise ContractError("Rscript was not found. Set FIGSTUDIO_RSCRIPT; no packages have been installed")


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def load_spec(args):
    spec_path = getattr(args, "spec", None)
    spec = read_json(spec_path) if spec_path else {}
    base = Path(spec_path).resolve().parent if spec_path else Path.cwd()
    if getattr(args, "type", None):
        spec["type"] = args.type
    if getattr(args, "data", None):
        spec["data"] = str(Path(args.data).expanduser().resolve())
    if getattr(args, "profile", None):
        spec["profile"] = args.profile
    if getattr(args, "family", None):
        spec["family"] = args.family
    if getattr(args, "options", None):
        spec["options"] = read_json(args.options)
    if "type" not in spec or "data" not in spec:
        raise ContractError("Specify --type and --data, or provide them in --spec")
    path = Path(spec["data"]).expanduser()
    spec["data"] = str(path if path.is_absolute() else (base / path).resolve())
    if not isinstance(spec.get("options", {}), dict):
        raise ContractError("options must be a JSON object")
    rows, data_path = read_table(spec["data"], spec.get("columns"))
    rows, options = validate_data(spec["type"], rows, spec.get("options"), data_path)
    spec["records"], spec["options"] = rows, options
    spec["profile"] = spec.get("profile", "main")
    return spec


def prepare(spec, prefix, overwrite=False):
    style = load_style(spec.get("profile", "main"), spec.get("family"))
    width = float(spec.get("width_mm", style["layout"]["single_width_mm"]))
    height = float(spec.get("height_mm", style["layout"]["single_height_mm"]))
    if not (0 < width <= 2000 and 0 < height <= 2000):
        raise ContractError("width_mm and height_mm must be positive and at most 2000")
    prefix = Path(prefix).expanduser().resolve()
    if prefix.suffix in {".pdf", ".svg", ".png"}:
        raise ContractError("--out is a prefix; omit .pdf/.svg/.png")
    existing = [str(prefix) + suffix for suffix in (".pdf", ".svg", ".png", ".manifest.json", ".source.csv")]
    if not overwrite and any(Path(p).exists() for p in existing):
        raise ContractError("Output already exists; use a new prefix or explicit --overwrite")
    prefix.parent.mkdir(parents=True, exist_ok=True)
    metadata = spec.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ContractError("metadata must be a JSON object")
    metadata = metadata | {
        "created_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(),
        "type": spec["type"], "n_rows": len(spec["records"]),
        "n_independent": metadata.get("n_independent"),
        "n_independent_note": "Not inferred from row count. See the supplied unit definition.",
        "source_file": str(Path(spec["data"]).name), "source_sha256": sha256(spec["data"]),
        "options": spec.get("options", {}), "column_mapping": spec.get("columns", {}),
        "data_kind": metadata.get("data_kind", "user_supplied_unverified"),
        "python": platform.python_version(), "style_family": spec.get("family", "atlas"),
        "transformations": {"rows_removed": 0, "sorting": "none", "statistical_tests": "none", "model_fitting": "none"},
    }
    if spec["type"] == "distribution":
        metadata["n_independent"] = spec["options"]["independent_ids"]
        metadata["n_independent_note"] = "Distinct supplied IDs; the user must verify that IDs are independent experimental units."
        metadata["transformations"]["descriptive_summary"] = "ggplot2 boxplot quartiles, median and 1.5-IQR whiskers; all raw observations shown"
    if spec["type"] == "volcano":
        metadata["transformations"]["display"] = "-log10 of supplied P values; sign and supplied threshold only; no correction performed"
    if spec["type"] == "heatmap":
        metadata["transformations"]["matrix"] = "No standardisation or clustering; unprovided cells are grey only when missing_policy=show"
    request = spec | {"out": str(prefix), "style": style, "width_mm": width, "height_mm": height,
                      "overwrite": overwrite, "metadata": metadata}
    return request


def run_backend(request):
    prefix = Path(request["out"])
    with tempfile.TemporaryDirectory(prefix="figstudio-") as folder:
        req = Path(folder) / "request.json"
        write_json(req, request)
        backend = REGISTRY[request["type"]]["backend"] if request.get("action") != "compose" else "r"
        if backend == "r":
            command = [runtime("Rscript"), str(ROOT / "06_scripts" / "R" / "render.R"), str(ROOT), str(req)]
        else:
            command = [runtime("python"), str(ROOT / "06_scripts" / "python" / "render_special.py"), str(req)]
        result = subprocess.run(command, text=True, capture_output=True,
                                env=os.environ | {"FIGSTUDIO_ROOT": str(ROOT), "FIGSTUDIO_PYTHON": runtime("python")})
        if result.returncode:
            write_json(f"{prefix}.render-error.json", {"status": "FAILED", "stdout": result.stdout, "stderr": result.stderr})
            raise ContractError(result.stderr.strip() or result.stdout.strip() or "Rendering failed")
        if request.get("action") != "compose":
            write_csv(f"{prefix}.source.csv", request["records"])
        if request.get("action") == "compose":
            folder = Path(f"{prefix}.sources")
            folder.mkdir(exist_ok=True)
            for i, panel in enumerate(request["panels"], 1):
                write_csv(folder / f"panel-{i:02d}.csv", panel["records"])
            manifest = read_json(f"{prefix}.manifest.json")
            manifest["panel_source_files"] = [f"{prefix.name}.sources/panel-{i:02d}.csv" for i in range(1, len(request["panels"])+1)]
            write_json(f"{prefix}.manifest.json", manifest)
        write_json(f"{prefix}.resolved-style.json", request["style"])
        Path(f"{prefix}.render-error.json").unlink(missing_ok=True)
    report = audit(prefix)
    if report["status"] == "FAIL":
        raise ContractError(f"Rendered QA failed; inspect {prefix}.qa.json before using this figure")
    print(f"{report['status']}: {prefix}.pdf")
    return report


def audit(prefix):
    prefix = Path(prefix).resolve()
    pdf = Path(f"{prefix}.pdf")
    if not pdf.is_file():
        raise ContractError(f"PDF not found: {pdf}")
    tools = ROOT / "06_scripts" / "qa_tools"
    text_result = subprocess.run([runtime("python"), str(tools / "audit_pdf_text.py"), str(pdf), "--min-pt", "5", "--json"],
                                 capture_output=True, text=True)
    try:
        text_report = json.loads(text_result.stdout)
    except json.JSONDecodeError:
        text_report = {"stdout": text_result.stdout, "stderr": text_result.stderr, "exit_code": text_result.returncode}
    write_json(f"{prefix}.text-audit.json", text_report)
    collision = subprocess.run([runtime("python"), str(ROOT / "06_scripts" / "python" / "audit_adapter.py"), str(pdf),
                                 "--json-out", f"{prefix}.collision-audit.json"], capture_output=True, text=True)
    collision_path = Path(f"{prefix}.collision-audit.json")
    collision_report = read_json(collision_path) if collision_path.is_file() else {"stdout": collision.stdout, "stderr": collision.stderr}
    statuses = [text_report.get("status", ""), collision_report.get("verdict", "")]
    status = "FAIL" if text_result.returncode != 0 or collision.returncode != 0 else "REVIEW_REQUIRED" if any("REVIEW" in x for x in statuses) else "PASS"
    report = {"status": status, "text_exit_code": text_result.returncode, "collision_exit_code": collision.returncode,
              "text_status": "PASS" if text_result.returncode == 0 and text_report.get("auditable") else "FAIL",
              "collision_status": collision_report.get("verdict"),
              "alignment_report": f"{prefix.name}.alignment.json",
              "scope": "Geometry and glyph preflight. Visual/scientific review remains necessary.",
              "human_review": "pending"}
    write_json(f"{prefix}.qa.json", report)
    manifest = Path(f"{prefix}.manifest.json")
    if manifest.is_file():
        m = read_json(manifest)
        m["qa"] = report
        write_json(manifest, m)
    return report


def command_plot(args):
    spec = load_spec(args)
    for key in ("width_mm", "height_mm"):
        value = getattr(args, key, None)
        if value is not None:
            spec[key] = value
    run_backend(prepare(spec, args.out, args.overwrite))


def command_compose(args):
    raw = read_json(args.spec)
    base = Path(args.spec).resolve().parent
    profile = args.profile or raw.get("profile", "main")
    style = load_style(profile, raw.get("family"))
    panels = []
    for item in raw.get("panels", []):
        if not isinstance(item, dict):
            raise ContractError("Each panel must be an object with a spec file")
        ns = argparse.Namespace(spec=str((base / item["spec"]).resolve()), type=None, data=None, profile=profile, family=None, options=None)
        spec = load_spec(ns)
        if REGISTRY[spec["type"]]["backend"] != "r":
            raise ContractError("R compositions take R panels; Python image plates have their own layout template")
        panels.append(spec)
    if len(panels) < 2:
        raise ContractError("A composition requires at least two panels")
    width = raw.get("width_mm", style["layout"]["composite_width_mm"])
    height = raw.get("height_mm", style["layout"]["composite_height_mm"])
    request = prepare(panels[0] | {"profile": profile, "width_mm": width, "height_mm": height,
        "family": raw.get("family"), "metadata": raw.get("metadata", {})}, args.out, args.overwrite)
    ncol = raw.get("ncol", style["layout"]["columns"])
    if not isinstance(ncol, int) or ncol < 1:
        raise ContractError("ncol must be a positive integer")
    guides = raw.get("guides", "keep")
    if guides not in {"keep", "collect"}:
        raise ContractError("guides must be keep or collect; collect only when group semantics are shared")
    request.update(action="compose", panels=panels, ncol=ncol, guides=guides,
                   alignment_exemptions=raw.get("alignment_exemptions", []))
    request["metadata"]["n_rows"] = None
    request["metadata"]["panels"] = [{"type": p["type"], "source_file": Path(p["data"]).name,
        "source_sha256": sha256(p["data"]), "n_rows": len(p["records"]), "options": p["options"]} for p in panels]
    request["metadata"]["source_file"] = None
    request["metadata"]["source_sha256"] = None
    request["metadata"]["type"] = "composition"
    run_backend(request)
    write_json(f"{request['out']}.panel-sources.json", request["metadata"]["panels"])


def command_validate(args):
    spec = load_spec(args)
    checked = {"records": spec["records"], "options": spec["options"],
               "source_sha256": sha256(spec["data"]), "n_rows": len(spec["records"])}
    if args.write_validated:
        write_json(args.write_validated, checked)
    print(json.dumps({"status": "PASS", "type": spec["type"], "n_rows": len(spec["records"]),
                      "n_independent": "not inferred from row count"}))


def command_doctor(args):
    modules = ["yaml", "jsonschema", "matplotlib", "PIL", "fitz", "numpy"]
    report = {"python": runtime("python"), "python_version": platform.python_version(),
              "modules": {p: importlib.util.find_spec(p) is not None for p in modules},
              "styles": {p: load_style(p)["version"] for p in ("main", "supplementary")}}
    try:
        rscript = runtime("Rscript")
        result = subprocess.run([rscript, "-e", 'cat(R.version.string,"\\n"); for(p in c("ggplot2","patchwork","yaml","jsonlite","svglite","ragg","ggrepel")) cat(p, requireNamespace(p,quietly=TRUE),"\\n")'],
                                capture_output=True, text=True, timeout=60)
        report["Rscript"], report["R_check"] = rscript, result.stdout.strip()
        report["status"] = "PASS" if result.returncode == 0 and "FALSE" not in result.stdout and all(report["modules"].values()) else "MISSING_DEPENDENCY"
    except (ContractError, OSError, subprocess.TimeoutExpired) as exc:
        report["status"], report["R_error"] = "MISSING_DEPENDENCY", str(exc)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.json_out:
        write_json(args.json_out, report)
    if report["status"] != "PASS":
        raise ContractError("Required runtime components are missing; see doctor output")


def command_demo(args):
    generate = ROOT / "06_scripts" / "generate_examples.py"
    subprocess.run([runtime("python"), str(generate)], check=True)
    folder = ROOT / "05_data" / "examples"
    failures = []
    profiles = ("main", "supplementary") if args.profile == "both" else (args.profile,)
    for profile in profiles:
        for kind in REGISTRY:
            if args.type and args.type != kind:
                continue
            ns = argparse.Namespace(spec=str(folder / f"{kind}.json"), type=None, data=None, profile=profile,
                                    family=None, options=None, out=str(Path(args.out) / profile / kind),
                                    overwrite=args.overwrite, width_mm=None, height_mm=None)
            try:
                command_plot(ns)
            except ContractError as exc:
                failures.append({"profile": profile, "type": kind, "error": str(exc)})
        if not args.type:
            try:
                composition = "composition.json" if profile == "main" else "supplementary_grid.json"
                command_compose(argparse.Namespace(spec=str(folder / composition), profile=profile,
                    out=str(Path(args.out) / profile / "composition"), overwrite=args.overwrite))
            except ContractError as exc:
                failures.append({"profile": profile, "type": "composition", "error": str(exc)})
    write_json(ROOT / "09_docs" / "demo_failures.json", failures)
    if failures:
        raise ContractError(f"{len(failures)} demo render(s) failed; see 09_docs/demo_failures.json")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Figure Studio: R-first main and supplementary scientific figures")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="List supported plot families and required columns")
    doctor = sub.add_parser("doctor", help="Check existing runtimes without installing anything")
    doctor.add_argument("--json-out")
    def data_args(p):
        p.add_argument("--spec", help="JSON figure specification")
        p.add_argument("--type", choices=list(REGISTRY))
        p.add_argument("--data", help="CSV or TSV")
        p.add_argument("--profile", choices=["main", "supplementary"])
        p.add_argument("--family", choices=["atlas", "clinical_blue", "effect_blue_red", "legacy_dense_dark"])
        p.add_argument("--options", help="JSON object with plot options")
    plot = sub.add_parser("plot", help="Render one plot with explicit data and metadata")
    data_args(plot)
    plot.add_argument("--out", required=True, help="Output prefix, without extension")
    plot.add_argument("--width-mm", type=float)
    plot.add_argument("--height-mm", type=float)
    plot.add_argument("--overwrite", action="store_true")
    validate = sub.add_parser("validate", help="Validate every row without plotting")
    data_args(validate)
    validate.add_argument("--write-validated", help=argparse.SUPPRESS)
    compose = sub.add_parser("compose", help="Compose validated R panels")
    compose.add_argument("--spec", required=True)
    compose.add_argument("--out", required=True)
    compose.add_argument("--profile", choices=["main", "supplementary"])
    compose.add_argument("--overwrite", action="store_true")
    demo = sub.add_parser("demo", help="Render explicitly synthetic examples")
    demo.add_argument("--profile", choices=["main", "supplementary", "both"], default="both")
    demo.add_argument("--type", choices=list(REGISTRY))
    demo.add_argument("--out", default=str(ROOT / "07_figures"))
    demo.add_argument("--overwrite", action="store_true")
    check = sub.add_parser("audit", help="Rerun PDF glyph and collision checks")
    check.add_argument("prefix")
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            print(json.dumps(REGISTRY, ensure_ascii=False, indent=2))
        elif args.command == "doctor": command_doctor(args)
        elif args.command == "plot": command_plot(args)
        elif args.command == "compose": command_compose(args)
        elif args.command == "validate": command_validate(args)
        elif args.command == "demo": command_demo(args)
        elif args.command == "audit":
            report = audit(args.prefix)
            print(json.dumps(report, indent=2))
            if report["status"] == "FAIL": return 2
        return 0
    except (ContractError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
