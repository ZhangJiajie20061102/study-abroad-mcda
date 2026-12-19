# 数据采集清单（13 个项目 × 字段）

> 用法：照着「采集入口」找到对应页面，把值填进 `manual/overrides.csv`，
> 每行填 `source_urls` / `evidence_note` / `verified_at`。
> 状态图例：✅ 脚本实测可达（200）｜🚫 脚本被反爬（403）｜⚠️ 本机 SSL 握手失败，浏览器可正常打开。

## 通用入口（先看这两页）

| 用途 | 入口 | 说明 |
|---|---|---|
| QS 排名 | https://www.topuniversities.com/rankings | 搜"学校英文名 + QS"；**抄录时注明年份**（如 QS 2026） |
| 本项目 QS 大学页 | `https://www.topuniversities.com/universities/<学校英文名>` | 脚本被 403 反爬，浏览器可看，人工抄 |

## 13 个项目采集入口

| ID | 学校 | 采集入口（官网 / 项目页） | 实测状态 | 学费/要求页怎么找 |
|---|---|---|---|---|
| P01 | 宁波诺丁汉大学 | https://www.nottingham.edu.cn ｜ 项目列表 `/en/study/postgraduate/taught-programmes.aspx` | ✅ 首页、项目页 200 | 项目列表 → 点进具体项目 → Fees 子页（配置的 `/fees-and-scholarships.aspx` 实测 404，以站内链接为准） |
| P02 | 香港城市大学（东莞） | https://www.cityu.edu.hk | ⚠️ SSL 失败 | 搜"香港城市大学（东莞） 硕士 学费 官网"；城大（东莞）有独立招生页 |
| P03 | 西交利物浦大学 | https://www.xjtlu.edu.cn | ✅ 200 | 站内搜 postgraduate taught → Fees |
| P04 | 香港中文大学（深圳） | https://www.cuhk.edu.cn | ⚠️ SSL 失败 | 研究生院 → 申请 → 学费 |
| P05 | 北师港浸大 UIC | https://www.uic.edu.cn | ✅ 200 | 研究生招生 → 学费 |
| P06 | 温州肯恩大学 | https://www.wku.edu.cn | ✅ 200 | 研究生申请 → 学费 |
| P07 | 上海纽约大学 | https://shanghai.nyu.edu | ✅ 200 | Graduate admissions → Tuition |
| P08 | 广东以色列理工学院 | https://www.gtiit.edu.cn | ✅ 200 | 研究生招生 |
| P09 | 深圳大学 | https://www.szu.edu.cn | ✅ 200 | 研究生院 → 招生简章（学费、学制、语言） |
| P10 | 苏州大学 | https://www.suda.edu.cn | ✅ 200 | 研究生院 → 招生简章 |
| P11 | 香港理工大学 | https://www.polyu.edu.hk | ⚠️ SSL 失败 | Study@PolyU → Postgraduate → Fees |
| P12 | 华东师范大学 | https://www.ecnu.edu.cn | ✅ 200 | 研究生院 → 招生专业目录 |
| P13 | 华南理工大学 | https://www.scut.edu.cn | ⚠️ SSL 失败 | 研究生院 → 招生简章 |

> 说明：⚠️ 的站脚本抓取时报 SSL 握手失败（本机代理证书问题），不代表站点不可达；
> 用浏览器打开即可，也可用 `fetch.py` 重试或走 WebFetch。

## 字段采集口径（照这一列填，避免口径不一致）

| 字段 | 从哪抄 | 填写要求 |
|---|---|---|
| `qs_rank` | QS 官网学校页 | 填数字，`evidence_note` 写"QS 年份"；**无独立排名的（如 UIC、温肯）按你选定的口径说明，别硬编** |
| `tuition` | 项目页 Fees / 招生简章 | 填数字（元） |
| `tuition_basis` | 同上 | 官网**明确写按学年**填 `per_year`，写按全程填 `total` |
| `duration` | 项目页 / 招生简章 | 学制年数（1 / 1.5 / 2 / 3） |
| `ielts` | 入学要求页 | 语言最低门槛分数（如 6.5） |
| `gpa` | 入学要求页 / 招生简章 | 均分要求；`evidence_note` 写清"百分制 / 4 分制 / 双非与 985 分档" |
| `admit_prob` | **无公开来源** | 填 0–1 估计值 + `evidence_note` 写依据（如"近 3 年报录比约 1:3 → 0.33"） |
| `living_cost` | 城市生活费估算 | 填年生活费；`evidence_note` 写依据（城市/官方预算页） |

## 填完后跑

```bash
python scraper/build.py      # 合并 + 口径折算 + 校验
```
