"""Shared, strict plotting contracts. No statistical estimation is performed here."""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import math
from pathlib import Path

import yaml
import jsonschema

ROOT = Path(__file__).resolve().parents[2]
STYLE_DIR = ROOT / "10_resources" / "styles"

REGISTRY = {
    "forest": {"backend": "r", "required": ["label", "estimate", "lower", "upper"], "numeric": ["estimate", "lower", "upper"], "unique": ["label"], "description": "Precomputed effects and intervals"},
    "scatter": {"backend": "r", "required": ["x", "y"], "numeric": ["x", "y"], "unique": [], "description": "All supplied observations; no fitted line"},
    "heatmap": {"backend": "r", "required": ["row", "column", "value"], "numeric": ["value"], "unique": ["row", "column"], "description": "Long-format matrix; no hidden scaling or clustering"},
    "volcano": {"backend": "r", "required": ["label", "effect", "p_value"], "numeric": ["effect", "p_value"], "unique": ["label"], "description": "Supplied effects and raw/adjusted P values"},
    "trajectory": {"backend": "r", "required": ["x", "estimate", "lower", "upper", "group"], "numeric": ["x", "estimate", "lower", "upper"], "unique": ["group", "x"], "description": "Precomputed curves and explicitly defined intervals"},
    "roc": {"backend": "r", "required": ["model", "fpr", "tpr"], "numeric": ["fpr", "tpr"], "unique": [], "description": "Supplied ROC coordinates; no inferred AUC"},
    "distribution": {"backend": "r", "required": ["id", "group", "value"], "numeric": ["value"], "unique": ["id", "group"], "description": "All observations with box summary; optional explicit pairing"},
    "lollipop": {"backend": "r", "required": ["label", "value"], "numeric": ["value"], "unique": ["label"], "description": "Ordered supplied values, no automatic selection"},
    "bar_interval": {"backend": "r", "required": ["label", "estimate", "lower", "upper"], "numeric": ["estimate", "lower", "upper"], "unique": ["label"], "description": "Precomputed summary and intervals with definitions"},
    "network": {"backend": "python", "required": ["source", "target", "weight"], "numeric": ["weight"], "unique": ["source", "target"], "description": "Explicit edge list plus nodes CSV with x/y coordinates"},
    "image_plate": {"backend": "python", "required": ["label", "path"], "numeric": [], "unique": ["label"], "description": "Supplied images; no recolouring, contrast, or scientific reconstruction"},
}


class ContractError(ValueError):
    pass


def deep_merge(base, patch):
    out = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_style(profile="main", family=None):
    if profile not in {"main", "supplementary"}:
        raise ContractError("profile must be main or supplementary; Extended Data requires an explicit choice")
    base = yaml.safe_load((STYLE_DIR / "style.base.yaml").read_text())
    patch = yaml.safe_load((STYLE_DIR / f"style.{profile}.yaml").read_text())
    style = deep_merge(base, patch)
    if family:
        families = style.get("families", {})
        if family not in families:
            raise ContractError(f"Unknown family {family!r}; choose from {list(families)}")
        style = deep_merge(style, families[family])
        style["family"] = family
    schema = json.loads((STYLE_DIR / "style.schema.json").read_text())
    jsonschema.validate(style, schema)
    return style


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_table(path, mapping=None):
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise ContractError(f"Input file not found: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t" if path.suffix.lower() == ".tsv" else ",")
        headers = reader.fieldnames
        if not headers or any(not h for h in headers) or len(set(headers)) != len(headers):
            raise ContractError("Input must have unique nonempty column headers")
        rows = list(reader)
    if not rows:
        raise ContractError("Input table has no observations")
    if any(None in row for row in rows):
        raise ContractError("At least one row contains more fields than the header")
    mapping = mapping or {}
    for standard, actual in mapping.items():
        if actual not in headers:
            raise ContractError(f"Mapped column does not exist: {actual}")
        if standard != actual and standard in headers:
            raise ContractError(f"Column mapping would overwrite {standard}")
    if len(set(mapping.values())) != len(mapping):
        raise ContractError("Two roles cannot map to the same source column")
    rename = {actual: standard for standard, actual in mapping.items()}
    return [{rename.get(k, k): v for k, v in row.items()} for row in rows], path


def required_option(options, name):
    value = options.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ContractError(f"options.{name} must be explicitly specified")
    return value


