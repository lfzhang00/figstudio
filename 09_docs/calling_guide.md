# 调用手册

## 真实数据最小规格

准备 CSV：

```csv
label,estimate,lower,upper,group
Outcome A,0.84,0.71,0.99,Model A
Outcome B,1.12,0.95,1.31,Model A
```

新建 JSON，数据路径相对于该 JSON；CLI `--data` 路径相对于调用时工作目录：

```json
{
  "type": "forest",
  "data": "my_results.csv",
  "profile": "main",
  "family": "clinical_blue",
  "width_mm": 90,
  "height_mm": 76,
  "options": {
    "effect_type": "HR",
    "x_scale": "log10",
    "null": 1,
    "interval_definition": "95% confidence intervals from the supplied Cox model",
    "x_label": "Hazard ratio"
  },
  "metadata": {
    "data_kind": "user_supplied_unverified",
    "unit_definition": "Replace with the real independent unit",
    "n_independent": null
  }
}
```

示例数据只是说明输入结构；不能当作真实研究结果。CI 定义须按实际模型修改。未知独立 n 保留 null，不用结果行数代替。

```sh
./figstudio validate --spec my_figure.json
./figstudio plot --spec my_figure.json --out 07_figures/my_study/figure1
```

不必改原列名，可在 JSON 设置 `"columns": {"estimate":"HR", "lower":"CI_low", "upper":"CI_high", "label":"outcome"}`，键为标准角色，值为真实列名。映射不能覆盖已有同名列或把一列用于多个角色。

## 正文与补充

`--profile main` 或 `--profile supplementary` 覆盖单图配置。profile 决定来源规则与布局预设，不改变输入统计。组合 JSON 的 `panels` 列出各面板规格路径，`ncol`、`width_mm`、`height_mm` 决定排版；整张组合统一使用组合指定的 family。`guides:"collect"` 只适合各面板共享分组意义、标签和配色的情况。

工程示例主图为四种图型的版式演示，各面板并不构成研究证据链。补图为六个合成终点，分别使用自身 y 轴范围，不能据其高度作跨终点效应比较。要比较绝对量，须在 R 图对象中显式统一坐标范围，并重新检查裁切。

## R 直接调用

```r
source("./06_scripts/R/figstudio.R")
d <- read.csv("my_results.csv", check.names = FALSE)
p <- studio_plot("forest", d, profile = "main", family = "clinical_blue",
  options = list(effect_type = "HR", x_scale = "log10", null = 1,
    interval_definition = "95% CI from the supplied model", x_label = "Hazard ratio"))
studio_save(p, "my_output/figure1", width_mm = 90, height_mm = 76)
```

`studio_plot` 与 CLI 使用同一数据合同。`studio_save` 自动继承 studio_plot 的 style 与来源；普通 ggplot 必须显式传 `source_data` 和真实 metadata，多面板传完整 `panel_sources`。R 文件可由其他工作目录 source。

`p +` 可继续添加领域特有注释；新增内容可能影响视觉与统计语义，保存后需重审。`studio_compose(list(p1,p2), ncol=2, profile="main")` 返回 patchwork 对象；同一配置统一其主题，不能假定保留每张子图不同的 family。

## Python 专门图型

`network` 需要边表 source/target/weight 和节点表 id/x/y；在 options.nodes 指定节点文件。位置必须由用户提供，坐标不是脑区定位证据。`directed` 必须是真布尔值；无向边重复与自环默认拒绝。

`image_plate` 需要 label/path 和 options.image_provenance。只接受已准备好的 8-bit RGB 或 L 图；高位深、alpha 和调色板图必须先由用户明确处理，避免静默丢失信息。仅按比例排版，不做科学图像重建、重着色或对比度调整。

## 输出与复核

每个前缀输出 PDF/SVG/PNG、manifest、resolved-style、输入副本及 QA JSON。网络节点记录保存在 manifest，图像路径与 SHA256 记录在来源中；分享或长期归档时另保留原始节点／图像文件。组合有 `.sources/panel-xx.csv` 与 `.panel-sources.json`。

FAIL 阻止交付；REVIEW_REQUIRED 保留警告并要求人工式视觉检查。本版示例已做实际图形审读，记录见工程验证报告；新数据、长标签、更多分组或新画幅不能沿用旧示例的视觉通过结论。

## 常见错误

- 找不到 R：运行 doctor 或设置 FIGSTUDIO_RSCRIPT；不要为此另装整套环境。
- 数值缺失／非有限：先核实上游数据，不让绘图函数静默删行。
- P=0：明确处理数值下溢；不自动替换为任意小数。
- log 轴含零／负数：确认效应和轴含义。线性 ratio 轴允许零边界；log 轴要求严格正值。
- 输出已存在：换前缀，或在确认目标后显式 --overwrite。
- 很长的标签：增加宽／高或改变布局；不要仅缩小到不可读字号。
- 提示词只给“画类似图”：先识别数据合同和主／补用途；缺少推断量不能从参考图抄数。

后端采用双精度数值；标识符请保持字符串。数据源导入软件本身的数值解析精度仍需核实。
