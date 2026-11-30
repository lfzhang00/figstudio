"""Independent scientific-contract checks, not visual snapshot comparisons.

Expected invariants were set in bio_stats_round1.md before the API was read:
never drop/reorder observations, reject invalid transformations and intervals,
keep supplied statistical meaning, and fail before rendering bad input.
"""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "06_scripts" / "python"))
from contracts import ContractError, REGISTRY, read_table, validate_data


class DataContracts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="figure_studio-contract-")
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.nodes = self.folder / "nodes.csv"
        self.nodes.write_text("id,x,y\nA,0,0\nB,1,1\nC,2,0\n", encoding="utf-8")
        self.image = self.folder / "source.png"
        Image.new("RGB", (2, 2), (128, 128, 128)).save(self.image)

    def fixture(self, kind):
        fixtures = {
            "forest": ([{"label": "Effect A", "estimate": "1.3", "lower": "1.1", "upper": "1.6"}],
                       {"effect_type": "HR", "x_scale": "log10", "null": 1, "interval_definition": "95% CI supplied by upstream model"}),
            "scatter": ([{"x": "1", "y": "2"}, {"x": "1", "y": "2"}, {"x": "0", "y": "3"}], {}),
            "heatmap": ([{"row": "R1", "column": "C1", "value": "-0.4"}, {"row": "R1", "column": "C2", "value": "0.8"}],
                        {"value_label": "Association coefficient"}),
            "volcano": ([{"label": "Feature A", "effect": "-0.5", "p_value": "0.02"}, {"label": "Feature B", "effect": "0.1", "p_value": "1"}],
                        {"effect_label": "Model coefficient", "effect_type": "beta", "effect_null": 0, "p_type": "adjusted", "p_threshold": 0.05}),
            "trajectory": ([{"x": "0", "estimate": "1", "lower": "0.5", "upper": "1.5", "group": "A"},
                            {"x": "1", "estimate": "2", "lower": "1.2", "upper": "2.6", "group": "A"}],
                           {"interval_definition": "Pointwise 95% CI supplied by upstream model"}),
            "roc": ([{"model": "Model A", "fpr": "0", "tpr": "0"}, {"model": "Model A", "fpr": "0", "tpr": "0.2"},
                     {"model": "Model A", "fpr": "0.4", "tpr": "0.7"}, {"model": "Model A", "fpr": "1", "tpr": "1"}], {}),
            "distribution": ([{"id": "P1", "group": "A", "value": "1"}, {"id": "P2", "group": "A", "value": "1"},
                              {"id": "P3", "group": "B", "value": "2"}], {"unit_definition": "Independent participant"}),
            "lollipop": ([{"label": "B", "value": "1"}, {"label": "A", "value": "3"}], {}),
            "bar_interval": ([{"label": "Group A", "estimate": "5", "lower": "4", "upper": "6"}],
                             {"interval_definition": "95% CI", "center_definition": "Mean"}),
            "network": ([{"source": "A", "target": "B", "weight": "-0.4"}],
                        {"nodes": str(self.nodes), "directed": False}),
            "image_plate": ([{"label": "Reference image", "path": str(self.image)}],
                            {"image_provenance": "One-pixel contract fixture, no scientific information"}),
        }
        return copy.deepcopy(fixtures[kind])

    def reject(self, kind, rows, options=None):
        with self.assertRaises(ContractError):
            validate_data(kind, rows, options or {}, self.folder / "input.csv")

    def test_all_implemented_families_accept_valid_input_without_mutation(self):
        """Valid examples must keep every observation, original order, and inputs."""
        self.assertEqual(set(REGISTRY), {"forest", "scatter", "heatmap", "volcano", "trajectory", "roc", "distribution", "lollipop", "bar_interval", "network", "image_plate"})
        for kind in REGISTRY:
            with self.subTest(kind=kind):
                rows, options = self.fixture(kind)
                before_rows, before_options = copy.deepcopy(rows), copy.deepcopy(options)
                normalized, normalized_options = validate_data(kind, rows, options, self.folder / "input.csv")
                self.assertEqual(rows, before_rows)
                self.assertEqual(options, before_options)
                self.assertEqual(len(normalized), len(rows))
                keys = [c for c in rows[0] if c not in REGISTRY[kind]["numeric"] and c != "path"]
                self.assertEqual([[r[c] for c in keys] for r in normalized], [[r[c] for c in keys] for r in rows])

    def test_missing_required_column_fails(self):
        for kind, spec in REGISTRY.items():
            with self.subTest(kind=kind):
                rows, options = self.fixture(kind)
                del rows[0][spec["required"][0]]
                self.reject(kind, rows, options)

    def test_missing_required_cell_fails_in_later_row(self):
        rows, options = self.fixture("scatter")
        rows[1]["y"] = ""
        self.reject("scatter", rows, options)

    def test_all_numeric_roles_reject_missing_nonnumeric_and_nonfinite(self):
        for kind, spec in REGISTRY.items():
            for column in spec["numeric"]:
                for bad in ("", None, "NA", "not-a-number", "NaN", "Inf", "-Inf"):
                    with self.subTest(kind=kind, column=column, bad=bad):
                        rows, options = self.fixture(kind)
                        rows[0][column] = bad
                        self.reject(kind, rows, options)

    def test_empty_data_and_unknown_family_fail(self):
        self.reject("scatter", [])
        self.reject("unknown-plot", [{"x": 1, "y": 1}])

    def test_duplicate_values_do_not_remove_distinct_observations(self):
        rows, options = self.fixture("scatter")
        normalized, _ = validate_data("scatter", rows, options)
        self.assertEqual(len(normalized), 3)
        self.assertEqual(normalized[0], normalized[1])

    def test_intervals_reject_reversed_bounds_and_uncovered_centers(self):
        for kind in ("forest", "trajectory", "bar_interval"):
            for center, low, high in ((2, 3, 1), (5, 1, 4), (0, 1, 3)):
                with self.subTest(kind=kind, bounds=(center, low, high)):
                    rows, options = self.fixture(kind)
                    rows[0].update(estimate=center, lower=low, upper=high)
                    self.reject(kind, rows, options)

    def test_interval_definition_is_not_invented(self):
        for kind in ("forest", "trajectory", "bar_interval"):
            with self.subTest(kind=kind):
                rows, options = self.fixture(kind)
                del options["interval_definition"]
                self.reject(kind, rows, options)

    def test_forest_ratio_estimates_never_negative(self):
        for effect in ("OR", "HR", "RR"):
            for scale in ("linear", "log10"):
                for center, low, high in ((0, -1, 1), (1, -0.1, 2), (-1, -2, -0.5)):
                    with self.subTest(effect=effect, scale=scale, bounds=(center, low, high)):
                        rows, options = self.fixture("forest")
                        rows[0].update(estimate=center, lower=low, upper=high)
                        options.update(effect_type=effect, x_scale=scale)
                        self.reject("forest", rows, options)

    def test_forest_zero_boundary_is_valid_on_linear_axis_only(self):
        # Exact conditional odds-ratio estimates/limits can reach zero.
        # Keep that legitimate boundary on a linear axis; never add epsilon.
        rows, options = self.fixture("forest")
        rows[0].update(estimate=0, lower=0, upper=0.625)
        options.update(effect_type="OR", x_scale="linear")
        normalized, _ = validate_data("forest", rows, options)
        self.assertEqual(normalized[0]["estimate"], 0)
        self.assertEqual(normalized[0]["lower"], 0)
        options["x_scale"] = "log10"
        self.reject("forest", rows, options)

    def test_forest_additive_negative_effect_is_valid(self):
        rows, options = self.fixture("forest")
        rows[0].update(estimate=-1, lower=-2, upper=0.5)
        options.update(effect_type="beta", x_scale="linear", null=0)
        normalized, _ = validate_data("forest", rows, options)
        self.assertEqual(normalized[0]["estimate"], -1)

    def test_forest_null_is_consistent_with_known_effect_type(self):
        for effect, null in (("OR", 0), ("HR", 0), ("RR", 0), ("beta", 1), ("log_HR", 1), ("log_OR", 1)):
            with self.subTest(effect=effect):
                rows, options = self.fixture("forest")
                options.update(effect_type=effect, null=null, x_scale="linear")
                self.reject("forest", rows, options)

    def test_roc_vertical_segments_accepted_without_reordering_or_auc(self):
        rows, options = self.fixture("roc")
        normalized, normalized_options = validate_data("roc", rows, options)
        self.assertEqual([r["fpr"] for r in normalized], [0, 0, 0.4, 1])
        self.assertEqual([r["tpr"] for r in normalized], [0, 0.2, 0.7, 1])
        self.assertFalse(any("auc" in str(k).lower() for k in normalized_options))

    def test_partial_roc_not_silently_completed(self):
        rows = [{"model": "A", "fpr": 0.1, "tpr": 0.3}, {"model": "A", "fpr": 0.6, "tpr": 0.8}]
        normalized, _ = validate_data("roc", rows)
        self.assertEqual(len(normalized), 2)
        self.assertEqual(normalized[0]["fpr"], 0.1)
        self.assertEqual(normalized[-1]["fpr"], 0.6)

    def test_roc_decreasing_coordinates_rejected_not_sorted(self):
        for col in ("fpr", "tpr"):
            with self.subTest(column=col):
                rows, options = self.fixture("roc")
                rows[-1][col] = 0.1
                self.reject("roc", rows, options)

    def test_roc_probability_bounds_enforced(self):
        for col in ("fpr", "tpr"):
            for value in (-0.01, 1.01):
                with self.subTest(column=col, value=value):
                    rows, options = self.fixture("roc")
                    rows[0][col] = value
                    self.reject("roc", rows, options)

    def test_heatmap_missing_cell_requires_explicit_show_policy(self):
        rows = [{"row": "R1", "column": "C1", "value": 1}, {"row": "R2", "column": "C2", "value": 2}]
        self.reject("heatmap", rows, {"value_label": "Supplied value"})
        normalized, _ = validate_data("heatmap", rows, {"value_label": "Supplied value", "missing_policy": "show"})
        self.assertEqual(len(normalized), 2)  # No zero filling or fabricated cells.

    def test_heatmap_show_policy_does_not_accept_a_fake_numeric_value(self):
        rows, options = self.fixture("heatmap")
        options["missing_policy"] = "show"
        rows[0]["value"] = "NA"
        self.reject("heatmap", rows, options)

    def test_duplicate_heatmap_cell_and_trajectory_key_rejected(self):
        for kind in ("heatmap", "trajectory"):
            with self.subTest(kind=kind):
                rows, options = self.fixture(kind)
                rows.append(copy.deepcopy(rows[0]))
                self.reject(kind, rows, options)

    def test_trajectory_input_order_is_not_silently_changed(self):
        rows, options = self.fixture("trajectory")
        self.reject("trajectory", list(reversed(rows)), options)

    def test_group_orders_cannot_omit_or_duplicate_supplied_groups(self):
        rows, options = self.fixture("distribution")
        for order in (["A"], ["A", "A", "B"], ["A", "B", "C"]):
            with self.subTest(order=order):
                self.reject("distribution", rows, {**options, "group_order": order})

    def test_volcano_never_replaces_zero_or_out_of_range_pvalues(self):
        for value in (0, -0.01, 1.01):
            with self.subTest(value=value):
                rows, options = self.fixture("volcano")
                rows[0]["p_value"] = value
                self.reject("volcano", rows, options)

    def test_volcano_raw_adjusted_and_threshold_must_be_explicit(self):
        for key in ("effect_label", "effect_type", "effect_null", "p_type", "p_threshold"):
            with self.subTest(key=key):
                rows, options = self.fixture("volcano")
                del options[key]
                self.reject("volcano", rows, options)

    def test_volcano_effect_null_and_scale_keep_supplied_effect_meaning(self):
        rows, options = self.fixture("volcano")
        self.reject("volcano", rows, {**options, "effect_null": 1})
        rows[0]["effect"], rows[1]["effect"] = 0.7, 1.3
        ratio_options = {**options, "effect_type": "OR", "effect_null": 1, "x_scale": "log10"}
        normalized, _ = validate_data("volcano", rows, ratio_options)
        self.assertEqual([r["effect"] for r in normalized], [0.7, 1.3])
        self.reject("volcano", rows, {**ratio_options, "effect_null": 0})
        rows[0]["effect"] = -0.5
        self.reject("volcano", rows, ratio_options)

    def test_paired_distribution_keeps_all_ids_and_observations(self):
        rows = [{"id": "P1", "group": "A", "value": 1}, {"id": "P2", "group": "A", "value": 2},
                {"id": "P1", "group": "B", "value": 3}, {"id": "P2", "group": "B", "value": 4}]
        opts = {"paired": True, "unit_definition": "Independent participant"}
        normalized, normalized_options = validate_data("distribution", rows, opts)
        self.assertEqual(len(normalized), 4)
        self.assertEqual(normalized_options["independent_ids"], 2)
        self.reject("distribution", rows[:-1], opts)
        self.reject("distribution", rows, {**opts, "paired": False})

    def test_boolean_options_cannot_be_truthy_strings_or_numbers(self):
        for kind, option in (("distribution", "paired"), ("network", "directed")):
            for value in ("false", "true", 0, 1):
                with self.subTest(kind=kind, option=option, value=value):
                    rows, options = self.fixture(kind)
                    options[option] = value
                    self.reject(kind, rows, options)

    def test_network_missing_endpoint_selfedge_and_duplicate_pair_rejected(self):
        rows, options = self.fixture("network")
        for extra in ({"source": "A", "target": "Missing", "weight": 1},
                      {"source": "A", "target": "A", "weight": 1},
                      {"source": "B", "target": "A", "weight": 1}):
            with self.subTest(extra=extra):
                self.reject("network", rows + [extra], options)

    def test_network_nodes_reject_duplicate_ids_and_nonfinite_coordinates(self):
        for text in ("id,x,y\nA,0,0\nA,1,1\n", "id,x,y\nA,0,0\nB,NaN,1\n"):
            with self.subTest(text=text):
                self.nodes.write_text(text, encoding="utf-8")
                rows, options = self.fixture("network")
                self.reject("network", rows, options)

    def test_image_plate_requires_existing_source_and_provenance(self):
        rows, options = self.fixture("image_plate")
        self.reject("image_plate", rows, {})
        rows[0]["path"] = str(self.folder / "absent.png")
        self.reject("image_plate", rows, options)

    def test_image_plate_rejects_implicit_quantization_palette_and_alpha(self):
        for mode, suffix in (("I;16", ".tiff"), ("F", ".tiff"), ("P", ".png"), ("RGBA", ".png")):
            with self.subTest(mode=mode):
                path = self.folder / ("unsupported" + suffix)
                Image.new(mode, (2, 2)).save(path)
                rows, options = self.fixture("image_plate")
                rows[0]["path"] = str(path)
                self.reject("image_plate", rows, options)


