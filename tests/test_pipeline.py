"""数据处理管线与评分约束的单元测试（stdlib unittest）。
运行：python -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from src.pipeline import run_pipeline, validate, RAW_COLS, BUDGET  # noqa: E402
from src.model import load_clean, score, tornado, DEFAULT_WEIGHTS, normalize_weights  # noqa: E402

HEADER = ",".join(RAW_COLS)


def _row(**kw):
    base = dict(id="T01", name="测试项目", school="测试大学", region="长三角",
                qs_rank="100", tuition="100000", tuition_basis="per_year",
                duration="1", ielts="6.5", gpa="75", admit_prob="0.5",
                living_cost="40000")
    base.update({k: str(v) for k, v in kw.items()})
    return ",".join(base[c] for c in RAW_COLS)


class TestPipelineRealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.clean, cls.rejected, cls.summary = run_pipeline(
            db_path=tmp / "test.db", report_path=tmp / "report.md"
        )
        cls.df = load_clean()  # 默认路径：跑真实管线并转 bool
        cls.report_text = (tmp / "report.md").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_counts(self):
        self.assertEqual(self.summary["n_raw"], 13)
        self.assertEqual(self.summary["n_clean"], 13)
        self.assertEqual(self.summary["n_rejected"], 0)
        self.assertEqual(int(self.clean["over_budget"].sum()), 1)

    def test_tuition_basis_conversion(self):
        r = self.clean.set_index("id")
        # per_year × 1 年
        self.assertEqual(r.loc["P01", "tuition_total"], 130000)
        self.assertEqual(r.loc["P01", "total_cost"], 130000 + 50000)
        # per_year × 2 年（折算确实发生：tuition_total != tuition）
        self.assertEqual(r.loc["P04", "tuition_total"], 300000)
        self.assertEqual(r.loc["P04", "total_cost"], 300000 + 60000 * 2)
        self.assertEqual(r.loc["P13", "tuition_total"], 70000)
        self.assertEqual(r.loc["P13", "total_cost"], 70000 + 45000 * 2)
        # total 口径：直接取 tuition（不乘学制）
        self.assertEqual(r.loc["P09", "tuition_total"], 120000)
        self.assertEqual(r.loc["P09", "total_cost"], 120000 + 40000 * 2)
        self.assertEqual(r.loc["P12", "tuition_total"], 170000)
        self.assertEqual(r.loc["P12", "total_cost"], 170000 + 70000 * 2)

    def test_missing_not_imputed(self):
        r = self.clean.set_index("id")
        self.assertTrue(pd.isna(r.loc["P08", "admit_prob"]))  # 保留 NULL，不插补
        self.assertIn("admit_prob_missing", r.loc["P08", "quality_flags"])
        self.assertEqual(int(self.clean["admit_prob"].isna().sum()), 1)
        # 除 admit_prob 外无其他缺失
        self.assertEqual(int(self.clean.drop(columns=["admit_prob"]).isna().sum().sum()), 0)

    def test_over_budget_flag(self):
        r = self.clean.set_index("id")
        self.assertEqual(r.loc["P04", "over_budget"], 1)  # 420000 > 400000
        self.assertEqual(int(r["over_budget"].sum()), 1)

    def test_sql_views(self):
        rs = self.summary["region_stats"].set_index("region")
        self.assertEqual(int(rs.loc["长三角", "n_projects"]), 6)
        self.assertEqual(int(rs.loc["大湾区", "n_projects"]), 7)
        self.assertEqual(int(rs["n_over_budget"].sum()), 1)
        bm = self.summary["basis_mix"].set_index("tuition_basis")
        self.assertEqual(int(bm.loc["per_year", "n_projects"]), 11)
        self.assertEqual(int(bm.loc["total", "n_projects"]), 2)
        self.assertEqual(int(bm.loc["per_year", "n_multi_year_per_year"]), 2)  # P04/P13

    def test_report_mentions_actions(self):
        for kw in ("admit_prob_missing", "per_year", "total", "预算外", "v_region_stats"):
            self.assertIn(kw, self.report_text)

    def test_scoring_narrative(self):
        r_cs = score(self.df, target_region="长三角")
        r_hk = score(self.df, target_region="大湾区")
        self.assertEqual(r_cs.iloc[0]["id"], "P01")           # 长三角 Top1 宁诺
        self.assertEqual(r_cs.iloc[2]["id"], "P02")           # 长三角 Top3 港城莞
        self.assertEqual(r_hk.iloc[0]["id"], "P02")           # 大湾区 Top1 港城莞
        self.assertNotIn("P01", list(r_hk.head(3)["id"]))     # 宁诺跌出前三

    def test_budget_hard_constraint_and_missing_admit(self):
        r = score(self.df, target_region="长三角")
        p04 = r.set_index("id").loc["P04"]
        self.assertEqual(p04["tier"], "预算外")
        self.assertEqual(int(p04["rank"]), len(r))  # 预算外排最后，不占梯队名额
        # 所有预算内项目都排在预算外之前；主申/备选/保底只出现在预算内
        self.assertLess(
            int(r.loc[~r["over_budget"], "rank"].max()),
            int(r.loc[r["over_budget"], "rank"].min()),
        )
        self.assertTrue(set(r.loc[r["tier"] != "预算外", "tier"]) <= {"主申", "备选", "保底"})
        self.assertEqual(len(r[r["tier"] == "主申"]), 3)
        self.assertTrue(all(t == "预算外" for t in r.loc[r["over_budget"], "tier"]))
        # admit_prob 缺失 → 未知不给分
        self.assertEqual(r.set_index("id").loc["P08", "s_admit"], 0.0)

    def test_eligibility_gate(self):
        r_ok = score(self.df, target_region="长三角")  # 默认 7.0/85 全部达标
        self.assertTrue((r_ok["elig_flag"] == "达标").all())
        r_low = score(self.df, target_region="长三角", profile={"ielts": 5.5, "gpa": 60})
        p07 = r_low.set_index("id").loc["P07"]  # 要求 7.0 / 85 → 未达线
        self.assertEqual(p07["elig_flag"], "未达线")
        self.assertLessEqual(p07["s_eligibility"], 20.0)

    def test_tornado(self):
        tor = tornado(self.df, normalize_weights(DEFAULT_WEIGHTS), "长三角")
        self.assertEqual(len(tor), 5)
        self.assertTrue((tor["max_score_shift"] >= 0).all())


class TestValidateDirtyRows(unittest.TestCase):
    def _raw(self, rows):
        text = HEADER + "\n" + "\n".join(rows) + "\n"
        return pd.read_csv(pd.io.common.StringIO(text), dtype=str, keep_default_na=False)

    def test_clean_edge_cases(self):
        raw = self._raw([
            _row(id="T01"),                                            # 正常
            _row(id="T02", tuition_basis="per_year", tuition="100000", duration="1.5"),  # 1.5 年折算
            _row(id="T03", tuition="360000", tuition_basis="total", duration="1", living_cost="40000"),  # 正好 40 万
            _row(id="T04", tuition="360001", tuition_basis="total", duration="1", living_cost="40000"),  # 超 1 元
            _row(id="T05", admit_prob=""),                             # 缺失（允许，打标）
        ])
        clean, rejected = validate(raw)
        self.assertEqual(len(rejected), 0)
        r = clean.set_index("id")
        self.assertEqual(r.loc["T02", "tuition_total"], 150000)  # 100000 × 1.5
        self.assertEqual(r.loc["T02", "total_cost"], 150000 + int(round(40000 * 1.5)))
        self.assertEqual(r.loc["T03", "over_budget"], 0)         # 恰好 40 万不算超
        self.assertEqual(r.loc["T04", "over_budget"], 1)         # 超 1 元即算
        self.assertTrue(pd.isna(r.loc["T05", "admit_prob"]))
        self.assertEqual(r.loc["T05", "quality_flags"], "admit_prob_missing")

    def test_rejections_with_reasons(self):
        raw = self._raw([
            _row(id="T01"),
            _row(id="T01"),                                            # 重复 id
            _row(id="T02", tuition=""),                                # 必填缺失
            _row(id="T03", region="京津冀"),                            # 非法枚举
            _row(id="T04", tuition_basis="per_semester"),              # 非法口径
            _row(id="T05", ielts="9.5"),                               # 超范围
            _row(id="T06", gpa="abc"),                                 # 非数值
            _row(id="T07", admit_prob="1.5"),                          # 超范围
            _row(id="T08", living_cost="-1"),                          # 负数
            _row(id="", name="无 id 项目"),                             # 空 id
        ])
        clean, rejected = validate(raw)
        self.assertEqual(len(clean), 1)
        self.assertEqual(len(rejected), 9)
        rej = rejected.set_index("id")["reasons"].to_dict()
        self.assertIn("id 重复", rej["T01"])
        self.assertIn("tuition 缺失", rej["T02"])
        self.assertIn("region 非法值", rej["T03"])
        self.assertIn("tuition_basis 非法值", rej["T04"])
        self.assertIn("ielts", rej["T05"])
        self.assertIn("无法解析", rej["T06"])
        self.assertIn("admit_prob", rej["T07"])
        self.assertIn("living_cost", rej["T08"])
        self.assertIn("id 为空", rej["(空)"])

    def test_budget_constant(self):
        self.assertEqual(BUDGET, 400_000)


if __name__ == "__main__":
    unittest.main()
