# -*- coding: utf-8 -*-
"""
API Revenue Forecasting Tool
Clear Narrative Version
"""

import streamlit as st
import pandas as pd
from datetime import date
from dateutil.relativedelta import relativedelta
import altair as alt

# -----------------------------
# Configuration
# -----------------------------
DATA_FILE = "2025DailyUsage.csv"

st.set_page_config(
    page_title="API Revenue Forecast",
    layout="wide"
)

# -----------------------------
# Data Loading
# -----------------------------
@st.cache_data
def load_and_prepare_data(file_path):
    df = pd.read_csv(file_path)

    df.columns = df.columns.str.replace('[^A-Za-z0-9_]+', '', regex=True)

    column_mapping = {
        'Date': 'Date',
        'Datedate': 'Date',
        'Service_description': 'Service',
        'Servicedescription': 'Service',
        'SKU_description': 'SKU',
        'SKUdescription': 'SKU',
        'Subtotal': 'Revenue'
    }
    df.rename(columns=column_mapping, inplace=True)

    df['Date'] = pd.to_datetime(df['Date'], errors='coerce')
    df.dropna(subset=['Date', 'Revenue', 'Service', 'SKU'], inplace=True)

    df['YearMonth'] = df['Date'].dt.to_period('M')
    monthly = (
        df.groupby(['YearMonth', 'Service', 'SKU'])['Revenue']
        .sum()
        .reset_index()
    )
    monthly['Date'] = monthly['YearMonth'].dt.to_timestamp()

    return monthly

# -----------------------------
# Forecast Logic
# -----------------------------
def generate_forecast(base_revenue, start_date, mom_growth, variance):
    rows = []
    current = base_revenue

    for i in range(12):
        current *= (1 + mom_growth)
        month = (start_date + relativedelta(months=i)).strftime('%Y-%m')

        rows.append({
            'Month': month,
            'Downside Case ($)': current * (1 - variance),
            'Expected Case ($)': current,
            'Upside Case ($)': current * (1 + variance)
        })

    return pd.DataFrame(rows)

