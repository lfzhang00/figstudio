#!/usr/bin/env python3
"""Render the three source-family/semantic variants using explicit demo specs."""
from pathlib import Path
import subprocess
ROOT = Path(__file__).resolve().parents[1]
for name in ["legacy_scatter", "atlas_forest", "volcano_hr"]:
    subprocess.run([str(ROOT / "figstudio"), "plot", "--spec",
        str(ROOT / f"05_data/examples/variants/{name}.json"), "--out",
        str(ROOT / f"07_figures/variants/{name}"), "--overwrite"], check=True)
