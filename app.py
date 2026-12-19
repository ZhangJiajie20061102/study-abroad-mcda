"""
硕士选校多准则决策分析 —— Streamlit 交互看板
运行：streamlit run app.py
"""

import streamlit as st
import plotly.graph_objects as go
from src.model import (
    load_clean, score, normalize_weights,
    DEFAULT_WEIGHTS, BUDGET, tornado,
)

st.set_page_config(page_title="硕士选校 MCDA", page_icon="🎯", layout="wide")

DIM_LABELS = {
    "reach": "可达性",
    "eligibility": "过线能力",
    "cost": "成本",
    "geo": "地缘",
    "admit": "申请概率",
}
COLORS = {
    "主申": "#2e7d32",
    "备选": "#f9a825",
    "保底": "#c62828",
    "预算外": "#9e9e9e",
}

# ---------- 侧边栏：全局控制 ----------
st.sidebar.title("决策参数")
region = st.sidebar.radio("目标地缘口径", ["长三角", "大湾区"], horizontal=True)
st.sidebar.caption("切换口径后重新计算地缘得分，观察排名反转")

st.sidebar.markdown("---")
st.sidebar.subheader("5 维权重")
w = {}
for k, label in DIM_LABELS.items():
    w[k] = st.sidebar.slider(
        label, 0.0, 0.6, DEFAULT_WEIGHTS[k], 0.01, key=f"w_{k}"
    )
weights = normalize_weights(w)
st.sidebar.caption("权重自动归一化，合计恒为 100%")
st.sidebar.markdown(
    "| 维度 | 归一化后 |\n|---|---|\n"
    + "\n".join(f"| {DIM_LABELS[k]} | {v*100:.1f}% |" for k, v in weights.items())
)

profile = {
    "ielts": st.sidebar.number_input("本人雅思", 5.5, 9.0, 7.0, 0.5),
    "gpa": st.sidebar.number_input("本人均分", 60, 100, 85, 1),
}

df = load_clean()
ranked = score(df, weights, region, profile)

# ---------- 页面导航 ----------
page = st.sidebar.radio(
    "页面",
    ["1 · 总览排名", "2 · 数据明细", "3 · 权重实验室", "4 · 敏感性分析"],
)


def bar_by_score(data, highlight=None):
    fig = go.Figure()
    colors = [COLORS[t] for t in data["tier"]]
    fig.add_trace(go.Bar(
        y=data["school"][::-1],
        x=data["score"][::-1],
        orientation="h",
        marker_color=colors[::-1],
        text=[f"{v:.1f}" for v in data["score"][::-1]],
        textposition="outside",
    ))
    fig.update_layout(
        height=max(360, len(data) * 34),
        margin=dict(l=10, r=50, t=10, b=10),
        xaxis_title="综合得分（0-100）",
        yaxis_title="",
    )
    if highlight:
        fig.add_annotation(
            text="地缘切换后榜首", showarrow=False,
            xref="paper", yref="paper", x=0.02, y=1.02,
        )
    return fig


# ---------- 页 1：总览排名 ----------
if page == "1 · 总览排名":
    st.title("总览排名")
    st.caption(
        f"当前地缘口径：**{region}**　|　预算硬约束：¥{BUDGET:,}　|　"
        f"预算内 {int((~ranked['over_budget']).sum())} 项 / 预算外 {int(ranked['over_budget'].sum())} 项"
    )

    c1, c2, c3 = st.columns(3)
    c1.metric("项目总数", len(ranked))
    c2.metric("预算上限", f"¥{BUDGET:,}")
    top = ranked.iloc[0]
    c3.metric("当前 Top1", top["school"], f"{top['score']:.1f} 分")

    st.plotly_chart(bar_by_score(ranked), width='stretch')

    st.subheader("40 万预算落点")
    cost_fig = go.Figure()
    cost_fig.add_trace(go.Bar(
        x=ranked["school"], y=ranked["total_cost"],
        marker_color=["#c62828" if o else "#2e7d32" for o in ranked["over_budget"]],
        name="全程总成本",
    ))
    cost_fig.add_hline(y=BUDGET, line_dash="dash", line_color="#555",
                       annotation_text="预算线 40 万")
    cost_fig.update_layout(height=340, xaxis_tickangle=-35, margin=dict(t=10, b=120))
    st.plotly_chart(cost_fig, width='stretch')
    st.caption("红色为超预算项目：硬约束下列为「预算外」，不占主申/备选/保底名额。")