def validate_data(kind, rows, options=None, data_path=None):
    """Validate every supplied row; never drop, reorder or estimate an observation."""
    options = copy.deepcopy(options or {})
    if kind not in REGISTRY:
        raise ContractError(f"Unsupported plot type: {kind}")
    if not rows:
        raise ContractError("Input table has no observations")
    spec = REGISTRY[kind]
    missing = [c for c in spec["required"] if c not in rows[0]]
    if missing:
        raise ContractError(f"Missing required columns: {', '.join(missing)}")
    out = copy.deepcopy(rows)
    for index, row in enumerate(out, 2):
        for column in spec["required"]:
            value = row.get(column)
            if value is None or (isinstance(value, str) and value.strip() == ""):
                raise ContractError(f"Row {index}: missing {column}; no rows were removed")
        for column in spec["numeric"]:
            try:
                value = float(row[column])
            except (ValueError, TypeError):
                raise ContractError(f"Row {index}: {column} must be numeric") from None
            if not math.isfinite(value):
                raise ContractError(f"Row {index}: {column} must be finite")
            row[column] = value
        if "group" in row and not str(row["group"] or "").strip():
            raise ContractError(f"Row {index}: group is present but missing")
    if spec["unique"]:
        keys = [tuple(r[c] for c in spec["unique"]) for r in out]
        if len(set(keys)) != len(keys):
            raise ContractError(f"Duplicate key: {' + '.join(spec['unique'])}")
    if "group_order" in options:
        actual = {str(r.get("group", r.get("model", "All"))) for r in out}
        order = list(map(str, options["group_order"]))
        if len(set(order)) != len(order) or set(order) != actual:
            raise ContractError("group_order must list every supplied group exactly once")
    if kind in {"forest", "trajectory", "bar_interval"}:
        required_option(options, "interval_definition")
        if any(not r["lower"] <= r["estimate"] <= r["upper"] for r in out):
            raise ContractError("Every interval must satisfy lower <= estimate <= upper")
    if kind == "forest":
        effect = required_option(options, "effect_type")
        scale = required_option(options, "x_scale")
        null = float(required_option(options, "null"))
        if not math.isfinite(null) or scale not in {"linear", "log10"}:
            raise ContractError("Forest null must be finite and x_scale linear or log10")
        if effect in {"OR", "HR", "RR"} and null != 1:
            raise ContractError("OR/HR/RR require null=1")
        if effect in {"OR", "HR", "RR"} and any(r[c] < 0 for r in out for c in ("estimate", "lower", "upper")):
            raise ContractError("Ratio estimates and intervals cannot be negative; zero boundaries require a linear axis")
        if effect in {"beta", "difference", "log_OR", "log_HR"} and null != 0:
            raise ContractError("Additive/log-effect estimates require null=0")
        if scale == "log10" and (null <= 0 or any(r[c] <= 0 for r in out for c in ("estimate", "lower", "upper"))):
            raise ContractError("Log forest axes require strictly positive intervals and null")
    if kind == "bar_interval":
        required_option(options, "center_definition")
    if kind == "heatmap":
        required_option(options, "value_label")
        policy = options.get("missing_policy", "error")
        if policy not in {"error", "show"}:
            raise ContractError("missing_policy must be error or show")
        expected = len({r["row"] for r in out}) * len({r["column"] for r in out})
        if len(out) != expected and policy == "error":
            raise ContractError("Incomplete heatmap matrix; supply every cell or explicitly set missing_policy=show")
        for axis in ("row", "column"):
            order = options.get(f"{axis}_order")
            if order is not None and (len(set(order)) != len(order) or set(order) != {r[axis] for r in out}):
                raise ContractError(f"{axis}_order must list every supplied {axis} exactly once")
    if kind == "volcano":
        required_option(options, "effect_label")
        effect_type = required_option(options, "effect_type")
        null = float(required_option(options, "effect_null"))
        if not math.isfinite(null):
            raise ContractError("effect_null must be finite")
        if effect_type in {"OR", "HR", "RR"}:
            if null != 1 or any(r["effect"] < 0 for r in out):
                raise ContractError("Ratio volcano plots require effect_null=1 and nonnegative effects")
        if effect_type in {"beta", "difference", "log2FC", "log_OR", "log_HR"} and null != 0:
            raise ContractError("Additive/log effect volcano plots require effect_null=0")
        if options.get("x_scale", "linear") not in {"linear", "log10"}:
            raise ContractError("Volcano x_scale must be linear or log10")
        if options.get("x_scale") == "log10" and (null <= 0 or any(r["effect"] <= 0 for r in out)):
            raise ContractError("Log volcano axes require strictly positive effects and null")
        p_type = required_option(options, "p_type")
        if p_type not in {"raw", "adjusted"}:
            raise ContractError("p_type must be raw or adjusted")
        threshold = float(required_option(options, "p_threshold"))
        if not 0 < threshold < 1:
            raise ContractError("p_threshold must lie strictly between 0 and 1")
        if any(not 0 < r["p_value"] <= 1 for r in out):
            raise ContractError("p_value must be in (0,1]; explicitly resolve numerical zero upstream")
    if kind in {"roc", "trajectory"}:
        groupcol = "model" if kind == "roc" else "group"
        xcol = "fpr" if kind == "roc" else "x"
        last = {}
        for row in out:
            group = row[groupcol]
            if group in last and row[xcol] < last[group]:
                raise ContractError(f"{xcol} must be supplied in nondecreasing order within {groupcol}; no silent sorting")
            last[group] = row[xcol]
        if kind == "roc":
            if any(not (0 <= r["fpr"] <= 1 and 0 <= r["tpr"] <= 1) for r in out):
                raise ContractError("ROC fpr/tpr must be within [0,1]")
            last_tpr = {}
            for row in out:
                if row["model"] in last_tpr and row["tpr"] < last_tpr[row["model"]]:
                    raise ContractError("ROC tpr must be nondecreasing within each supplied model")
                last_tpr[row["model"]] = row["tpr"]
    if kind == "distribution":
        groups = {r["group"] for r in out}
        ids = {r["id"] for r in out}
        paired = options.get("paired", False)
        if not isinstance(paired, bool):
            raise ContractError("paired must be a JSON boolean, not a string")
        if not paired and len(ids) != len(out):
            raise ContractError("Repeated id across groups: explicitly set paired=true or resolve the independent unit")
        if paired and len(out) != len(ids) * len(groups):
            raise ContractError("Paired distribution requires every id in every displayed group")
        options["independent_ids"] = len(ids)
        options["unit_definition"] = required_option(options, "unit_definition")
    if kind == "network":
        if not isinstance(options.get("directed", False), bool):
            raise ContractError("directed must be a JSON boolean, not a string")
        nodes_path = Path(required_option(options, "nodes"))
        if not nodes_path.is_absolute() and data_path:
            nodes_path = Path(data_path).parent / nodes_path
        nodes, nodes_path = read_table(nodes_path)
        for col in ("id", "x", "y"):
            if col not in nodes[0]:
                raise ContractError(f"Nodes CSV requires {col}")
        ids = [r["id"] for r in nodes]
        if any(not x for x in ids) or len(set(ids)) != len(ids):
            raise ContractError("Node ids must be nonempty and unique")
        for node in nodes:
            for col in ("x", "y"):
                try:
                    node[col] = float(node[col])
                except (TypeError, ValueError):
                    raise ContractError(f"Node {node['id']}: {col} must be numeric") from None
                if not math.isfinite(node[col]):
                    raise ContractError("Node coordinates must be finite")
        if any(r["source"] not in ids or r["target"] not in ids for r in out):
            raise ContractError("Every edge endpoint must exist in the nodes CSV")
        if any(r["source"] == r["target"] for r in out):
            raise ContractError("Self-edges require an explicitly implemented self-loop geometry")
        if not options.get("directed", False):
            pairs = [tuple(sorted((r["source"], r["target"]))) for r in out]
            if len(set(pairs)) != len(pairs):
                raise ContractError("Undirected edge list contains reversed duplicate pairs")
        options["nodes"] = str(nodes_path)
        options["nodes_sha256"] = sha256(nodes_path)
        options["node_records"] = nodes
    if kind == "image_plate":
        from PIL import Image
        for row in out:
            image = Path(row["path"])
            if not image.is_absolute() and data_path:
                image = Path(data_path).parent / image
            if not image.is_file():
                raise ContractError(f"Image not found: {image}")
            with Image.open(image) as opened:
                if opened.mode not in {"RGB", "L"}:
                    raise ContractError(f"Image {image.name}: only display-ready 8-bit RGB or L is accepted; prepare high-bit-depth, palette or alpha images explicitly upstream")
            row["path"] = str(image.resolve())
            row["sha256"] = sha256(image)
        required_option(options, "image_provenance")
    labels = options.get("label_values", [])
    if labels and "label" in out[0] and any(label not in {r["label"] for r in out} for label in labels):
        raise ContractError("label_values contains a label absent from the input")
    return out, options
