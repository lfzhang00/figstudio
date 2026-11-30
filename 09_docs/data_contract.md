# 数据合同

CSV/TSV列名可用columns映射。逐行校验，不静默删行；数值须有限；所有统计量由输入提供。

| 图型 | 后端 | 必填列 | 必要选项／语义 |
| --- | --- | --- | --- |
| forest | r | label, estimate, lower, upper | effect_type、x_scale、null、interval_definition；ratio参考1，加性参考0 |
| scatter | r | x, y | 可选group与轴标签；不自动拟合 |
| heatmap | r | row, column, value | value_label；默认完整矩阵，missing_policy=show才显示未给cell；不聚类／缩放 |
| volcano | r | label, effect, p_value | effect_label、effect_type、effect_null、p_type(raw/adjusted)、p_threshold；0<P≤1 |
| trajectory | r | x, estimate, lower, upper, group | interval_definition；组内x非递减，组+x唯一；不把状态轴推断为时间 |
| roc | r | model, fpr, tpr | 组内fpr/tpr非递减且[0,1]；重复fpr允许；不补端点／AUC |
| distribution | r | id, group, value | unit_definition；paired是真布尔；配对完整；所有输入点保留；独立单位需核实 |
| lollipop | r | label, value | 标签唯一，value有限；零基线只作编码，不代表统计零效应 |
| bar_interval | r | label, estimate, lower, upper | center_definition、interval_definition；区间包含estimate；非自动统计 |
| network | python | source, target, weight | nodes文件(id,x,y)、directed布尔；用户坐标和来源；不虚构脑区映射 |
| image_plate | python | label, path | image_provenance；仅8-bit RGB/L；源路径存在且记录hash |

group_order必须恰含全部分组。重复观测仅在图型允许时保留；重复矩阵键、重复效应标签、反向重复无向边等拒绝。上下界需满足lower≤estimate≤upper。

options只使用示例与实现支持的键；未实现的新选项需要代码适配，不能假定写进JSON即生效。图的行数不是独立样本量。

输入的统计正确性、分组意义、单位与来源真实性仍由使用者核实；合同通过表示结构与必要语义可绘制，不代表模型或结论有效。