# ---------- 页 2：数据明细 ----------
elif page == "2 · 数据明细":
    st.title("数据明细与字段口径")
    st.caption("13 个项目 × 12 个字段（示例数据，结构真实、数值待替换）；经 SQLite 分层管线清洗后展示")

    f1, f2 = st.columns(2)
    region_filter = f1.selectbox("按地缘筛选", ["全部", "长三角", "大湾区"])
    budget_filter = f2.checkbox("仅看预算内项目", value=False)

    show = ranked.copy()
    if region_filter != "全部":
        show = show[show["region"] == region_filter]
    if budget_filter:
        show = show[~show["over_budget"]]

    cols = ["id", "name", "school", "region", "qs_rank", "tuition",
            "tuition_basis", "duration", "ielts", "gpa", "admit_prob",
            "living_cost", "tuition_total", "total_cost", "over_budget",
            "tier", "elig_flag", "quality_flags"]
    st.dataframe(show[cols].reset_index(drop=True), width='stretch')

    st.markdown("""
    **口径说明**
    - 学费按学年（`per_year`）→ 全程学费 = 学费 × 学制；按全程（`total`）→ 直接取值。
    - 全程总成本 = 全程学费 + 生活费 × 学制；超过 40 万记 `over_budget`，列为"预算外"。
    - `admit_prob` 为申请概率估计值；缺失时**不插补**，保留空值并打标 `admit_prob_missing`，评分按未知 0 分。
    - `quality_flags` 为数据质量标记（如 `admit_prob_missing`），由清洗管线写入。
    """)

    from src.pipeline import run_pipeline
    _, _, summary = run_pipeline()
    st.subheader("清洗与口径汇总（来自 SQL 视图）")
    c1, c2 = st.columns(2)
    c1.caption("v_region_stats：按地缘聚合")
    c1.dataframe(summary["region_stats"], width='stretch', hide_index=True)
    c2.caption("v_basis_mix：按学费口径聚合")
    c2.dataframe(summary["basis_mix"], width='stretch', hide_index=True)
    st.caption("完整清洗记录见 `data/cleaning_report.md`（每次运行管线重算）。")

# ---------- 页 3：权重实验室 ----------
elif page == "3 · 权重实验室":
    st.title("权重实验室")
    st.caption("拖动左侧滑块，排名实时重排（权重在后台自动归一化）")

    st.plotly_chart(bar_by_score(ranked), width='stretch')

    st.subheader("Top3 五维画像")
    top3 = ranked.head(3)
    radar = go.Figure()
    dims = [DIM_LABELS[k] for k in DIM_LABELS]
    scols = ["s_reach", "s_eligibility", "s_cost", "s_geo", "s_admit"]
    for _, row in top3.iterrows():
        radar.add_trace(go.Scatterpolar(
            r=[row[c] for c in scols] + [row[scols[0]]],
            theta=dims + [dims[0]],
            fill="toself", name=row["school"],
        ))
    radar.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        height=440, margin=dict(t=30, b=30),
    )
    st.plotly_chart(radar, width='stretch')
    st.caption("雷达图展示高分项目在各维度的强弱，把定性判断可视化。")

# ---------- 页 4：敏感性分析 ----------
elif page == "4 · 敏感性分析":
    st.title("敏感性分析")
    st.caption("验证结论对假设的稳健程度：地缘口径 + 权重扰动")

    other = "大湾区" if region == "长三角" else "长三角"
    alt = score(df, weights, other, profile)
    cur_top1 = ranked.iloc[0]["school"]
    alt_top1 = alt.iloc[0]["school"]

    c1, c2 = st.columns(2)
    c1.metric(f"{region}口径 Top1", cur_top1, f"{ranked.iloc[0]['score']:.1f} 分")
    c2.metric(f"{other}口径 Top1", alt_top1, f"{alt.iloc[0]['score']:.1f} 分")

    # 排名对比：以当前口径顺序，对比两种口径下的名次
    compare = ranked[["school"]].rename(columns={"school": "项目"}).copy()
    rank_map_cur = dict(zip(ranked["school"], ranked["rank"]))
    rank_map_alt = dict(zip(alt["school"], alt["rank"]))
    compare[f"{region}名次"] = compare["项目"].map(rank_map_cur)
    compare[f"{other}名次"] = compare["项目"].map(rank_map_alt)
    compare["名次变化"] = compare[f"{region}名次"] - compare[f"{other}名次"]

    st.subheader("地缘口径切换：排名反转")
    st.dataframe(
        compare.sort_values(f"{region}名次").reset_index(drop=True),
        width='stretch',
    )

    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=compare["项目"], x=compare["名次变化"], orientation="h",
        marker_color=["#c62828" if v > 0 else "#2e7d32" for v in compare["名次变化"]],
    ))
    fig.update_layout(
        height=max(360, len(compare) * 30),
        xaxis_title=f"名次变化（正 = 切到{other}后上升）",
        yaxis_title="", margin=dict(l=10, r=20, t=10, b=40),
    )
    st.plotly_chart(fig, width='stretch')
    if cur_top1 != alt_top1:
        st.warning(
            f"结论：地缘假设一变，榜首由 **{cur_top1}** 变为 **{alt_top1}**——"
            "排序对地缘权重敏感，因此采用「主申 + 备选 + 保底」组合策略，而非单一押注。"
        )

    st.subheader("权重扰动（龙卷风图）")
    tor = tornado(df, weights, region, profile, delta=0.10)
    tor_fig = go.Figure()
    tor_fig.add_trace(go.Bar(
        y=[DIM_LABELS[k] for k in tor["dimension"]],
        x=tor["max_score_shift"], orientation="h",
        marker_color="#1565c0",
    ))
    tor_fig.update_layout(
        height=300, xaxis_title="单项权重 +10% 引起的最大得分变化（百分点）",
        yaxis_title="", margin=dict(l=10, r=20, t=10, b=40),
    )
    st.plotly_chart(tor_fig, width='stretch')
    st.caption("横条越长，说明该维度权重变化对结论影响越大。")
