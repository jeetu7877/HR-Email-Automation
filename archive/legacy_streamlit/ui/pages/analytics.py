"""Email Analytics page showing strictly factual SQLite metrics."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from config import AppConfig
from database import EmailDatabase
from ui.components import render_empty_state, render_kpi_card, render_page_header
from ui.theme import COLORS


def render_analytics_page(config: AppConfig, db: EmailDatabase) -> None:
    render_page_header(
        title="Email Analytics",
        subtitle="Factual outreach metrics sourced strictly from your SQLite tracking database.",
        right_badge_html='<span class="hc-pill hc-pill-pending">Real Data Only</span>',
    )

    analytics = db.get_analytics_data()
    metrics = analytics["metrics"]
    pending_total = metrics["pending"] + metrics["draft"]
    total_attempts = metrics["sent"] + metrics["failed"]

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card(
            "Total Emails Sent",
            metrics["sent"],
            "Live applications recorded",
            "mail-check",
            COLORS["indigo"],
            "#EEF2FF",
            COLORS["indigo"],
        )
    with c2:
        render_kpi_card(
            "Successful Sends",
            metrics["sent"],
            f"Out of {total_attempts} live attempt(s)",
            "check-circle",
            COLORS["success"],
            COLORS["success_bg"],
            COLORS["success"],
        )
    with c3:
        render_kpi_card(
            "Failed Sends",
            metrics["failed"],
            "Stopped or errored attempts",
            "alert-circle",
            COLORS["error"],
            COLORS["error_bg"],
            COLORS["error"],
        )
    with c4:
        render_kpi_card(
            "Pending Emails",
            pending_total,
            f"{metrics['draft']} draft(s) saved",
            "clock",
            COLORS["warning"],
            COLORS["warning_bg"],
            COLORS["warning"],
        )

    st.caption(
        "Note: HR Connect AI only tracks events available through the Gmail Send API "
        "(Sent, Pending, Draft, Failed). It never fabricates open, reply, or delivery rates."
    )

    left, right = st.columns(2)

    with left:
        with st.container(border=True):
            st.markdown(
                '<div class="hc-card-title">Sending Activity Over Time</div>'
                '<div class="hc-card-sub">Daily live send attempts grouped by outcome</div>',
                unsafe_allow_html=True,
            )
            daily_rows = analytics["daily_activity"]
            if not daily_rows:
                render_empty_state(
                    "bar-chart-3",
                    "No sending activity yet",
                    "Live sends will automatically plot by date once emails are sent.",
                )
            else:
                daily_df = pd.DataFrame(daily_rows)
                chart = (
                    alt.Chart(daily_df)
                    .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
                    .encode(
                        x=alt.X("send_date:N", title="Date"),
                        y=alt.Y("cnt:Q", title="Emails", axis=alt.Axis(tickMinStep=1)),
                        color=alt.Color(
                            "status:N",
                            scale=alt.Scale(
                                domain=["Sent", "Failed"],
                                range=[COLORS["success"], COLORS["error"]],
                            ),
                            legend=alt.Legend(orient="bottom", title=None),
                        ),
                        tooltip=["send_date", "status", "cnt"],
                    )
                    .properties(height=280)
                )
                st.altair_chart(chart, width="stretch")

    with right:
        with st.container(border=True):
            st.markdown(
                '<div class="hc-card-title">Current Outreach Funnel</div>'
                '<div class="hc-card-sub">Real contact status counts</div>',
                unsafe_allow_html=True,
            )
            status_df = pd.DataFrame(
                [
                    {"Status": "Pending", "Count": metrics["pending"]},
                    {"Status": "Draft", "Count": metrics["draft"]},
                    {"Status": "Sent", "Count": metrics["sent"]},
                    {"Status": "Failed", "Count": metrics["failed"]},
                ]
            )
            if status_df["Count"].sum() == 0:
                render_empty_state(
                    "users",
                    "No contacts in pipeline",
                    "Add or import HR contacts to visualize your status breakdown.",
                )
            else:
                bar = (
                    alt.Chart(status_df)
                    .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
                    .encode(
                        x=alt.X("Status:N", sort=["Pending", "Draft", "Sent", "Failed"], title=None),
                        y=alt.Y("Count:Q", title="Contacts", axis=alt.Axis(tickMinStep=1)),
                        color=alt.Color(
                            "Status:N",
                            scale=alt.Scale(
                                domain=["Pending", "Draft", "Sent", "Failed"],
                                range=[COLORS["indigo"], COLORS["warning"], COLORS["success"], COLORS["error"]],
                            ),
                            legend=None,
                        ),
                        tooltip=["Status", "Count"],
                    )
                    .properties(height=280)
                )
                st.altair_chart(bar, width="stretch")

    with st.container(border=True):
        st.markdown(
            '<div class="hc-card-title">Company-Wise Outreach</div>'
            '<div class="hc-card-sub">Top 25 companies by total contacts imported</div>',
            unsafe_allow_html=True,
        )
        comp_rows = analytics["company_breakdown"]
        if not comp_rows:
            render_empty_state(
                "building",
                "No company breakdown yet",
                "Import your HR contacts list to compare outreach across companies.",
            )
        else:
            comp_df = pd.DataFrame(comp_rows)
            melted = comp_df.melt(
                id_vars=["company_name"],
                value_vars=["sent_count", "pending_count", "draft_count", "failed_count"],
                var_name="Metric",
                value_name="Count",
            )
            label_map = {
                "sent_count": "Sent",
                "pending_count": "Pending",
                "draft_count": "Draft",
                "failed_count": "Failed",
            }
            melted["Metric"] = melted["Metric"].map(label_map)
            comp_chart = (
                alt.Chart(melted)
                .mark_bar(cornerRadiusEnd=4)
                .encode(
                    y=alt.Y("company_name:N", title=None, sort="-x"),
                    x=alt.X("Count:Q", title="Contacts", axis=alt.Axis(tickMinStep=1)),
                    color=alt.Color(
                        "Metric:N",
                        scale=alt.Scale(
                            domain=["Sent", "Pending", "Draft", "Failed"],
                            range=[COLORS["success"], COLORS["indigo"], COLORS["warning"], COLORS["error"]],
                        ),
                        legend=alt.Legend(orient="bottom", title=None),
                    ),
                    tooltip=["company_name", "Metric", "Count"],
                )
                .properties(height=max(240, min(600, len(comp_rows) * 28)))
            )
            st.altair_chart(comp_chart, width="stretch")
            st.dataframe(
                comp_df.rename(
                    columns={
                        "company_name": "Company",
                        "total_count": "Total",
                        "sent_count": "Sent",
                        "pending_count": "Pending",
                        "draft_count": "Draft",
                        "failed_count": "Failed",
                    }
                ),
                width="stretch",
                hide_index=True,
            )
