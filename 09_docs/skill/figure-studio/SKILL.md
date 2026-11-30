---
name: figure-studio
description: 用本地 Research Figure Studio 的 YAML 与 R/Python 模板绘制科研图片，正文 main 与补充 supplementary 分开。用于调用该工程或复用其图形规则；不用于一般文献检索或论文结果数值复现。
---

解析本 SKILL.md 的真实路径（含符号链接），从 `09_docs/skill/figure-studio` 向上定位含 `figstudio`、`README.md` 和 `10_resources/styles` 的工程根。若 skill 被独立复制，可先检查当前工作目录或 `FIGSTUDIO_ROOT` 指定工程；找不到时报告具体缺口，不新建空工程冒充已安装。

先读 README.md、09_docs/calling_guide.md 和所需图型数据合同；`./figstudio list` 列出当前支持。R 为主，network/image_plate 使用 Python；共享 YAML，同一张最终图在一个后端完成，不安装重复环境。

- 明确 main 或 supplementary，按科学编码选 atlas、clinical_blue、effect_blue_red 或 legacy_dense_dark。主补基础字号相同，列数和画幅是工程预设。
- 科学内容来自用户数据。缺独立单位、效应标度、区间/P 定义时只问影响判断的缺口；不复制参考图结果，不补拟合、CI、P 或 AUC，不静默删行。
- 合成示例在 05_data/examples。真实规格移除 options.demo、synthetic 与示例 seed；未知独立 n 保留 null，不以行数代替。
- JSON 数据路径相对规格，CLI --data 路径相对 cwd。先 validate，再 plot/compose；用新前缀，保留输入副本、manifest 与 QA。
- 读取实际最终 PDF 并处理 FAIL；REVIEW_REQUIRED 仍须审读。多面板按最终尺寸检查对齐，旧示例通过不能代替新数据验收。

```sh
./figstudio doctor
./figstudio validate --spec 05_data/examples/forest.json
./figstudio plot --spec 05_data/examples/forest.json --out 07_figures/new_demo/forest
./figstudio compose --spec 05_data/examples/supplementary_grid.json --out 07_figures/new_demo/supplementary
```

R：source `06_scripts/R/figstudio.R`，使用 studio_plot/studio_save/studio_compose。新图型读取共享 YAML 后增加明确的数据合同。更多提示词见 09_docs/prompts/drawing_prompts.md。
