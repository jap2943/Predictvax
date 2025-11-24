
import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
from io import BytesIO

from data_fetch import (
    list_regions,
    get_hhs_hospitalization,
    get_cdc_vax_rate,
    get_trend_index_from_data,
)
from exporters import (
    export_projection_to_pptx,
    export_projection_to_pdf,
    export_poster_onepager_pdf,
)

st.set_page_config(page_title="PredictVax Chatbot Pro", page_icon="💉", layout="centered")

# --- Role-based prompts ---
ROLE_PROMPTS = {
    "Medical": "Medical role: emphasize evidence transparency, data provenance, and non-promotional, balanced language. Include limitations and references to public sources.",
    "Commercial": "Commercial role: focus on operational planning and inventory coordination. Keep claims non-clinical and compliant; highlight logistics and scheduling value.",
    "Supply": "Supply role: concentrate on fulfillment, lead times, and buffer stock recommendations. Keep outputs succinct and numerically focused.",
}

# --- Seasonality profile ---
SEASONALITY = {1: 0.9, 2: 0.8, 3: 1.0, 4: 1.3}

def project_quarterly_supply(eligible:int, start_year:int, start_quarter:int, quarters:int=4,
                             annual_uptake:float=0.25, trend_index:float=1.0,
                             per_quarter_adjustments=None):
    rows = []
    q = start_quarter
    y = start_year
    total_weight = sum(SEASONALITY.values())
    for i in range(quarters):
        season = SEASONALITY[q]
        quarterly_share = season / total_weight
        quarterly_uptake = annual_uptake * quarterly_share
        adj = 1.0
        if per_quarter_adjustments and i < len(per_quarter_adjustments):
            try:
                adj = float(per_quarter_adjustments[i])
            except Exception:
                adj = 1.0
        projected = eligible * quarterly_uptake * trend_index * adj
        rows.append({
            "Year": y,
            "Quarter": f"Q{q}",
            "Eligible": eligible,
            "Annual Uptake Assumption": round(annual_uptake, 3),
            "Seasonality Weight": round(season, 2),
            "Trend Index": round(trend_index, 3),
            "Quarter Adj.": round(adj, 3),
            "Projected Doses": int(round(projected))
        })
        q += 1
        if q > 4:
            q = 1
            y += 1
    return pd.DataFrame(rows)

def calc_supply_kpis(df: pd.DataFrame, lead_time_weeks: int, weekly_variability: float, service_level: float):
    # Simple supply-side calculator (Supply role):
    # - Compute avg weekly demand from projected quarterly doses (assumes 13 weeks/quarter)
    # - Safety stock = Z * sigma * sqrt(L) ; sigma approximated as weekly_variability * avg_weekly_demand
    # - Reorder point (ROP) = demand_during_lead + safety_stock
    # Returns a DataFrame with safety stock and ROP per quarter.
    z_map = {0.90:1.28, 0.95:1.65, 0.975:1.96, 0.99:2.33}
    z = z_map.get(service_level, 1.65)
    out = []
    for _, row in df.iterrows():
        q_doses = row["Projected Doses"]
        weekly = q_doses / 13.0
        sigma = weekly * weekly_variability
        safety = z * sigma * (lead_time_weeks ** 0.5)
        demand_during_lead = weekly * lead_time_weeks
        rop = demand_during_lead + safety
        out.append({
            "Year": row["Year"],
            "Quarter": row["Quarter"],
            "Avg Weekly Demand": round(weekly, 1),
            "Safety Stock": int(round(safety)),
            "Reorder Point": int(round(rop))
        })
    kpi_df = pd.DataFrame(out)
    return kpi_df

