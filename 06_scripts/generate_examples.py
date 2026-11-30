#!/usr/bin/env python3
"""Deterministic synthetic plotting fixtures."""
from pathlib import Path
import csv
import json
import math

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "05_data" / "examples"
SEED = 20261128


def save(name, rows, options, **kwargs):
    path = OUT / f"{name}.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    options = options | {"demo": True}
    spec = {"type": name, "data": path.name, "profile": "main", "options": options,
            "metadata": {"data_kind": "synthetic", "seed": SEED,
                         "scope": "Synthetic plotting demonstration; not study results"}} | kwargs
    (OUT / f"{name}.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n")
    supplementary = spec | {"profile": "supplementary"}
    (OUT / f"{name}.supplementary.json").write_text(json.dumps(supplementary, indent=2, ensure_ascii=False) + "\n")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    forest = []
    for i, (label, e) in enumerate(zip(["Outcome A", "Outcome B", "Outcome C", "Outcome D", "Outcome E", "Outcome F"], [.78, .91, 1.18, 1.04, .85, 1.32])):
        forest.append({"label": label, "estimate": e, "lower": round(e*.84, 3), "upper": round(e*1.19, 3),
                       "group": "Model A" if i % 2 == 0 else "Model B"})
    save("forest", forest, {"effect_type": "HR", "x_scale": "log10", "null": 1,
         "interval_definition": "Synthetic illustrative 95% interval; no model was fitted", "x_label": "Hazard ratio"}, family="clinical_blue")
    scatter = []
    for i in range(160):
        x = rng.normal()
        scatter.append({"id": f"Demo-{i+1:03d}", "x": round(float(x), 5),
                        "y": round(float(.45*x + rng.normal(scale=.8)), 5), "group": "Group A" if i < 80 else "Group B"})
    save("scatter", scatter, {"x_label": "Measurement A (a.u.)", "y_label": "Measurement B (a.u.)"}, metadata={"data_kind": "synthetic", "seed": SEED, "n_independent": 160, "unit_definition": "160 generated independent IDs, no human samples"})
    heat = [{"row": f"Program {i+1}", "column": f"Region {j+1}", "value": round(float(np.sin((i+1)*(j+1)*.42)), 3)} for i in range(6) for j in range(5)]
    save("heatmap", heat, {"value_label": "Synthetic score", "center": 0, "missing_policy": "error"})
    volcano = []
    for i in range(220):
        e = float(rng.normal(scale=.65))
        score = .5 + abs(e)*2.5 + float(rng.uniform(0, 1))
        volcano.append({"label": f"Feature-{i+1:03d}", "effect": round(e, 5), "p_value": 10**(-score)})
    labels = [r["label"] for r in sorted(volcano, key=lambda r:r["p_value"])[:4]]
    save("volcano", volcano, {"effect_label": "Synthetic beta", "effect_type": "beta", "effect_null": 0,
         "p_type": "adjusted", "p_threshold": .01, "label_values": labels}, width_mm=108, height_mm=83)
    curves = []
    for g, shift in [("Group A", 0), ("Group B", .4)]:
        for x in np.linspace(0, 10, 31):
            estimate = math.sin(float(x)*.5)*.35 + shift
            curves.append({"x": round(float(x), 4), "estimate": estimate, "lower": estimate-.12, "upper": estimate+.12, "group": g})
    save("trajectory", curves, {"interval_definition": "Synthetic illustrative band, not estimated from observations",
         "x_label": "Measurement axis (a.u.)", "y_label": "Precomputed estimate"})
    roc = []
    for model, power in [("Model A", .35), ("Model B", .55)]:
        for fpr in np.linspace(0, 1, 41):
            roc.append({"model": model, "fpr": float(fpr), "tpr": float(fpr**power)})
    save("roc", roc, {"coordinate_origin": "Generated analytic display curves; no classifier trained"})
    distribution = [{"id": f"Unit-{i+1:03d}", "group": "Group A" if i < 30 else "Group B",
                     "value": round(float(rng.normal(loc=0 if i < 30 else .55, scale=.65)), 4)} for i in range(60)]
    save("distribution", distribution, {"paired": False, "unit_definition": "Generated independent synthetic units",
         "y_label": "Measurement (a.u.)"})
    save("lollipop", [{"label": f"Program {i+1}", "value": round(.45+.1*i, 3), "group": "Category A" if i<3 else "Category B"} for i in range(6)],
         {"x_label": "Supplied score (a.u.)"})
    save("bar_interval", [{"label": l, "estimate": e, "lower": e-.12, "upper": e+.12,
                            "group": "Category A" if i<2 else "Category B"} for i,(l,e) in enumerate(zip(["A","B","C","D"],[.6,.8,.5,.95]))],
         {"center_definition": "Synthetic precomputed mean", "interval_definition": "Synthetic illustrative interval", "y_label": "Precomputed mean (a.u.)"})
    nodes = [{"id": f"N{i+1}", "label": f"Node {i+1}", "x": math.cos(i*math.tau/8), "y": math.sin(i*math.tau/8),
              "group": "Module A" if i<4 else "Module B"} for i in range(8)]
    with (OUT/"nodes.csv").open("w", newline="") as f:
        writer=csv.DictWriter(f, fieldnames=list(nodes[0]));writer.writeheader();writer.writerows(nodes)
    edges = [{"source": f"N{i+1}", "target": f"N{(i+1)%8+1}", "weight": (.35+.08*i) * (-1 if i%3==0 else 1)} for i in range(8)]
    edges += [{"source": "N1", "target": "N5", "weight": .3}, {"source": "N3", "target": "N7", "weight": -.6}]
    save("network", edges, {"nodes": "nodes.csv", "directed": False,
          "coordinate_semantics": "Synthetic circle layout, not brain coordinates"}, width_mm=116, height_mm=100)
    images = OUT/"images"; images.mkdir(exist_ok=True)
    yy,xx=np.mgrid[-1:1:180j,-1:1:240j]
    for name, arr in [("calibration_a",np.exp(-4*(xx**2+yy**2))), ("calibration_b",(np.sin(xx*9)*np.cos(yy*8)+1)/2)]:
        rgb=np.stack([arr,arr,arr],axis=-1)
        Image.fromarray(np.round(rgb*255).astype(np.uint8)).save(images/f"{name}.png")
    save("image_plate", [{"label": "Calibration pattern A", "path": "images/calibration_a.png"},
                         {"label": "Calibration pattern B", "path": "images/calibration_b.png"}],
         {"ncol": 2, "image_provenance": "Mathematical calibration patterns generated by this script; no biological specimens"},
         width_mm=160, height_mm=90)
    composition = {"profile": "main", "ncol": 2, "width_mm": 183, "height_mm": 158,
                   "panels": [{"spec": f"{x}.json"} for x in ["forest","scatter","trajectory","lollipop"]],
                   "metadata": {"data_kind": "synthetic", "seed": SEED, "scope": "Template gallery composition; panels do not constitute a study evidence chain"}}
    (OUT/"composition.json").write_text(json.dumps(composition, indent=2)+"\n")
    panels = []
    for index in range(6):
        name = f"supplementary_outcome_{index+1:02d}"
        data = [{**r, "estimate": r["estimate"] + index*.08, "lower": r["lower"] + index*.08,
                 "upper": r["upper"] + index*.08} for r in curves]
        with (OUT/f"{name}.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]));writer.writeheader();writer.writerows(data)
        spec = {"type": "trajectory", "data": f"{name}.csv", "profile": "supplementary",
                "options": {"title": f"Outcome {chr(65+index)}", "x_label": "Axis (a.u.)", "y_label": "Estimate",
                            "interval_definition": "Synthetic illustrative band", "demo": True},
                "metadata": {"data_kind": "synthetic", "seed": SEED}}
        (OUT/f"{name}.json").write_text(json.dumps(spec,indent=2)+"\n")
        panels.append({"spec": f"{name}.json"})
    supplementary = {"profile": "supplementary", "ncol": 3, "guides": "collect", "width_mm": 183, "height_mm": 143,
                     "panels": panels, "metadata": {"data_kind": "synthetic", "seed": SEED,
                     "scope": "Six synthetic outcomes; shared group semantics justify a collected legend"}}
    (OUT/"supplementary_grid.json").write_text(json.dumps(supplementary,indent=2)+"\n")
    variants = OUT / "variants"
    variants.mkdir(exist_ok=True)
    for name, base, family in [("legacy_scatter", "scatter", "legacy_dense_dark"),
                               ("atlas_forest", "forest", "atlas")]:
        spec = json.loads((OUT / f"{base}.json").read_text())
        spec.update(data=f"../{base}.csv", family=family)
        (variants / f"{name}.json").write_text(json.dumps(spec, indent=2)+"\n")
    spec = json.loads((OUT / "volcano.json").read_text())
    spec.update(data="volcano_hr.csv", family="effect_blue_red")
    spec["options"].update(effect_type="HR", effect_null=1,
                           effect_label="Synthetic hazard ratio", x_scale="log10")
    ratio_rows = [{**row, "effect": math.exp(row["effect"])} for row in volcano]
    with (variants / "volcano_hr.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(ratio_rows[0]))
        writer.writeheader(); writer.writerows(ratio_rows)
    (variants / "volcano_hr.json").write_text(json.dumps(spec, indent=2)+"\n")
    (OUT/"README.md").write_text("# 合成示例\n\n全部数据由generate_examples.py以固定种子20261128生成，仅用于风格与工程演示，不来自论文、患者或实验；区间与P为演示值，未拟合模型。image_plate使用数学灰度校准图，不是生物图像。JSON同时给出必填语义和输入合同。运行demo会重建这些受脚本管理的示例文件；真实输入请放在自己的目录。\n",encoding="utf-8")
    print(f"Created 11 deterministic synthetic data contracts in {OUT}")


if __name__ == "__main__":
    main()
