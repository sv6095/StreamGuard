"""
StreamGuard Dashboard
---------------------
Interactive Streamlit dashboard to explore curated fraud analytics data.

The app expects a Parquet dataset that matches the schema emitted by the Spark
job in `Code Files/a.py`. Point `STREAMGUARD_DATA_PATH` to the parquet
directory (local or s3://) before launching, or supply a path via the sidebar.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from typing import Dict, Optional

import pandas as pd
import plotly.express as px
import streamlit as st

try:
    import google.generativeai as genai
except ImportError:  # Optional dependency
    genai = None


DEFAULT_DATA_PATH = os.getenv(
    "STREAMGUARD_DATA_PATH", "data/final.parquet"
)
DEFAULT_GEMINI_MODEL = os.getenv("STREAMGUARD_GEMINI_MODEL", "gemini-1.5-flash")


@st.cache_data(show_spinner=False)
def load_dataset(
    source: str, storage_options: Optional[Dict[str, str]] = None
) -> pd.DataFrame:
    """
    Load the curated dataset from local disk or S3.

    Using pandas keeps the code lightweight while still supporting parquet
    partition directories. `storage_options` can include the typical keys used
    by fsspec (AWS credentials, session tokens, custom endpoints, etc.).
    """
    storage_options = storage_options or {}

    df = pd.read_parquet(source, storage_options=storage_options)
    if "event_ts" not in df.columns:
        # Combine date & time text columns so downstream filtering always works.
        trans_date = df.get("trans_date")
        trans_time = df.get("trans_time")
        if trans_date is not None and trans_time is not None:
            df["event_ts"] = pd.to_datetime(
                trans_date.str.cat(trans_time, sep=" "),
                errors="coerce",
            )
        elif "unix_time" in df.columns:
            df["event_ts"] = pd.to_datetime(df["unix_time"], unit="s")
        else:
            df["event_ts"] = pd.Timestamp.utcnow()

    if "amt" in df.columns:
        df["amt"] = pd.to_numeric(df["amt"], errors="coerce")

    if "is_fraud" in df.columns:
        df["is_fraud"] = df["is_fraud"].astype("Int64")

    if "cc_num" in df.columns and "upc" not in df.columns:
        df["upc"] = df["cc_num"]

    return df


def sidebar_filters() -> Dict[str, pd.Series]:
    """Collect filter inputs and return boolean masks."""
    st.sidebar.header("Filters")

    data_source = st.sidebar.text_input("Data source", DEFAULT_DATA_PATH)

    storage_options: Dict[str, str] = {}
    if data_source.startswith("s3://"):
        st.sidebar.caption(
            "Set `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` in the environment "
            "or supply temporary credentials below."
        )
        access_key = st.sidebar.text_input("AWS access key", type="password")
        secret_key = st.sidebar.text_input("AWS secret key", type="password")
        session_token = st.sidebar.text_input(
            "AWS session token (optional)", type="password"
        )
        if access_key and secret_key:
            storage_options.update(
                {
                    "key": access_key,
                    "secret": secret_key,
                }
            )
            if session_token:
                storage_options["token"] = session_token

    if st.sidebar.button("Reload data", type="primary"):
        st.cache_data.clear()

    df_filtered = load_dataset(data_source, storage_options=storage_options)

    # Date range filter
    min_ts = df_filtered["event_ts"].min()
    max_ts = df_filtered["event_ts"].max()
    default_start = (max_ts - timedelta(days=7)).date() if pd.notna(max_ts) else None
    default_end = max_ts.date() if pd.notna(max_ts) else None

    date_range = st.sidebar.date_input(
        "Transaction window",
        value=(
            default_start or datetime.utcnow().date(),
            default_end or datetime.utcnow().date(),
        ),
    )
    mask = pd.Series(True, index=df_filtered.index)
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start, end = date_range
        mask &= (
            df_filtered["event_ts"].dt.date.between(start, end)
        )

    # Status filter (fraud vs genuine)
    if "status" in df_filtered.columns:
        selected_status = st.sidebar.multiselect(
            "Status", df_filtered["status"].dropna().unique().tolist()
        )
        if selected_status:
            mask &= df_filtered["status"].isin(selected_status)
    elif "is_fraud" in df_filtered.columns:
        status_map = {1: "fraud", 0: "genuine"}
        df_filtered["status"] = (
            df_filtered["is_fraud"].map(status_map).fillna("unknown")
        )

    # Geography filter
    if "state" in df_filtered.columns:
        states = df_filtered["state"].dropna().unique().tolist()
        selected_states = st.sidebar.multiselect("State", states)
        if selected_states:
            mask &= df_filtered["state"].isin(selected_states)

    return {
        "data_source": data_source,
        "storage_options": storage_options,
        "mask": mask,
        "data": df_filtered,
    }


def kpi_section(df: pd.DataFrame):
    """Display high-level KPIs."""
    total_transactions = int(df.shape[0])
    fraud_count = int(df[df["status"] == "fraud"].shape[0])
    fraud_rate = (fraud_count / total_transactions * 100) if total_transactions else 0
    avg_amt = df["amt"].mean() if "amt" in df.columns else 0
    avg_distance = df["distance"].mean() if "distance" in df.columns else 0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Transactions", f"{total_transactions:,}")
    col2.metric("Fraud cases", f"{fraud_count:,}", f"{fraud_rate:.1f}% rate")
    col3.metric("Avg amount (INR)", f"{avg_amt:,.2f}")
    col4.metric("Avg UPC-to-merchant km", f"{avg_distance:,.1f}")


def charts(df: pd.DataFrame):
    """Render the primary visualizations."""
    if "event_ts" in df.columns:
        time_series = (
            df.set_index("event_ts")
            .resample("1H")["cc_num"]
            .count()
            .rename("transactions")
            .reset_index()
        )
        st.subheader("Transaction Volume (Hourly)")
        st.plotly_chart(
            px.area(
                time_series,
                x="event_ts",
                y="transactions",
                labels={"event_ts": "Timestamp", "transactions": "Count"},
            ),
            use_container_width=True,
        )

    if {"state", "status"}.issubset(df.columns):
        st.subheader("Fraud vs Genuine by State")
        state_breakdown = (
            df.groupby(["state", "status"])
            .size()
            .reset_index(name="count")
        )
        st.plotly_chart(
            px.bar(
                state_breakdown,
                x="state",
                y="count",
                color="status",
                barmode="group",
            ),
            use_container_width=True,
        )

    if {"category", "amt"}.issubset(df.columns):
        st.subheader("Top Categories by Spend")
        category_summary = (
            df.groupby("category")["amt"]
            .sum()
            .reset_index()
            .sort_values("amt", ascending=False)
            .head(10)
        )
        st.plotly_chart(
            px.bar(
                category_summary,
                x="amt",
                y="category",
                orientation="h",
            ),
            use_container_width=True,
        )

    if {"lat", "long"}.issubset(df.columns):
        st.subheader("Transaction Map")
        map_data = df[["lat", "long", "status", "amt"]].dropna().copy()
        st.map(map_data.rename(columns={"long": "lon"}))


def gemini_insights(df: pd.DataFrame):
    """Generate a natural-language brief using Gemini."""
    st.subheader("Gemini Insights")

    if genai is None:
        st.info(
            "Install `google-generativeai` and restart the app to enable AI insights."
        )
        return

    api_key = os.getenv("GEMINI_API_KEY") or st.text_input(
        "Gemini API Key", type="password", help="Create one at ai.google.dev"
    )
    model_name = st.selectbox(
        "Model",
        options=[
            DEFAULT_GEMINI_MODEL,
            "gemini-1.5-pro",
            "gemini-1.5-flash",
        ],
        index=0,
    )
    sample_limit = st.slider(
        "Rows to summarize", min_value=10, max_value=200, value=50, step=10
    )

    disabled = not api_key
    if st.button("Generate AI summary", disabled=disabled):
        if not api_key:
            st.warning("API key required.")
            return

        with st.spinner("Calling Gemini..."):
            summary_df = (
                df.nlargest(sample_limit, "amt")
                if "amt" in df.columns
                else df.head(sample_limit)
            )
            record_subset = summary_df[
                [
                    col
                    for col in [
                        "event_ts",
                        "upc",
                        "state",
                        "category",
                        "amt",
                        "status",
                        "distance",
                    ]
                    if col in summary_df.columns
                ]
            ]

            if record_subset.empty:
                st.info("No rows available for Gemini to summarize.")
                return

            payload = json.dumps(
                record_subset.to_dict(orient="records"),
                default=str,
            )
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel(model_name)
            prompt = (
                "You are a fraud-analytics copilot. Summarize the following "
                "transactions, highlighting anomalies, risky geographies, and "
                "recommended follow-ups. Keep it under 150 words."
            )
            response = model.generate_content([prompt, payload])
            st.success("Insight generated")
            st.markdown(response.text)


def details_table(df: pd.DataFrame):
    """Show the raw records for analyst drill-down."""
    st.subheader("Transaction Detail")
    default_cols = [
        col
        for col in [
            "event_ts",
            "upc",
            "category",
            "merchant",
            "state",
            "amt",
            "status",
            "distance",
            "avg_transaction_amt",
        ]
        if col in df.columns
    ]
    st.dataframe(
        df.rename(columns={"upc": "Unified Payment Credential"})[
            default_cols
        ].sort_values("event_ts", ascending=False),
        use_container_width=True,
    )


def main():
    st.set_page_config(
        page_title="StreamGuard Command Center",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.title("StreamGuard Dashboard")
    st.caption(
        "Monitor live fraud signals generated by the Spark streaming job. "
        "Select a time window or geography from the sidebar to focus the view."
    )

    filters = sidebar_filters()
    df = filters["data"][filters["mask"]].copy()

    if df.empty:
        st.warning(
            "No records available for the selected filters. "
            "Try widening the window or removing filters."
        )
        return

    kpi_section(df)
    charts(df)
    gemini_insights(df)
    details_table(df)


if __name__ == "__main__":
    main()


