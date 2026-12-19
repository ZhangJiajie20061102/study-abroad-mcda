"""
5 维加权评分模型 + 敏感性分析
score = Σ w_i * s_i   （各维度先归一化到 0-100）

数据经 src/pipeline.py 清洗后进入模型：
  - 超预算项目（over_budget=True）列入"预算外"，排位靠后且不占主申/备选/保底名额（硬约束）；
  - admit_prob 缺失不插补，按"未知不给分"（0 分）处理，并在 quality_flags 标记；
  - 过线能力分三档：达标 / 擦线（封顶 55）/ 未达线（封顶 20），体现"硬门槛"语义。
"""

import numpy as np
import pandas as pd

from src.pipeline import BUDGET, run_pipeline as _run_pipeline

# 默认权重（对应 README 与方法章节）
DEFAULT_WEIGHTS = {
    "reach": 0.30,       # 可达性：QS 排名 + 专业匹配代理
    "eligibility": 0.20, # 过线能力：语言 / 均分达标程度
    "cost": 0.25,        # 成本：全程总成本（越低越好）
    "geo": 0.15,         # 地缘：与目标区域是否匹配
    "admit": 0.10,       # 申请概率
}


def load_clean(path=None):
    """跑数据处理管线（CSV → SQLite raw → 校验清洗 → 派生列），返回评分用 DataFrame。"""
    clean, _, _ = _run_pipeline() if path is None else _run_pipeline(csv_path=path)
    out = clean.copy()
    out["over_budget"] = out["over_budget"].astype(bool)
    # 每行缺失标记数（quality_flags 逗号分隔计数；此前误把全表缺失总数写进每一行）
    out["missing_count"] = out["quality_flags"].fillna("").apply(
        lambda s: 0 if s == "" else len(str(s).split(","))
    )
    return out


def _minmax(series, higher_is_better=True):
    """min-max 归一化到 0-100（在全部清洗后记录上计算，含预算外项目）。"""
    s = series.astype(float)
    lo, hi = s.min(), s.max()
    if hi == lo:
        return pd.Series(np.full(len(s), 100.0), index=s.index)
    scaled = (s - lo) / (hi - lo) * 100
    return scaled if higher_is_better else 100 - scaled


def score(df, weights=None, target_region="长三角", profile=None):
    """
    计算综合得分与梯队。
    profile: dict(ielts, gpa)，表示申请者自身条件，用于过线能力维度。
    梯队：主申(预算内 1-3) / 备选(4-8) / 保底(9+) / 预算外(over_budget)；
    预算外项目排在所有预算内项目之后，不占梯队名额。
    """
    w = weights or DEFAULT_WEIGHTS
    p = profile or {"ielts": 7.0, "gpa": 85}

    out = df.copy()
    out["over_budget"] = out["over_budget"].astype(bool)

    # 维度 1 可达性：QS 排名越好（数值越小）得分越高
    out["s_reach"] = _minmax(out["qs_rank"], higher_is_better=False)

    # 维度 2 过线能力：连续超出程度 + 硬门槛（达标 / 擦线 / 未达线）
    raw_i = p["ielts"] - out["ielts"]
    raw_g = p["gpa"] - out["gpa"]
    ielts_gap = raw_i.clip(-1.5, 1.5)
    gpa_gap = raw_g.clip(-15, 15)
    elig_raw = (ielts_gap / 1.5 + gpa_gap / 15) / 2  # [-1, 1]
    s_elig = (elig_raw + 1) / 2 * 100  # [0, 100]
    elig_flag = np.where(
        (raw_i < -0.5) | (raw_g < -5), "未达线",
        np.where((raw_i < 0) | (raw_g < 0), "擦线", "达标"),
    )
    s_elig = np.where(elig_flag == "未达线", np.minimum(s_elig, 20.0), s_elig)
    s_elig = np.where(elig_flag == "擦线", np.minimum(s_elig, 55.0), s_elig)
    out["s_eligibility"] = s_elig
    out["elig_flag"] = elig_flag

    # 维度 3 成本：全程总成本越低越好
    out["s_cost"] = _minmax(out["total_cost"], higher_is_better=False)

    # 维度 4 地缘：与目标区域匹配得高分
    out["s_geo"] = np.where(out["region"] == target_region, 100.0, 40.0)

    # 维度 5 申请概率：缺失不插补，按"未知不给分"（0 分）处理（quality_flags 已标 admit_prob_missing）
    out["s_admit"] = out["admit_prob"].fillna(0.0) * 100

    # 加权综合分
    out["score"] = (
        w["reach"] * out["s_reach"]
        + w["eligibility"] * out["s_eligibility"]
        + w["cost"] * out["s_cost"]
        + w["geo"] * out["s_geo"]
        + w["admit"] * out["s_admit"]
    )

    # 预算硬约束：预算内按分降序 → 预算外按分降序（不占梯队名额）
    in_budget = out[~out["over_budget"]].sort_values("score", ascending=False)
    over_budget = out[out["over_budget"]].sort_values("score", ascending=False)
    out = pd.concat([in_budget, over_budget]).reset_index(drop=True)
    out["rank"] = out.index + 1

    def tier(r):
        if r["over_budget"]:
            return "预算外"
        if r["rank"] <= 3:
            return "主申"
        if r["rank"] <= 8:
            return "备选"
        return "保底"

    out["tier"] = out.apply(tier, axis=1)
    return out


def normalize_weights(w):
    """把权重归一化为和为 1。"""
    total = sum(w.values())
    return {k: v / total for k, v in w.items()}


def tornado(df, base_weights=None, target_region="长三角", profile=None, delta=0.10):
    """
    权重扰动敏感性：每次把某一维度权重 +delta 并重新归一化，
    观察各项目得分变化幅度（百分点），返回 DataFrame。
    """
    base = base_weights or DEFAULT_WEIGHTS
    base_scores = score(df, normalize_weights(base), target_region, profile).set_index("id")["score"]

    rows = []
    for key in base:
        w = dict(base)
        w[key] += delta
        w = normalize_weights(w)
        s = score(df, w, target_region, profile).set_index("id")["score"]
        max_shift = (s - base_scores).abs().max()
        rows.append({"dimension": key, "delta": delta, "max_score_shift": max_shift})

    return pd.DataFrame(rows).sort_values("max_score_shift", ascending=False)


if __name__ == "__main__":
    df = load_clean()
    r = score(df)
    print(r[["rank", "id", "school", "over_budget", "score", "tier", "elig_flag", "quality_flags"]]
          .to_string(index=False))
