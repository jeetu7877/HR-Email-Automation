"""HR Connect AI — Desktop Horizontal Navbar + Mobile Slide-In Hamburger Drawer."""

from __future__ import annotations

import hmac
import html
import os

import streamlit as st

from config import APP_NAME, load_config
from database import EmailDatabase
from gmail_auth import disconnect_gmail, get_auth_status
from ui.pages.analytics import render_analytics_page
from ui.pages.composer import render_composer_page
from ui.pages.contacts import render_contacts_page
from ui.pages.dashboard import render_dashboard_page
from ui.pages.preview import render_preview_page
from ui.pages.profile import render_profile_page
from ui.pages.resume_library import render_resume_library_page
from ui.pages.send_center import render_send_center_page
from ui.pages.sent_emails import render_sent_emails_page
from ui.pages.settings import render_settings_page
from ui.theme import gmail_logo_svg, icon_svg, inject_design_system

st.set_page_config(
    page_title=f"{APP_NAME} — Career Outreach CRM",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

PILL_TO_PAGE = {
    "Home": "Home",
    "Contacts": "HR Contacts",
    "Resumes": "Resume Library",
    "Composer": "Email Composer",
    "Preview": "Email Preview",
    "Send Center": "Send Center",
    "Sent Emails": "Sent Emails",
    "Analytics": "Email Analytics",
    "Settings": "Settings",
}
PAGE_TO_PILL = {v: k for k, v in PILL_TO_PAGE.items()}

ALL_PAGES = [
    *PILL_TO_PAGE.values(),
    "Resume & Profile",
]

DRAWER_LINKS = [
    ("Dashboard (Home)", "Home"),
    ("HR Contacts", "HR Contacts"),
    ("Resume Library", "Resume Library"),
    ("Email Composer", "Email Composer"),
    ("Email Preview", "Email Preview"),
    ("Send Center", "Send Center"),
    ("Sent Emails", "Sent Emails"),
    ("Email Analytics", "Email Analytics"),
    ("Resume & Profile", "Resume & Profile"),
    ("Settings", "Settings"),
]

PAGE_ALIASES = {"Dashboard": "Home"}


def _resolve_page_name(raw_name: str) -> str:
    return PAGE_ALIASES.get(raw_name, raw_name)


@st.dialog("Help & Support")
def _show_help_dialog() -> None:
    st.markdown(
        """
        **Quick Setup Checklist**
        1. **Profile & Resume:** Add your LinkedIn, GitHub, and LeetCode `https://` URLs and upload at least one PDF resume in **Resumes**.
        2. **Contacts:** Import CSV/Excel/PDF or add contacts with optional dedicated per-company PDFs.
        3. **Composer & Preview:** Personalize drafts and explicitly click **APPROVE EMAIL** (nothing sends automatically).
        4. **Send Center:** Authorize Gmail via OAuth 2.0, send **1 Test Email** to your own inbox, then launch your approved campaign.
        """
    )


def _go_to_page(page: str) -> None:
    canonical = _resolve_page_name(page)
    st.session_state["active_page"] = canonical
    st.session_state["nav_pills"] = PAGE_TO_PILL.get(canonical)
    st.session_state["mobile_drawer_open"] = False


def _on_nav_pill_change() -> None:
    selected = st.session_state.get("nav_pills")
    if selected in PILL_TO_PAGE:
        st.session_state["active_page"] = PILL_TO_PAGE[selected]
        st.session_state["mobile_drawer_open"] = False
    else:
        st.session_state["nav_pills"] = PAGE_TO_PILL.get(
            st.session_state.get("active_page", "Home")
        )


def _toggle_mobile_drawer() -> None:
    st.session_state["mobile_drawer_open"] = not st.session_state.get("mobile_drawer_open", False)


def _logout_gmail(config) -> None:
    disconnect_gmail(config.token_path)
    st.session_state.pop("send_job", None)
    st.session_state["mobile_drawer_open"] = False


def _render_top_navbar(config, db: EmailDatabase, auth: dict, active_page: str) -> None:
    metrics = db.get_dashboard_metrics()
    alert_count = metrics["failed"]

    if "nav_pills" not in st.session_state:
        st.session_state["nav_pills"] = PAGE_TO_PILL.get(active_page, "Home")
    else:
        expected_pill = PAGE_TO_PILL.get(active_page)
        if st.session_state["nav_pills"] != expected_pill and expected_pill is not None:
            if st.session_state.get("_synced_active_page") != active_page:
                st.session_state["nav_pills"] = expected_pill
        elif expected_pill is None:
            st.session_state["nav_pills"] = None
    st.session_state["_synced_active_page"] = active_page

    with st.container(key="site_navbar"):
        c_brand, c_center, c_right = st.columns([1.6, 5.8, 1.95])

        with c_brand:
            st.markdown(
                f"""
                <div class="hc-nav-brand">
                    <div class="hc-brand-mark">{icon_svg("send", 16, "#FFFFFF")}</div>
                    <div style="min-width:0;">
                        <div class="hc-brand-name">{html.escape(APP_NAME)}</div>
                        <div class="hc-brand-tag">Career Outreach CRM</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with c_center:
            st.pills(
                "Navigation",
                options=list(PILL_TO_PAGE.keys()),
                selection_mode="single",
                label_visibility="collapsed",
                key="nav_pills",
                on_change=_on_nav_pill_change,
            )

        with c_right:
            rc1, rc2 = st.columns([1.35, 0.9])
            with rc1:
                if auth.get("authenticated"):
                    pill_html = (
                        f'<span class="hc-top-pill">{gmail_logo_svg(14)}'
                        '<span>Connected</span><span class="hc-dot hc-dot-green"></span></span>'
                    )
                else:
                    pill_html = (
                        f'<span class="hc-top-pill hc-top-pill-warn">{gmail_logo_svg(14)}'
                        '<span>Offline</span></span>'
                    )
                badge = f'<span class="hc-bell-badge">{alert_count}</span>' if alert_count > 0 else ""
                st.markdown(
                    f'<div class="hc-nav-right-wrap">{pill_html}'
                    f'<div class="hc-top-bell">{icon_svg("bell", 14, "#475569")}{badge}</div></div>',
                    unsafe_allow_html=True,
                )
            with rc2:
                # Desktop direct Profile button (hidden on mobile <= 767px)
                st.button(
                    "Profile",
                    key="nav_menu_btn",
                    type="primary" if active_page == "Resume & Profile" else "secondary",
                    width="stretch",
                    on_click=_go_to_page,
                    args=("Resume & Profile",),
                )
                # Mobile-only hamburger button (hidden on desktop >= 768px)
                st.button(
                    "☰",
                    key="mobile_hamburger_btn",
                    on_click=_toggle_mobile_drawer,
                )

    # Full-height mobile slide-in navigation drawer
    if st.session_state.get("mobile_drawer_open", False):
        with st.container(key="mobile_nav_drawer"):
            mh1, mh2 = st.columns([3, 1])
            mh1.markdown(
                f"""
                <div class="hc-nav-brand" style="padding:2px 0 10px 0;">
                    <div class="hc-brand-mark">{icon_svg("send", 16, "#FFFFFF")}</div>
                    <div>
                        <div class="hc-brand-name">{html.escape(APP_NAME)}</div>
                        <div class="hc-brand-tag" style="display:block !important;">Career Outreach CRM</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            mh2.button("✕ Close", key="mobile_drawer_close", width="stretch", on_click=_toggle_mobile_drawer)

            st.divider()
            for lbl, target in DRAWER_LINKS:
                st.button(
                    lbl,
                    key=f"mdrw_{target.replace(' ', '_')}",
                    type="primary" if active_page == target else "secondary",
                    width="stretch",
                    on_click=_go_to_page,
                    args=(target,),
                )

            st.divider()
            if auth.get("authenticated"):
                st.markdown(
                    f'<span class="hc-pill hc-pill-sent">{gmail_logo_svg(14)}'
                    f'<span>Connected · {html.escape(auth.get("email") or "OAuth")}</span></span>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f'<span class="hc-pill hc-pill-draft">{gmail_logo_svg(14)}<span>Gmail Not Connected</span></span>',
                    unsafe_allow_html=True,
                )
            st.markdown(
                f"<div style='margin:10px 0;font-size:13.5px;'><strong>{html.escape(config.sender_name)}</strong> · "
                f"<span style='color:#64748B;'>{html.escape(config.sender_institution)}</span></div>",
                unsafe_allow_html=True,
            )
            if auth.get("authenticated"):
                st.button("Logout Gmail", key="mdrw_logout", width="stretch", on_click=_logout_gmail, args=(config,))


def _render_footer(config) -> None:
    with st.container(key="site_footer"):
        f1, f2, f3 = st.columns([1.8, 1, 1])

        with f1:
            st.markdown(
                f"""
                <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;">
                    <div class="hc-brand-mark" style="width:32px;height:32px;">{icon_svg("send", 15, "#FFFFFF")}</div>
                    <div>
                        <div style="font-size:15px;font-weight:700;color:#FFFFFF;line-height:1.15;">{html.escape(APP_NAME)}</div>
                        <div style="font-size:11px;color:#94A3B8;">Career Outreach CRM</div>
                    </div>
                </div>
                <div style="font-size:12.5px;color:#94A3B8;max-width:360px;line-height:1.55;">
                    Manage HR contacts, role-specific PDF resumes, and personalized internship outreach securely with Gmail API OAuth 2.0.
                </div>
                """,
                unsafe_allow_html=True,
            )

        with f2:
            st.markdown("<h4>Quick Links</h4>", unsafe_allow_html=True)
            for page_label, target_page in [
                ("Home", "Home"),
                ("HR Contacts", "HR Contacts"),
                ("Email Composer", "Email Composer"),
                ("Sent Emails", "Sent Emails"),
            ]:
                st.button(
                    page_label,
                    key=f"ft_{target_page.replace(' ', '_')}",
                    width="stretch",
                    on_click=_go_to_page,
                    args=(target_page,),
                )

        with f3:
            st.markdown("<h4>Account</h4>", unsafe_allow_html=True)
            st.button("Resume & Profile", key="ft_profile", width="stretch", on_click=_go_to_page, args=("Resume & Profile",))
            st.button("Settings", key="ft_settings", width="stretch", on_click=_go_to_page, args=("Settings",))
            if st.button("Help & Support", key="ft_help", width="stretch"):
                _show_help_dialog()

        st.markdown(
            """
            <div class="hc-footer-bottom">
                <span>© 2027 HR Connect AI. All rights reserved.</span>
                <span>Made for smarter career outreach.</span>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _check_app_password_gate() -> bool:
    """Optional login gate activated whenever APP_PASSWORD env var is set (recommended on public hosts)."""
    expected = os.getenv("APP_PASSWORD", "")
    if not expected:
        return True
    if st.session_state.get("_app_authed") is True:
        return True
    st.markdown(
        f"""
        <div style="max-width:400px;margin:72px auto 18px auto;text-align:center;">
            <div style="width:46px;height:46px;border-radius:12px;margin:0 auto 12px auto;
                background:linear-gradient(135deg,#003B3B 0%,#079B91 45%,#5638F5 100%);
                display:flex;align-items:center;justify-content:center;">
                {icon_svg("send", 22, "#FFFFFF")}
            </div>
            <h1 style="font-size:22px;font-weight:800;color:#111827;margin:0;">{html.escape(APP_NAME)}</h1>
            <p style="font-size:13px;color:#64748B;margin:6px 0 0 0;">Enter your access password to continue.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        with st.container(border=True):
            pwd = st.text_input("Access Password", type="password", placeholder="Enter APP_PASSWORD", key="_app_pwd_in")
            if st.button("Sign In", type="primary", width="stretch", key="_app_pwd_btn"):
                if hmac.compare_digest(pwd, expected):
                    st.session_state["_app_authed"] = True
                    st.rerun()
                else:
                    st.error("Incorrect password.")
    return False


def main() -> None:
    inject_design_system()
    if not _check_app_password_gate():
        return
    config = load_config()
    db = EmailDatabase(config.database_path)
    auth = get_auth_status(config.credentials_path, config.token_path)

    current = _resolve_page_name(st.session_state.get("active_page", "Home"))
    if current not in ALL_PAGES:
        current = "Home"
    st.session_state["active_page"] = current
    active_page = current

    _render_top_navbar(config, db, auth, active_page)

    with st.container(key="site_main"):
        if active_page == "Home":
            render_dashboard_page(config, db)
        elif active_page == "HR Contacts":
            render_contacts_page(config, db)
        elif active_page == "Resume Library":
            render_resume_library_page(config, db)
        elif active_page == "Email Composer":
            render_composer_page(config, db)
        elif active_page == "Email Preview":
            render_preview_page(config, db)
        elif active_page == "Send Center":
            render_send_center_page(config, db)
        elif active_page == "Sent Emails":
            render_sent_emails_page(config, db)
        elif active_page == "Email Analytics":
            render_analytics_page(config, db)
        elif active_page == "Resume & Profile":
            render_profile_page(config, db)
        elif active_page == "Settings":
            render_settings_page(config, db)

    _render_footer(config)


if __name__ == "__main__":
    main()
