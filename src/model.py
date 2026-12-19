"""
5 维加权评分模型 + 敏感性分析
score = Σ w_i * s_i   （各维度先归一化到 0-100）
"""

import pandas as pd
import numpy as np

DATA_PATH = "data/projects.csv"

# 默认权重（对应 README 与方法章节）
DEFAULT_WEIGHTS = {
    "reach": 0.30,       # 可达性：QS 排名 + 专业匹配代理
    "eligibility": 0.20, # 过线能力：语言 / 均分达标程度
    "cost": 0.25,        # 成本：全程总成本（越低越好）
    "geo": 0.15,         # 地缘：与目标区域是否匹配
    "admit": 0.10,       # 申请概率
}

BUDGET = 400_000  # 40 万硬约束


def load_clean(path=DATA_PATH):
    """读取数据并清洗；返回 DataFrame。"""
    df = pd.read_csv(path)

    # 1) 缺失值：数值列用中位数填充，并计数供看板展示
    numeric_cols = ["qs_rank", "tuition", "duration", "ielts", "gpa",
                    "admit_prob", "living_cost"]
    missing = int(df[numeric_cols].isna().sum().sum())
    for c in numeric_cols:
        df[c] = df[c].fillna(df[c].median())

    # 2) 学费口径统一：按学年 -> 乘学制；按全程 -> 直接用
    tuition_total = np.where(
        df["tuition_basis"] == "per_year",
        df["tuition"] * df["duration"],
        df["tuition"],
    )
    # 3) 全程总成本 = 学费 + 生活费 × 学制
    df["total_cost"] = tuition_total + df["living_cost"] * df["duration"]
    df["over_budget"] = df["total_cost"] > BUDGET
    df["_missing_count"] = missing
    return df


def _minmax(series, higher_is_better=True):
    """min-max 归一化到 0-100。"""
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
    """
    w = weights or DEFAULT_WEIGHTS
    p = profile or {"ielts": 7.0, "gpa": 85}

    out = df.copy()

    # 维度 1 可达性：QS 排名越好（数值越小）得分越高
    out["s_reach"] = _minmax(out["qs_rank"], higher_is_better=False)

    # 维度 2 过线能力：自身条件相对项目门槛的超出程度，超出越多越稳
    ielts_gap = (p["ielts"] - out["ielts"]).clip(-1.5, 1.5)
    gpa_gap = (p["gpa"] - out["gpa"]).clip(-15, 15)
    elig_raw = (ielts_gap / 1.5 + gpa_gap / 15) / 2  # [-1, 1]
    out["s_eligibility"] = (elig_raw + 1) / 2 * 100  # [0, 100]

    # 维度 3 成本：总成本越低越好
    out["s_cost"] = _minmax(out["total_cost"], higher_is_better=False)

    # 维度 4 地缘：与目标区域匹配得高分
    out["s_geo"] = np.where(out["region"] == target_region, 100.0, 40.0)

    # 维度 5 申请概率
    out["s_admit"] = out["admit_prob"] * 100

    # 加权综合分
    out["score"] = (
        w["reach"] * out["s_reach"]
        + w["eligibility"] * out["s_eligibility"]
        + w["cost"] * out["s_cost"]
        + w["geo"] * out["s_geo"]
        + w["admit"] * out["s_admit"]
    )

    out = out.sort_values("score", ascending=False).reset_index(drop=True)
    out["rank"] = out.index + 1

    # 梯队：前三主申，中间备选，末段保底
    def tier(r):
        if r <= 3:
            return "主申"
        if r <= 8:
            return "备选"
        return "保底"

    out["tier"] = out["rank"].apply(tier)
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
        # 取受影响最大的项目作为该维度的代表冲击
        max_shift = (s - base_scores).abs().max()
        rows.append({"dimension": key, "delta": delta, "max_score_shift": max_shift})

    return pd.DataFrame(rows).sort_values("max_score_shift", ascending=False)


if __name__ == "__main__":
    df = load_clean()
    r = score(df)
    print(r[["rank", "name", "school", "score", "tier"]].to_string(index=False))