class TableContracts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="figure_studio-table-")
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "input.csv"

    def test_explicit_field_mapping_keeps_rows_and_values(self):
        self.path.write_text("first,second,id\n1,2,P1\n3,4,P2\n", encoding="utf-8")
        rows, _ = read_table(self.path, {"x": "first", "y": "second"})
        self.assertEqual(rows, [{"x": "1", "y": "2", "id": "P1"}, {"x": "3", "y": "4", "id": "P2"}])

    def test_table_rejects_ambiguous_headers_no_rows_and_excess_fields(self):
        for text in ("x,x\n1,2\n", "x,\n1,2\n", "x,y\n", "x,y\n1,2,3\n"):
            with self.subTest(text=text):
                self.path.write_text(text, encoding="utf-8")
                with self.assertRaises(ContractError):
                    read_table(self.path)

    def test_mapping_cannot_overwrite_reuse_or_invent_columns(self):
        self.path.write_text("x,a,b\n1,2,3\n", encoding="utf-8")
        for mapping in ({"x": "a"}, {"new": "absent"}, {"one": "a", "two": "a"}):
            with self.subTest(mapping=mapping):
                with self.assertRaises(ContractError):
                    read_table(self.path, mapping)


class CliContracts(unittest.TestCase):
    """Bad scientific input must fail before any rendering or output claims."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="figure_studio-cli-")
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.cli = PROJECT / "06_scripts" / "figstudio.py"

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(self.cli), *map(str, args)],
                              capture_output=True, text=True, timeout=30)

    def test_cli_mapping_and_relative_paths_keep_all_duplicate_observations(self):
        data = self.folder / "measurements.csv"
        data.write_text("measureA,measureB\n1,2\n1,2\n0,3\n", encoding="utf-8")
        spec = self.folder / "spec.json"
        spec.write_text(json.dumps({"type": "scatter", "data": data.name,
                                    "columns": {"x": "measureA", "y": "measureB"}}), encoding="utf-8")
        checked = self.folder / "checked.json"
        result = self.run_cli("validate", "--spec", spec, "--write-validated", checked)
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        summary = json.loads(result.stdout)
        self.assertEqual(summary["n_rows"], 3)
        self.assertEqual(summary["n_independent"], "not inferred from row count")
        rows = json.loads(checked.read_text())["records"]
        self.assertEqual(rows, [{"x": 1, "y": 2}, {"x": 1, "y": 2}, {"x": 0, "y": 3}])

    def test_cli_bad_numeric_input_creates_no_figure_or_success_manifest(self):
        data = self.folder / "bad.csv"
        data.write_text("x,y\n1,2\n3,NaN\n", encoding="utf-8")
        for profile in ("main", "supplementary"):
            with self.subTest(profile=profile):
                prefix = self.folder / "outputs" / profile / "bad"
                result = self.run_cli("plot", "--type", "scatter", "--data", data,
                                      "--profile", profile, "--out", prefix)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("must be finite", result.stderr)
                self.assertEqual(list(prefix.parent.glob(prefix.name + ".*")), [])

    def test_cli_negative_linear_ratio_fails_before_rendering(self):
        data = self.folder / "effects.csv"
        data.write_text("label,estimate,lower,upper\nA,1,-0.1,2\n", encoding="utf-8")
        options = self.folder / "options.json"
        options.write_text(json.dumps({"effect_type": "OR", "x_scale": "linear", "null": 1,
                                       "interval_definition": "Supplied 95% CI"}), encoding="utf-8")
        prefix = self.folder / "outputs" / "bad_ratio"
        result = self.run_cli("plot", "--type", "forest", "--data", data,
                              "--options", options, "--out", prefix)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Ratio estimates", result.stderr)
        self.assertEqual(list(prefix.parent.glob(prefix.name + ".*")), [])

    def test_cli_configuration_is_an_object_and_missing_input_never_uses_demo(self):
        invalid = self.folder / "not-an-object.json"
        invalid.write_text("[]", encoding="utf-8")
        result = self.run_cli("validate", "--spec", invalid)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("JSON object", result.stderr)
        result = self.run_cli("plot", "--type", "scatter", "--out", self.folder / "missing")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--data", result.stderr)
        self.assertEqual(list(self.folder.glob("missing.*")), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
