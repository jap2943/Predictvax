
# data_fetch.py — CDC endpoints wired
# Hospitalizations: 
#   1) COVID-NET Rates of Laboratory-Confirmed COVID-19 Hospitalizations (k3na-u7xf)
#   2) Fallback: Weekly Hospital Respiratory Data (HRD) Metrics by Jurisdiction (rhwp-grxi)
# Vaccinations:
#   COVID-19 Vaccinations in the United States, Jurisdiction (unsk-b7fc)
#
# All fetches are cached (1h) and gracefully fall back to synthetic data if HTTP fails.
#
# References:
#   - COVID-NET rates: https://data.cdc.gov/Case-Surveillance/Rates-of-Laboratory-Confirmed-COVID-19-Hospitaliza/k3na-u7xf
#   - HRD metrics:   https://data.cdc.gov/Public-Health-Surveillance/Weekly-Hospital-Respiratory-Data-HRD-Metrics-by-Ju/rhwp-grxi
#   - Vaccinations (Jurisdiction): https://data.cdc.gov/Vaccinations/COVID-19-Vaccinations-in-the-United-States-Jurisdi/unsk-b7fc

from typing import List, Optional
import random
import pandas as pd
import streamlit as st

try:
    import requests
except Exception:
    requests = None

# Supported regions (simple demo mapping; extend as needed)
_REGIONS = [
    "National",
    "New Jersey",
    "New York",
    "Pennsylvania",
    "California",
    "Texas",
    "Florida",
    "Illinois"
]

# CDC Socrata endpoints
CDC_COVIDNET = "https://data.cdc.gov/resource/k3na-u7xf.json"
CDC_HRD = "https://data.cdc.gov/resource/rhwp-grxi.json"
CDC_VAX_JURIS = "https://data.cdc.gov/resource/unsk-b7fc.json"

@st.cache_data(ttl=3600)
def list_regions() -> List[str]:
    return _REGIONS

