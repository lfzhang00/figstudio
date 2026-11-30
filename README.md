# Research Figure Studio

R 为主、Python 补充的科研绘图工程。正文 `main` 与补充 `supplementary` 分别配置，导出 PDF、可编辑 SVG、PNG、数据副本、参数及 QA 记录。

打开[总览](00_overview/index.html)、[使用说明](01_usage/index.html)或[模板画廊](04_templates/index.html)。

## 快速开始

需要 Python 3.11、R 4.4 或兼容版本。Python 依赖见 [requirements.txt](requirements.txt)，R 包见 [r_packages.txt](09_docs/r_packages.txt)，已验证版本见[环境记录](09_docs/environment_versions.json)。工程不会自动安装或升级依赖。

启动器优先使用 `FIGSTUDIO_PYTHON`，其次发现现有 `~/miniconda3/envs/py3.11`，最后使用 PATH 中的 Python。R 优先使用 `FIGSTUDIO_RSCRIPT`，再读取本机配置、PATH 或现有 R4.4 环境。可将 [runtime.example.json](09_docs/runtime.example.json)复制为同目录 `runtime.local.json` 并填写本机路径；该配置已被 Git 忽略。

```sh
./figstudio doctor
./figstudio list
./figstudio validate --spec 05_data/examples/forest.json
./figstudio plot --spec 05_data/examples/forest.json --out 07_figures/my_demo/forest
./figstudio compose --spec 05_data/examples/supplementary_grid.json --out 07_figures/my_demo/supplementary
```

这些规格均为**合成演示**。真实绘图应新建 JSON，指定真实 CSV/TSV，移除 `options.demo`、示例 seed 与 synthetic 元数据，并补充独立单位、区间与 P 的定义。参见[调用手册](09_docs/calling_guide.md)和[数据合同](09_docs/data_contract.md)。同名前缀默认拒绝覆盖。

## 图型与风格

R：森林、散点、热图、火山、预计算曲线与区间、ROC 坐标、箱线与全部点、棒棒糖、预计算柱形与区间；支持 patchwork 多面板。

Python：给定节点坐标的网络图、原始显示图像面板。同一张最终图在一个后端中完成。

正文与补图使用独立 YAML profile，共享 `atlas`、`clinical_blue`、`effect_blue_red`、`legacy_dense_dark` 四个分支。主补基础字号相同；列数、画幅、线宽和透明度均为可修改工程值。

## 未来通过 Codex 调用

通过 `$figure-studio` 调用。其他电脑可将 [skill 目录](09_docs/skill/figure-studio)安装或链接到自己的 Codex skills 目录，并保持能够定位本工程。

> 用 `$figure-studio` 绘制这份数据。用途：正文主图 / 补充图；输入文件：……；图型：……；分组颜色意义：……；独立单位、n、区间/P 定义：……；输出到：……。保留输入数据与统计语义，导出 PDF/SVG/PNG、参数和 QA 记录。

```r
source("06_scripts/R/figstudio.R")
# studio_plot()、studio_save()、studio_compose()、studio_style()、studio_theme()
```

## 验证

27 套合成示例保留 PDF/SVG/PNG、输入副本及参数。自动 QA 为 6 PASS、21 REVIEW_REQUIRED、0 FAIL；最终 PDF 的人工审读记录见 [final_qa.json](09_docs/final_qa.json)。自动警告仍保留，新数据或尺寸须重新审图。

```sh
python -m unittest discover -s 06_scripts/tests -v
python 06_scripts/tests/integration_backend_precision.py
python 06_scripts/build_docs.py
python 06_scripts/verify_delivery.py
```

`verify_delivery.py` 检查图形文件、输入行数、页面链接和分享文件资源。浏览器离线渲染未验证。

## 目录

| 目录 | 内容 |
| --- | --- |
| `00_overview` | 唯一总览入口 |
| `01_usage` | 输入准备、命令与输出说明 |
| `02_main_style` / `03_supplementary_style` | 正文与补充图规则 |
| `04_templates` | 11 图型画廊 |
| `05_data` | 合成示例与本地输入；raw 默认不提交 |
| `06_scripts` | CLI、R/Python 实现、QA 与测试 |
| `07_figures` | 图形、输入副本与参数记录 |
| `09_docs` | 数据合同、使用手册、提示词及 skill |
| `10_resources/styles` | YAML 与 JSON schema |
| `11_temp` | 可重建临时文件，Git 忽略 |
| `12_share` | 单文件阅读摘要 |

工程不自动拟合、检验、补 P/CI/AUC、聚类、标准化或删行。分布图只做描述性汇总并展示全部点。专门脑表面、Manhattan/QQ、UpSet/Venn、UMAP 编码与生存风险表尚需专门模板。
