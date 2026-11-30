# Research Figure Studio

先读 README.md、00_overview/index.html 与所需图型的数据合同。

- 默认 R；显式坐标网络与原始显示图像面板使用 Python。共享配置位于 10_resources/styles。
- main 与 supplementary 独立 profile；extended_data 需明确选择适用 profile。
- 只绘制用户输入，不补拟合、P/CI/AUC、样本量或静默删行。合成示例与真实结果保持区分。
- 使用 figstudio CLI 与 studio_* R 接口。既定模板直接处理；出现新科研推断时再采用适用科研审查流程。
- 修改风格配置时保持颜色语义、坐标标度与数据合同一致，并检查最终尺寸下的可读性。
- 新输出用独立前缀，显式 --overwrite 才覆盖。最终 PDF 检查字形、碰撞、面板对齐并目视审读；保留自动警告与人工结论的区别。
- 所有目录和文件名使用英文；中文 README、使用文档与界面可以保留。00_overview 只留 index.html；12_share 只留一个当前分享 HTML。
