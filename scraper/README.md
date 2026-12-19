# 数据采集流程（半自动 + 全程溯源）

> 照着 `SOURCES.md` 的采集清单填 `manual/overrides.csv`，13 个项目的入口、状态、字段口径都在里面。

## 为什么不是"一键抓全"

实测发现 12 个字段无法全部可靠自动抓取，硬做只会编造数字：

| 字段 | 现实约束 | 策略 |
|---|---|---|
| qs_rank | QS 官网对脚本返回 403，排名 JS 渲染 | 人工抄录并注明年份 |
| tuition / tuition_basis | 藏在 Fees 子页/项目页，口径需人判断 | 人工核对 |
| duration / ielts | 部分官网页面静态可见 | 脚本抓候选 + 人工复核 |
| gpa | 表述多样（百分制/分档） | 人工判定 |
| admit_prob | **无任何公开权威来源** | 人工估计并写明依据 |
| living_cost | 估算口径 | 人工按城市填写 |

本流程的原则：**能抓的真抓，抓不到的生成带权威链接的待核实清单，绝不填假值，每个数值都留出处。**

## 工作流

```bash
# 1. 抓取可达页面到 raw/，记录来源与日期（本机代理 CA 异常时加 --no-ssl-verify）
python scraper/fetch.py --no-ssl-verify

# 2. 从 HTML 抽取候选值（duration/ielts），抓不到的标 manual
python scraper/extract.py

# 3. 打开 manual/overrides.csv，按 manual/README.md 填入人工核实值
#    重点：qs_rank、tuition、tuition_basis、gpa、admit_prob、living_cost

# 4. 合并 + 口径折算 + 校验，生成带溯源的最终数据
python scraper/build.py
```

## 产物

- `raw/` —— 原始 HTML 快照（可回溯当时页面）
- `fetch_log.json` —— 每个 URL 的抓取状态、时间
- `candidates.json` —— 正则抽取的候选值（auto / manual 状态）
- `manual/overrides.csv` —— 人工核实表（你填）
- `data/projects_verified.csv` —— 最终可用数据（字段结构与 `projects.csv` 一致）
- `provenance.md` —— 每个数值的来源、方式、核实日期

## 校验通过后

把 `data/projects_verified.csv` 替换 `data/projects.csv`（或改 `src/model.py` 的 `DATA_PATH`），
重新运行看板即可。README 与简历里的数字按真实结果更新。

> 提醒：`admit_prob` 是估计值，面试被追问时要能说清依据（报录比/往年数据），
> 这正是 README「局限」里"权重含主观判断"之外的另一处主观性，主动说明更可信。