# -----------------------------
# App
# -----------------------------
def app():
    st.title("💰 API Revenue Forecast")
    st.caption("Scenario-based outlook grounded in historical usage")

    with st.spinner("Loading usage data..."):
        df = load_and_prepare_data(DATA_FILE)

    # -----------------------------
    # Sidebar
    # -----------------------------
    st.sidebar.header("1. Data Filters")

    services = sorted(df['Service'].unique())
    selected_services = st.sidebar.multiselect(
        "Service",
        services,
        default=services
    )

    skus = sorted(
        df[df['Service'].isin(selected_services)]['SKU'].unique()
    )
    selected_skus = st.sidebar.multiselect(
        "SKU",
        skus,
        default=skus
    )

    st.sidebar.divider()
    st.sidebar.header("2. Forecast Assumptions")

    mom_growth_pct = st.sidebar.slider(
        "Month-over-Month Growth (%)",
        -5.0, 20.0, 0.5, 0.1
    )

    variance_pct = st.sidebar.slider(
        "Scenario Variance (+/- %)",
        5, 50, 10, 5
    )

    mom_growth = mom_growth_pct / 100
    variance = variance_pct / 100

    # -----------------------------
    # Filter + Aggregate
    # -----------------------------
    df_filt = df[
        (df['Service'].isin(selected_services)) &
        (df['SKU'].isin(selected_skus))
    ]

    df_hist = (
        df_filt.groupby('Date')['Revenue']
        .sum()
        .reset_index()
        .sort_values('Date')
    )

    if df_hist.empty:
        st.warning("No data for selected filters.")
        return

    # -----------------------------
    # Historical Context
    # -----------------------------
    st.subheader("Historical Context")

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Data Range",
        f"{df_hist['Date'].min():%b %Y} → {df_hist['Date'].max():%b %Y}"
    )
    c2.metric("Months Observed", len(df_hist))
    c3.metric(
        "Last Observed Revenue",
        f"${df_hist.iloc[-1]['Revenue']:,.0f}"
    )

    # -----------------------------
    # Forecast Baseline
    # -----------------------------
    baseline_date = df_hist.iloc[-1]['Date']
    baseline_revenue = df_hist.iloc[-1]['Revenue']
    forecast_start = baseline_date + relativedelta(months=1)

    st.subheader("Forecast Baseline")

    b1, b2, b3 = st.columns(3)
    b1.metric("Baseline Month", baseline_date.strftime('%B %Y'))
    b2.metric("Baseline Revenue", f"${baseline_revenue:,.0f}")
    b3.metric("MoM Growth Assumption", f"{mom_growth_pct}%")

    # -----------------------------
    # Forecast
    # -----------------------------
    df_forecast = generate_forecast(
        baseline_revenue,
        forecast_start,
        mom_growth,
        variance
    )

    st.divider()
    st.header("12-Month Revenue Outlook (Scenario-Based)")

    # -----------------------------
    # Chart Prep
    # -----------------------------
    hist_chart = alt.Chart(df_hist).mark_line(
        color='#9aa0a6',
        strokeDash=[6, 4],
        strokeWidth=2
    ).encode(
        x='Date:T',
        y='Revenue:Q',
        tooltip=[
            alt.Tooltip('Date:T', title='Month'),
            alt.Tooltip('Revenue:Q', title='Revenue', format='$,.0f')
        ]
    )

    fc_long = df_forecast.melt(
        id_vars='Month',
        var_name='Scenario',
        value_name='Revenue'
    )
    fc_long['Month'] = pd.to_datetime(fc_long['Month'])

    forecast_chart = alt.Chart(fc_long).mark_line().encode(
        x='Month:T',
        y='Revenue:Q',
        color=alt.Color(
            'Scenario:N',
            scale=alt.Scale(
                domain=[
                    'Downside Case ($)',
                    'Expected Case ($)',
                    'Upside Case ($)'
                ],
                range=['#ff6b6b', '#4dabf7', '#51cf66']
            ),
            legend=alt.Legend(title="Scenario")
        ),
        strokeWidth=alt.condition(
            alt.datum.Scenario == 'Expected Case ($)',
            alt.value(3),
            alt.value(1)
        ),
        opacity=alt.condition(
            alt.datum.Scenario == 'Expected Case ($)',
            alt.value(1),
            alt.value(0.4)
        ),
        tooltip=[
            alt.Tooltip('Month:T', title='Month'),
            alt.Tooltip('Revenue:Q', title='Revenue', format='$,.0f')
        ]
    )

    divider = alt.Chart(
        pd.DataFrame({'x': [forecast_start]})
    ).mark_rule(
        color='white',
        strokeDash=[4, 4],
        opacity=0.6
    ).encode(x='x:T')

    label = alt.Chart(
        pd.DataFrame({
            'x': [forecast_start],
            'y': [df_forecast['Upside Case ($)'].max()],
            'text': ['Forecast Begins']
        })
    ).mark_text(
        align='left',
        dx=6,
        dy=-6,
        color='white'
    ).encode(x='x:T', y='y:Q', text='text:N')

    st.altair_chart(
        hist_chart + forecast_chart + divider + label,
        use_container_width=True
    )

    # -----------------------------
    # Annual Summary
    # -----------------------------
    st.subheader("Annual Scenario Totals")

    totals = df_forecast.sum(numeric_only=True)
    totals_df = pd.DataFrame(
        totals,
        columns=['Total Revenue']
    )

    st.table(totals_df.style.format('${:,.0f}'))

    st.caption(
        f"Assumptions: {mom_growth_pct}% MoM growth · ±{variance_pct}% variance"
    )

    # -----------------------------
    # Monthly Table
    # -----------------------------
    st.subheader("Monthly Forecast Detail")
    st.dataframe(
        df_forecast.set_index('Month')
        .style.format('${:,.0f}'),
        use_container_width=True
    )

# -----------------------------
if __name__ == "__main__":
    app()