"""Specialized Python figures sharing the R library's style configuration."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "06_scripts" / "qa_tools"))
from audit_panel_alignment import require_matplotlib_panel_alignment


def render(request):
    s = request["style"]
    t, c, marks = s["typography"], s["colors"], s["marks"]
    for path in [Path("/System/Library/Fonts/Supplemental/Arial.ttf"), Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")]:
        if path.is_file():
            font_manager.fontManager.addfont(str(path))
    plt.rcParams.update({"font.family": [t["family"], *t["fallback"]], "font.size": t["base_pt"],
                         "text.color": c["text"], "svg.fonttype": "none", "pdf.fonttype": 42,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "figure.facecolor": c["background"], "savefig.facecolor": c["background"]})
    rows, op = request["records"], request["options"]
    width, height = request["width_mm"] / 25.4, request["height_mm"] / 25.4
    if request["type"] == "network":
        fig, ax = plt.subplots(figsize=(width, height))
        fig.subplots_adjust(left=.08, right=.92, top=.90, bottom=.12)
        nodes = {r["id"]: r for r in op["node_records"]}
        groups = list(dict.fromkeys(r.get("group", "All") for r in nodes.values()))
        if len(groups) > len(c["categorical"]) and not op.get("group_colors"):
            raise ValueError("Supply group_colors for more groups than the configured palette")
        colors = op.get("group_colors", dict(zip(groups, c["categorical"])))
        if set(colors) != set(groups):
            raise ValueError("group_colors must match every node group exactly")
        max_abs = max(abs(r["weight"]) for r in rows)
        if max_abs == 0:
            raise ValueError("All edge weights are zero; explicitly define the displayed network upstream")
        for row in rows:
            source, target = nodes[row["source"]], nodes[row["target"]]
            start, end = (source["x"], source["y"]), (target["x"], target["y"])
            color = c["positive"] if row["weight"] > 0 else c["negative"] if row["weight"] < 0 else c["neutral"]
            lw = .3 + 1.3 * abs(row["weight"]) / max_abs
            ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>" if op.get("directed", False) else "-",
                                        mutation_scale=6, shrinkA=6, shrinkB=6, color=color,
                                        linewidth=lw, alpha=.55, zorder=1,
                                        linestyle=":" if row["weight"] == 0 else "-"))
        xs, ys = [r["x"] for r in nodes.values()], [r["y"] for r in nodes.values()]
        xspan, yspan = max(xs)-min(xs), max(ys)-min(ys)
        span = max(xspan, yspan, 1)
        mx, my = (max(xs)+min(xs))/2, (max(ys)+min(ys))/2
        for node in nodes.values():
            x, y = node["x"], node["y"]
            ax.scatter(x, y, s=35, color=colors[node.get("group", "All")], edgecolors="white", linewidths=.5, zorder=3)
            dx, dy = x-mx, y-my
            norm = math.hypot(dx, dy) or 1
            ax.text(x+.07*span*dx/norm, y+.07*span*dy/norm, node.get("label", node["id"]),
                    fontsize=t["tick_pt"], ha="left" if dx >= 0 else "right", va="center")
        ax.set_xlim(mx-.75*span, mx+.75*span)
        ax.set_ylim(my-.65*span, my+.65*span)
        ax.set_aspect("equal")
        ax.axis("off")
        handles = [Line2D([], [], marker="o", linestyle="none", color=colors[g], markersize=4, label=g) for g in groups]
        handles += [Line2D([], [], color=c["positive"], lw=1, label="Positive weight"),
                    Line2D([], [], color=c["negative"], lw=1, label="Negative weight")]
        ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5, 1.12), ncol=min(4, len(handles)),
                  frameon=False, fontsize=t["legend_pt"], columnspacing=1)
    else:
        ncol = int(op.get("ncol", 2))
        if ncol < 1:
            raise ValueError("ncol must be positive")
        nrow = math.ceil(len(rows) / ncol)
        fig, axes = plt.subplots(nrow, ncol, figsize=(width, height), squeeze=False)
        fig.subplots_adjust(left=.05, right=.97, top=.90, bottom=.13, wspace=.20, hspace=.30)
        for index, ax in enumerate(axes.flat):
            if index >= len(rows):
                fig.delaxes(ax)
                continue
            row = rows[index]
            with Image.open(row["path"]) as image:
                if image.mode not in {"L", "RGB"}:
                    raise ValueError("Only display-ready 8-bit RGB/L images are accepted; alpha/high-bit-depth preparation must be explicit upstream")
                image = image.convert("RGB")
                ratio = image.width / image.height
                if ratio >= 1:
                    x0, x1, y0, y1 = 0, 1, (1-1/ratio)/2, (1+1/ratio)/2
                else:
                    x0, x1, y0, y1 = (1-ratio)/2, (1+ratio)/2, 0, 1
                ax.imshow(image, extent=(x0, x1, y0, y1), origin="upper", interpolation="nearest")
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.set_aspect("equal", adjustable="box")
            ax.axis("off")
            letter = chr(97+index) if index < 26 else str(index+1)
            if s["layout"].get("panel_labels") == "uppercase":
                letter = letter.upper()
            ax.text(-.02, 1.04, letter, transform=ax.transAxes, fontweight="bold", fontsize=t["panel_pt"])
            ax.text(.5, -.07, row["label"], transform=ax.transAxes, ha="center", fontsize=t["axis_pt"])
    if op.get("title"):
        fig.suptitle(op["title"], fontsize=t["title_pt"], fontweight="bold", y=.99)
    caption = op.get("caption", "Synthetic data | style demonstration" if op.get("demo") else "")
    if caption:
        fig.text(.05, .025, caption, fontsize=t["caption_pt"], color=c["muted"])
    prefix = Path(request["out"])
    prefix.parent.mkdir(parents=True, exist_ok=True)
    require_matplotlib_panel_alignment(fig, json_out=f"{prefix}.alignment.json",
        overlay_svg=f"{prefix}.alignment.svg", tolerance_pt=1.5, strict=True)
    for ext in ("pdf", "svg", "png"):
        fig.savefig(f"{prefix}.{ext}", dpi=s["export"]["dpi"])
    plt.close(fig)
    metadata = request["metadata"] | {"backend": "python", "matplotlib": matplotlib.__version__,
        "profile": request["profile"], "font": t["family"], "style_version": s["version"],
        "dimensions_mm": [request["width_mm"], request["height_mm"]]}
    if request["type"] == "network":
        metadata["edge_encoding"] = "Width = 0.3 + 1.3*abs(weight)/max(abs(weight)); zero edges dotted; sign colour, not causality"
    else:
        metadata["image_processing"] = "Aspect-preserving display with padding; no crop, colour/contrast adjustment or scientific reconstruction"
    Path(f"{prefix}.manifest.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    render(json.loads(Path(sys.argv[1]).read_text()))