# --- Sidebar controls ---
with st.sidebar:
    st.header("⚙️ Settings")
    role = st.selectbox("Role", options=["Medical","Commercial","Supply"], index=0)
    region = st.selectbox("Region", options=list_regions())
    eligible = st.number_input("Eligible patient population", min_value=0, value=5000, step=100)
    start_year = st.number_input("Start year", min_value=2020, max_value=2100, value=datetime.now().year, step=1)
    start_quarter = st.selectbox("Start quarter", options=[1,2,3,4], index=0, format_func=lambda q: f"Q{q}")
    quarters = st.slider("Number of quarters", min_value=1, max_value=8, value=4)

    # Live-defaults (cached) from CDC/HHS (with fallback)
    with st.spinner("Fetching public data…"):
        hosp = get_hhs_hospitalization(region)
        vax_rate = get_cdc_vax_rate(region)  # annual coverage proxy
        default_annual_uptake = vax_rate
        default_trend = get_trend_index_from_data(hosp)

    annual_uptake = st.slider("Annual uptake assumption (%)", 1, 100, int(round(default_annual_uptake*100))) / 100.0
    trend_index = st.slider("Hospitalization trend index", 50, 150, int(round(default_trend*100))) / 100.0
    st.caption("Trend index > 1.0 increases demand (e.g., winter surge).")
    per_q_adj_str = st.text_input("Per-quarter adjustment multipliers", value="1,1,1,1")
    per_q_adj = [a.strip() for a in per_q_adj_str.split(",")] if per_q_adj_str else None

    if role == "Supply":
        st.divider()
        st.subheader("Supply Settings")
        lead_time_weeks = st.slider("Lead time (weeks)", 1, 12, 4, key="lead_time_weeks")
        weekly_variability = st.slider("Weekly demand variability (σ as % of mean)", 5, 50, 20, key="weekly_variability") / 100.0
        service_level = st.selectbox("Service level target", options=[0.90,0.95,0.975,0.99], index=1, key="service_level", format_func=lambda x: f"{int(x*100)}%")

st.title("PredictVax 💬 Pro — COVID-19 Vaccine Supply Projection")
st.write(ROLE_PROMPTS[role])

# Chat state
if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "assistant", "content": f"Hello {role} partner! Select your region and enter the eligible patient population. Adjust uptake or trend, then press **Run Projection**. Type 'help' for quick commands."}
    ]

# Display chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

def parse_command(text: str):
    t = text.strip().lower()
    out = {}
    import re
    # eligible ####
    m = re.search(r"eligible\s+(\d+)", t)
    if m: out["eligible"] = int(m.group(1))
    # uptake ##%
    m = re.search(r"uptake\s+(\d{1,3})\s*%?", t)
    if m:
        val = int(m.group(1))
        if 0 <= val <= 100:
            out["annual_uptake"] = val/100.0
    # trend #.#
    m = re.search(r"trend\s*([0-9]*\.?[0-9]+)", t)
    if m: out["trend_index"] = float(m.group(1))
    # region name
    for r in list_regions():
        if r.lower() in t:
            out["region"] = r
            break
    if "project" in t or "run" in t or "go" in t:
        out["action"] = "project"
    if t in ["help","commands"]:
        out["help"] = True
    return out

user_input = st.chat_input("Try: 'eligible 5200, uptake 30%, trend 1.1, project' or type 'help'")

# Keep params centralized
if "params" not in st.session_state:
    st.session_state.params = {}

st.session_state.params.update({
    "role": role,
    "region": region,
    "eligible": eligible,
    "annual_uptake": annual_uptake,
    "trend_index": trend_index,
    "start_year": start_year,
    "start_quarter": start_quarter,
    "quarters": quarters,
    "per_q_adj": per_q_adj,
})

if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)
    parsed = parse_command(user_input)
    lines = []
    if parsed.get("help"):
        lines.append("Commands: eligible #### | uptake ##% | trend #.# | region <name> | project")
    if "eligible" in parsed:
        st.session_state.params["eligible"] = parsed["eligible"]
        lines.append(f"Eligible set to **{parsed['eligible']}**.")
    if "annual_uptake" in parsed:
        st.session_state.params["annual_uptake"] = parsed["annual_uptake"]
        lines.append(f"Annual uptake set to **{int(parsed['annual_uptake']*100)}%**.")
    if "trend_index" in parsed:
        st.session_state.params["trend_index"] = parsed["trend_index"]
        lines.append(f"Trend index set to **{parsed['trend_index']}**.")
    if "region" in parsed:
        st.session_state.params["region"] = parsed["region"]
        lines.append(f"Region switched to **{parsed['region']}**.")
    if parsed.get("action") == "project":
        lines.append("Running projection…")
    if not lines:
        lines.append("I can understand: 'eligible ####', 'uptake ##%', 'trend #.#', 'region <name>', and 'project'.")
    assistant_msg = "\n\n".join(lines)
    st.session_state.messages.append({"role": "assistant", "content": assistant_msg})
    with st.chat_message("assistant"):
        st.markdown(assistant_msg)

