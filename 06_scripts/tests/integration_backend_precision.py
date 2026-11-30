"""Exercise the real CLI and observe R input plus built point geometry.

An isolated R startup hook wraps .studio_build after the production library is
sourced. It records exactly what the real render.R passes into .studio_build and
what ggplot_build produces. The original builder executes unchanged and no
production files are modified. This is an explicit integration script, separate
from the fast unittest suite.
"""
from pathlib import Path
import csv
import json
import math
import os
import subprocess
import sys

PROJECT = Path(__file__).resolve().parents[2]
CLI = PROJECT / "06_scripts" / "figstudio.py"
HERE = PROJECT / "11_temp" / "r_direct_validation"
EFFECT_A = 0.12345678912345678
EFFECT_B = -0.9876543219876543
P_C = 1.2345678912345678e-6
P_THRESHOLD = 1.2345678912345678e-7

PROFILE = r'''
.studio_precision_capture <- new.env(parent = emptyenv())
.studio_precision_capture$entries <- list()
.studio_numeric_tokens <- function(data) {
  numeric <- vapply(data, is.numeric, logical(1))
  data[numeric] <- lapply(data[numeric], function(x) formatC(x, digits = 17, format = "g"))
  data
}
source <- function(file, local = FALSE, ...) {
  if (isTRUE(local)) local <- parent.frame()
  answer <- base::source(file, local = local, ...)
  if (identical(basename(file), "figstudio.R")) {
    original <- get(".studio_build", envir = .GlobalEnv)
    wrapped <- function(type, data, options, style) {
      plot <- original(type, data, options, style)
      built <- ggplot2::ggplot_build(plot)
      point_layers <- which(vapply(plot$layers, function(layer) inherits(layer$geom, "GeomPoint"), logical(1)))
      points <- unname(lapply(point_layers, function(i) built$data[[i]][, c("x", "y"), drop = FALSE]))
      hline_layers <- which(vapply(plot$layers, function(layer) inherits(layer$geom, "GeomHline"), logical(1)))
      hlines <- unname(lapply(hline_layers, function(i) built$data[[i]]$yintercept))
      .studio_precision_capture$entries[[length(.studio_precision_capture$entries) + 1]] <-
        list(type = type, records = data, options = options, points = points, hlines = hlines,
             numeric_tokens = list(records = .studio_numeric_tokens(data), points = lapply(points, .studio_numeric_tokens),
                                   p_threshold = formatC(options$p_threshold, digits = 17, format = "g")))
      jsonlite::write_json(.studio_precision_capture$entries, Sys.getenv("FIGSTUDIO_PRECISION_CAPTURE"),
                           auto_unbox = TRUE, pretty = TRUE, digits = NA, dataframe = "rows")
      plot
    }
    assign(".studio_build", wrapped, envir = .GlobalEnv)
  }
  answer
}
'''


def near(actual, expected, rel=1e-13, abs_tol=1e-13):
    assert math.isfinite(actual), (actual, expected)
    assert math.isclose(actual, expected, rel_tol=rel, abs_tol=abs_tol), (actual, expected)


def verify_capture(path):
    captures = json.loads(path.read_text())
    volcano = [x for x in captures if x["type"] == "volcano"]
    assert volcano, captures
    for entry in volcano:
        rows = entry["records"]
        near(rows[0]["p_value"], 1e-40, abs_tol=0)
        near(rows[0]["effect"], EFFECT_A)
        near(rows[1]["effect"], EFFECT_B)
        near(rows[2]["p_value"], P_C, abs_tol=0)
        point_rows = entry["points"][0]
        near(point_rows[0]["x"], EFFECT_A)
        near(point_rows[0]["y"], 40)
        near(point_rows[2]["y"], -math.log10(P_C))
        near(entry["options"]["p_threshold"], P_THRESHOLD, abs_tol=0)
        precise = entry["numeric_tokens"]
        assert float(precise["records"][0]["effect"]) == EFFECT_A
        assert float(precise["records"][1]["effect"]) == EFFECT_B
        assert float(precise["records"][2]["p_value"]) == P_C
        assert float(precise["records"][0]["p_value"]) == 1e-40
        assert float(precise["points"][0][0]["x"]) == EFFECT_A
        near(float(precise["p_threshold"]), P_THRESHOLD, abs_tol=0)
        hline = entry["hlines"][0]
        near(hline[0] if isinstance(hline, list) else hline, -math.log10(P_THRESHOLD))
    return {"captured_builds": len(captures), "volcano_builds": len(volcano),
            "p_min": volcano[0]["records"][0]["p_value"],
            "effect": float(volcano[0]["numeric_tokens"]["points"][0][0]["x"]),
            "effect_and_p_data_exact_as_double": True,
            "threshold_relative_error": abs(float(volcano[0]["numeric_tokens"]["p_threshold"]) - P_THRESHOLD) / P_THRESHOLD,
            "point_y": volcano[0]["points"][0][0]["y"], "status": "PASS"}