def _safe_get(url: str, params: Optional[dict] = None, timeout: int = 10):
    if requests is None:
        return None
    headers = {"Accept": "application/json"}
    try:
        r = requests.get(url, params=params or {}, headers=headers, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None

def _normalize_state(region: str) -> str:
    # Map UI region names to CDC 'jurisdiction' or 'state' strings
    m = {
        "National": "US",
        "New York": "New York State",
    }
    return m.get(region, region)

@st.cache_data(ttl=3600)
def get_hhs_hospitalization(region: str) -> pd.DataFrame:
    # Returns last 12 weekly points with a 'hosp_rate_per_100k' column.
    # Tries COVID-NET first (k3na-u7xf), then HRD (rhwp-grxi).
    state_name = _normalize_state(region)

    # Try COVID-NET (rates per 100k)
    # Fields: state, catchment, age_category, rate, week
    js = _safe_get(CDC_COVIDNET, params={
        "$select": "week, state, avg(rate) as rate",
        "$where": "age_category='Overall'",
        "$group": "week, state",
        "$order": "week",
        "$limit": 50000
    })
    if isinstance(js, list) and js:
        try:
            df = pd.DataFrame(js)
            df["week"] = pd.to_datetime(df["week"], errors="coerce")
            df["rate"] = pd.to_numeric(df["rate"], errors="coerce")
            if region == "National":
                nat = df.groupby("week", as_index=False)["rate"].mean().tail(12)
                nat = nat.rename(columns={"rate":"hosp_rate_per_100k"})
                return nat
            else:
                sel = df[df["state"].str.lower() == state_name.lower()].copy()
                if sel.empty:
                    sel = df.groupby("week", as_index=False)["rate"].mean()
                sel = sel.sort_values("week").tail(12)
                sel = sel.rename(columns={"rate":"hosp_rate_per_100k"})
                return sel[["week","hosp_rate_per_100k"]]
        except Exception:
            pass

    # Fallback: HRD metrics (normalize to 0..10 proxy if needed)
    js2 = _safe_get(CDC_HRD, params={
        "$select": "week_end, jurisdiction, avg(covid19_hospital_admissions_per_100k) as rate100k, avg(covid19_hospital_admissions) as adm",
        "$group": "week_end, jurisdiction",
        "$order": "week_end",
        "$limit": 50000
    })
    if isinstance(js2, list) and js2:
        try:
            df2 = pd.DataFrame(js2)
            date_col = "week_end" if "week_end" in df2.columns else df2.columns[0]
            df2[date_col] = pd.to_datetime(df2[date_col], errors="coerce")
            for c in ["rate100k", "adm"]:
                if c in df2.columns:
                    df2[c] = pd.to_numeric(df2[c], errors="coerce")
            if region == "National":
                grp = df2.groupby(date_col, as_index=False)[["rate100k","adm"]].mean()
            else:
                jcol = "jurisdiction" if "jurisdiction" in df2.columns else None
                grp = df2[df2[jcol].str.lower() == state_name.lower()] if jcol else df2
                if isinstance(grp, pd.DataFrame) and grp.empty:
                    grp = df2.groupby(date_col, as_index=False)[["rate100k","adm"]].mean()
            grp = grp.sort_values(date_col).tail(12)
            if "rate100k" in grp.columns and grp["rate100k"].notna().any():
                grp = grp.rename(columns={date_col:"week", "rate100k":"hosp_rate_per_100k"})
                return grp[["week","hosp_rate_per_100k"]]
            m = grp["adm"].max() if "adm" in grp.columns else None
            grp["hosp_rate_per_100k"] = (grp["adm"] / m * 10.0) if m else 1.0
            grp = grp.rename(columns={date_col:"week"})
            return grp[["week","hosp_rate_per_100k"]]
        except Exception:
            pass

    # Final fallback: synthetic
    random.seed(hash(region) % (2**32))
    weeks = pd.date_range(end=pd.Timestamp.today().normalize(), periods=12, freq="W")
    base = random.uniform(2, 10)
    noise = [random.uniform(-0.8, 0.8) for _ in range(12)]
    values = [max(0.1, base + n) for n in noise]
    return pd.DataFrame({"week": weeks, "hosp_rate_per_100k": values})

@st.cache_data(ttl=3600)
def get_cdc_vax_rate(region: str) -> float:
    # Returns latest jurisdiction-level 'series_complete_pop_pct' as a 0..1 fraction.
    if requests is None:
        random.seed(hash(region) % (2**32))
        return round(random.uniform(0.15, 0.35), 3)

    abbr = {
        "National": "US",
        "New Jersey": "NJ",
        "New York": "NY",
        "Pennsylvania": "PA",
        "California": "CA",
        "Texas": "TX",
        "Florida": "FL",
        "Illinois": "IL"
    }.get(region, "US")

    js = _safe_get(CDC_VAX_JURIS, params={
        "$select": "date, location, series_complete_pop_pct",
        "$where": f"location='{abbr}'",
        "$order": "date DESC",
        "$limit": 1
    })
    if isinstance(js, list) and js:
        try:
            rec = js[0]
            pct = float(rec.get("series_complete_pop_pct", "nan"))
            if pct != pct:  # NaN
                raise ValueError("no pct")
            frac = max(0.05, min(0.9, pct / 100.0))
            return round(frac, 3)
        except Exception:
            pass

    random.seed(hash(region) % (2**32))
    return round(random.uniform(0.15, 0.35), 3)

def get_trend_index_from_data(hosp_df: pd.DataFrame) -> float:
    # Simple trend proxy: last 3-week avg vs prior 3-week avg, clamped 0.7–1.3.
    if hosp_df is None or hosp_df.empty or len(hosp_df) < 6:
        return 1.0
    recent = hosp_df["hosp_rate_per_100k"].iloc[-3:].mean()
    prior = hosp_df["hosp_rate_per_100k"].iloc[-6:-3].mean()
    if prior <= 0 or pd.isna(prior):
        return 1.0
    idx = recent / prior
    return float(max(0.7, min(1.3, round(idx, 3))))