# Run projection trigger
col1, col2, col3, col4 = st.columns([1,1,1,1])
run_projection = col1.button("▶️ Run Projection")
export_pptx = col2.button("📤 Export PowerPoint")
export_pdf = col3.button("🧾 Export PDF")
export_poster = col4.button("🖼️ Export One-Pager (PDF)")

params = st.session_state.params
df = None
if run_projection or (st.session_state.messages and "Running projection…" in st.session_state.messages[-1]["content"]):
    df = project_quarterly_supply(
        eligible=int(params["eligible"]),
        start_year=int(params["start_year"]),
        start_quarter=int(params["start_quarter"]),
        quarters=int(params["quarters"]),
        annual_uptake=float(params["annual_uptake"]),
        trend_index=float(params["trend_index"]),
        per_quarter_adjustments=params["per_q_adj"]
    )
    st.subheader(f"📊 {params['region']} Projection ({params['role']} view)")
    st.dataframe(df, use_container_width=True)

    fig, ax = plt.subplots()
    ax.plot(range(1, len(df)+1), df["Projected Doses"], marker="o")
    ax.set_title("Projected COVID-19 Vaccine Doses by Quarter")
    ax.set_xlabel("Quarter Index")
    ax.set_ylabel("Projected Doses")
    st.pyplot(fig)

    if role == "Supply":
        st.markdown("### 🧮 Supply Calculator")
        kpi_df = calc_supply_kpis(
            df,
            lead_time_weeks=int(st.session_state.get("lead_time_weeks", 4)),
            weekly_variability=float(st.session_state.get("weekly_variability", 0.2)),
            service_level=float(st.session_state.get("service_level", 0.95))
        )
        st.dataframe(kpi_df, use_container_width=True)

    st.caption("Note: Data-driven defaults from CDC/HHS (cached). Outputs are informational, not medical advice.")

# Exporters
if export_pptx or export_pdf or export_poster:
    # Ensure we have a current df
    if df is None:
        df = project_quarterly_supply(
            eligible=int(params["eligible"]),
            start_year=int(params["start_year"]),
            start_quarter=int(params["start_quarter"]),
            quarters=int(params["quarters"]),
            annual_uptake=float(params["annual_uptake"]),
            trend_index=float(params["trend_index"]),
            per_quarter_adjustments=params["per_q_adj"]
        )
    # Render a fresh chart to embed
    fig, ax = plt.subplots()
    ax.plot(range(1, len(df)+1), df["Projected Doses"], marker="o")
    ax.set_title("Projected COVID-19 Vaccine Doses by Quarter")
    ax.set_xlabel("Quarter Index")
    ax.set_ylabel("Projected Doses")
    bio = BytesIO()
    fig.savefig(bio, format="png", dpi=150, bbox_inches="tight")
    chart_png = bio.getvalue()

    meta = {
        "role": params["role"],
        "region": params["region"],
        "timestamp": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "eligible": params["eligible"],
        "annual_uptake": params["annual_uptake"],
        "trend_index": params["trend_index"],
    }
    if export_pptx:
        pptx_bytes = export_projection_to_pptx(df, meta, chart_png=chart_png, brand_title="PredictVax", brand_subtitle="AI-Assisted Vaccine Planning", brand_footer="Confidential — For HCP/Planning Use Only")
        st.download_button("Download PowerPoint", data=pptx_bytes, file_name="PredictVax_Projection.pptx", mime="application/vnd.openxmlformats-officedocument.presentationml.presentation")
    if export_pdf:
        pdf_bytes = export_projection_to_pdf(df, meta)
        st.download_button("Download PDF", data=pdf_bytes, file_name="PredictVax_Projection.pdf", mime="application/pdf")
    if export_poster:
        poster_bytes = export_poster_onepager_pdf(df, meta, chart_png=chart_png, brand_title="PredictVax", brand_subtitle="Quarterly COVID-19 Vaccine Projection", disclaimer="Informational only; not medical advice. Defaults informed by CDC/HHS datasets.")
        st.download_button("Download One-Pager", data=poster_bytes, file_name="PredictVax_OnePager.pdf", mime="application/pdf")

st.markdown("---")
st.caption("PredictVax Pro — API-ready CDC/HHS fetch (cached). Replace endpoint URLs in data_fetch.py when deploying.")