def main():
    folder = HERE / "precision"
    folder.mkdir(exist_ok=True, parents=True)
    hook = folder / "precision.Rprofile"
    hook.write_text(PROFILE)
    data = folder / "volcano.csv"
    with data.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["label", "effect", "p_value"])
        writer.writerows([("A", EFFECT_A, 1e-40),
                          ("B", EFFECT_B, .9876543210987),
                          ("C", .3141592653589, P_C)])
    options = {"effect_label": "Supplied coefficient", "effect_type": "beta", "effect_null": 0,
               "p_type": "adjusted", "p_threshold": P_THRESHOLD, "demo": True}
    direct_input = folder / "r_direct_input.json"
    direct_input.write_text(json.dumps([{"label": "A", "effect": EFFECT_A, "p_value": 1e-40},
                                        {"label": "B", "effect": EFFECT_B, "p_value": .9876543210987},
                                        {"label": "C", "effect": .3141592653589, "p_value": P_C}]))
    spec = {"type": "volcano", "data": data.name, "options": options, "profile": "main"}
    spec_path = folder / "volcano.json"
    spec_path.write_text(json.dumps(spec))
    compose_path = folder / "composition.json"
    compose_path.write_text(json.dumps({"profile": "main", "ncol": 2,
                                       "width_mm": 183, "height_mm": 80,
                                       "panels": [{"spec": spec_path.name}, {"spec": spec_path.name}]}))
    env = os.environ | {"R_PROFILE_USER": str(hook)}
    results = {}
    for name, command in (("cli_single", ["plot", "--spec", str(spec_path)]),
                          ("cli_composition", ["compose", "--spec", str(compose_path)])):
        capture = folder / f"{name}.backend-input.json"
        run = subprocess.run([sys.executable, str(CLI), *command, "--out", str(folder / name), "--overwrite"],
                             cwd="/tmp", env=env | {"FIGSTUDIO_PRECISION_CAPTURE": str(capture)},
                             text=True, capture_output=True)
        (folder / f"{name}.log").write_text(run.stdout + run.stderr)
        assert run.returncode == 0, run.stdout + run.stderr
        results[name] = verify_capture(capture)
    direct = folder / "direct_precision.R"
    direct.write_text("Sys.setenv(FIGSTUDIO_ROOT = " + json.dumps(str(PROJECT)) + ")\n" +
                     "source(file.path(Sys.getenv('FIGSTUDIO_ROOT'), '06_scripts', 'R', 'figstudio.R'))\n" +
                     "d <- .studio_records_frame(jsonlite::read_json(" + json.dumps(str(direct_input)) + "))\n" +
                     "options <- jsonlite::read_json(" + json.dumps(str(spec_path)) + ")$options\n" +
                     "p <- studio_plot('volcano', d, options = options)\n" +
                     "probe <- data.frame(value = c(0.12345678912345678, 1.2345678912345678e-40, 2^53 + 2, -1e-300))\n" +
                     ".studio_write_csv(probe, " + json.dumps(str(folder / "csv17_probe.csv")) + ")\n" +
                     "jsonlite::write_json(as.list(sprintf('%a', probe$value)), " +
                     json.dumps(str(folder / "csv17_original_hex.json")) + ", auto_unbox = TRUE)\n")
    capture = folder / "r_direct.backend-input.json"
    import importlib.util
    spec = importlib.util.spec_from_file_location("figure_studio_cli", CLI)
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    runtime = cli.runtime("Rscript")
    run = subprocess.run([runtime, str(direct)], cwd="/tmp",
                         env=env | {"FIGSTUDIO_PRECISION_CAPTURE": str(capture)}, text=True, capture_output=True)
    (folder / "r_direct.log").write_text(run.stdout + run.stderr)
    assert run.returncode == 0, run.stdout + run.stderr
    results["r_direct"] = verify_capture(capture)
    csv_probe = [float(row["value"]) for row in csv.DictReader((folder / "csv17_probe.csv").open())]
    original_hex = json.loads((folder / "csv17_original_hex.json").read_text())
    assert csv_probe == [float.fromhex(value) for value in original_hex]
    results["csv17_roundtrip"] = {"status": "PASS", "exact_as_double": True, "n_values": len(csv_probe)}
    (folder / "precision_results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
