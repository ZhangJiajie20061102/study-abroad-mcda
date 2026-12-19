# 数据说明（重要）

`projects.csv` 是**结构示例数据（占位）**，用于跑通模型与看板流程。字段结构、口径定义是真实的，
但具体数值为演示值——**投递作品集前必须替换为你实际采集的公开数据**。

- 数据来源应写：QS 官网、各校官网 tuition / admission page，并标注抓取日期。
- 12 个字段见 `schema.sql` 与 README「字段字典」。
- 学费口径：`tuition_basis = per_year` 时全程学费 = `tuition × duration`；
  `= total` 时直接取 `tuition`。全程总成本再加 `living_cost × duration`。
- `admit_prob` 为申请概率估计值（0–1），需用往年录取数据或合理假设支撑，并在 README 说明来源。

替换数据后，重新运行看板即可。地缘口径切换（长三角 / 大湾区）的排名反转效果依赖真实数据，
若反转不明显属正常现象，据实写结论即可，不要为凑结论改数据。
