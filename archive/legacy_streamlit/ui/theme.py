"""Fully responsive, zero-overlap SaaS website design system for HR Connect AI."""

from __future__ import annotations

import streamlit as st

COLORS = {
    "teal_dark": "#003B3B",
    "teal_deep": "#002F35",
    "teal_active": "#079B91",
    "bg": "#F6F7FC",
    "card": "#FFFFFF",
    "primary": "#5638F5",
    "secondary": "#7657FF",
    "purple_light": "#F0EDFF",
    "indigo": "#5638F5",
    "indigo_light": "#EEF2FF",
    "blue": "#2563EB",
    "blue_light": "#EFF6FF",
    "success": "#16A36A",
    "success_bg": "#ECFDF5",
    "warning": "#F59E0B",
    "warning_bg": "#FFFBEB",
    "danger": "#EF4444",
    "danger_bg": "#FEF2F2",
    "error": "#EF4444",
    "error_bg": "#FEF2F2",
    "text": "#111827",
    "nav_text": "#334155",
    "muted": "#64748B",
    "border": "#E5E7EB",
    "footer_bg": "#111827",
}

LUCIDE_ICONS = {
    "home": '<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    "folder-kanban": '<path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2Z"/>',
    "pen-line": '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
    "eye": '<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
    "send": '<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>',
    "mail-check": '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
    "bar-chart-3": '<path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
    "file-text": '<path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/><polyline points="14 2 14 8 20 8"/><line x1="16" x2="8" y1="13" y2="13"/><line x1="16" x2="8" y1="17" y2="17"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "alert-triangle": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><line x1="12" x2="12" y1="9" y2="13"/><line x1="12" x2="12.01" y1="17" y2="17"/>',
    "alert-circle": '<circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/>',
    "check-circle": '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
    "mail": '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
    "log-out": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" x2="9" y1="12" y2="12"/>',
    "building": '<rect width="16" height="20" x="4" y="2" rx="2"/><path d="M9 22v-4h6v4"/><path d="M8 6h.01M16 6h.01M12 6h.01M12 10h.01M16 10h.01M8 10h.01M12 14h.01M16 14h.01M8 14h.01"/>',
    "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    "list": '<line x1="8" x2="21" y1="6" y2="6"/><line x1="8" x2="21" y1="12" y2="12"/><line x1="8" x2="21" y1="18" y2="18"/><line x1="3" x2="3.01" y1="6" y2="6"/><line x1="3" x2="3.01" y1="12" y2="12"/><line x1="3" x2="3.01" y1="18" y2="18"/>',
    "user": '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "paperclip": '<path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/>',
}


def icon_svg(name: str, size: int = 16, color: str = "currentColor") -> str:
    body = LUCIDE_ICONS.get(name, LUCIDE_ICONS["mail"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        f'stroke-linecap="round" stroke-linejoin="round" '
        f'style="flex-shrink:0;display:inline-block;vertical-align:middle;">{body}</svg>'
    )


def gmail_logo_svg(size: int = 24) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 48 48" '
        f'style="flex-shrink:0;display:inline-block;vertical-align:middle;">'
        '<path fill="#4CAF50" d="M45 16.2l-5 2.75-5 4.75V40h7c1.657 0 3-1.343 3-3V16.2z"/>'
        '<path fill="#1E88E5" d="M3 16.2l3.614 1.71L13 23.7V40H6c-1.657 0-3-1.343-3-3V16.2z"/>'
        '<polygon fill="#E53935" points="35,11.2 24,19.45 13,11.2 12,17 13,23.7 24,31.95 35,23.7 36,17"/>'
        '<path fill="#C62828" d="M3 12.298V16.2l10 7.5V11.2L9.876 8.859C9.132 8.301 8.228 8 7.298 8 4.924 8 3 9.924 3 12.298z"/>'
        '<path fill="#FBC02D" d="M45 12.298V16.2l-10 7.5V11.2l3.124-2.341C38.868 8.301 39.772 8 40.702 8 43.076 8 45 9.924 45 12.298z"/>'
        '</svg>'
    )


def inject_design_system() -> None:
    """Zero-negative-margin, box-sizing-safe, fully responsive website stylesheet."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        :root {
            --bg: #F6F7FC;
            --card: #FFFFFF;
            --primary: #5638F5;
            --secondary: #7657FF;
            --teal: #003B3B;
            --teal-active: #079B91;
            --purple-light: #EEF2FF;
            --success: #16A36A;
            --warning: #F59E0B;
            --danger: #EF4444;
            --text: #111827;
            --nav-text: #334155;
            --muted: #64748B;
            --border: #E5E7EB;
            --footer-bg: #111827;
        }

        *, *::before, *::after {
            box-sizing: border-box !important;
        }

        html, body, .stApp {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
            background-color: var(--bg) !important;
            color: var(--text) !important;
            margin: 0 !important;
            padding: 0 !important;
            overflow-x: hidden !important;
            max-width: 100vw !important;
        }

        /* Never show Material icon ligature text leaks inside custom-styled buttons */
        [data-testid="stIconMaterial"] {
            font-size: 16px !important;
            line-height: 1 !important;
        }

        /* Hide Streamlit left sidebar & default chrome completely */
        section[data-testid="stSidebar"],
        [data-testid="stSidebarCollapsedControl"],
        [data-testid="stSidebarCollapseButton"],
        [data-testid="collapsedControl"],
        header[data-testid="stHeader"],
        #MainMenu,
        footer,
        [data-testid="stDeployButton"],
        [data-testid="stDecoration"] {
            display: none !important;
            width: 0 !important;
            height: 0 !important;
        }

        /* Full-width flex-column page shell: Navbar -> Main (flex:1) -> Footer at BOTTOM */
        .stMain,
        section[data-testid="stMain"] {
            width: 100% !important;
            min-height: 100vh !important;
            display: flex !important;
            flex-direction: column !important;
            overflow-x: hidden !important;
        }
        .block-container,
        [data-testid="stMainBlockContainer"] {
            width: 100% !important;
            max-width: 100% !important;
            min-height: 100vh !important;
            margin: 0 !important;
            padding: 0 !important;
            flex: 1 0 auto !important;
            display: flex !important;
            flex-direction: column !important;
        }
        [data-testid="stMainBlockContainer"] > div,
        [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"],
        [data-testid="stMainBlockContainer"] > [data-testid="stLayoutWrapper"] {
            min-height: 100vh !important;
            display: flex !important;
            flex-direction: column !important;
            flex: 1 0 auto !important;
            gap: 0 !important;
        }
        /* Push footer wrapper flush to viewport bottom on every short page */
        [data-testid="stMainBlockContainer"] [data-testid="stLayoutWrapper"]:has(.st-key-site_footer),
        [data-testid="stMainBlockContainer"] [data-testid="stElementContainer"]:has(.st-key-site_footer),
        .st-key-site_footer {
            margin-top: auto !important;
        }

        /* ================= FIXED TOP NAVBAR (STAYS PINNED WHILE SCROLLING!) ================= */
        .st-key-site_navbar {
            position: fixed !important;
            top: 0 !important;
            left: 0 !important;
            right: 0 !important;
            z-index: 1000 !important;
            width: 100% !important;
            background: #FFFFFF !important;
            border-bottom: 1px solid #E5E7EB !important;
            box-shadow: 0 2px 8px rgba(17, 24, 39, 0.06) !important;
            padding: 12px 32px !important;
            margin: 0 !important;
        }
        .st-key-site_navbar > [data-testid="stVerticalBlock"] {
            max-width: 1500px !important;
            margin: 0 auto !important;
            gap: 0 !important;
        }
        .st-key-site_navbar [data-testid="stHorizontalBlock"] {
            align-items: center !important;
            gap: 12px !important;
            flex-wrap: nowrap !important;
        }
        .st-key-site_navbar [data-testid="stColumn"] {
            min-width: 0 !important;
        }
        .st-key-site_navbar [data-testid="stElementContainer"] {
            margin: 0 !important;
        }

        /* Brand logo block */
        .hc-nav-brand {
            display: flex;
            align-items: center;
            gap: 10px;
            min-width: 0;
            white-space: nowrap;
        }
        .hc-brand-mark {
            width: 34px;
            height: 34px;
            border-radius: 9px;
            background: linear-gradient(135deg, #003B3B 0%, #079B91 45%, #5638F5 100%);
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }
        .hc-brand-name {
            font-size: 15px;
            font-weight: 800;
            color: #111827;
            line-height: 1.15;
            letter-spacing: -0.02em;
        }
        .hc-brand-tag {
            font-size: 10px;
            font-weight: 500;
            color: #64748B;
            line-height: 1.15;
        }

        /* Center horizontal pills nav — native flex-wrap, ZERO overlap! */
        .st-key-nav_pills {
            width: 100% !important;
            display: flex !important;
            justify-content: center !important;
        }
        .st-key-nav_pills [data-testid="stButtonGroup"] {
            display: flex !important;
            flex-wrap: wrap !important;
            justify-content: center !important;
            gap: 4px !important;
            width: 100% !important;
        }
        .st-key-nav_pills [data-testid="stButtonGroup"] button {
            height: 34px !important;
            min-height: 34px !important;
            padding: 0 11px !important;
            border-radius: 8px !important;
            border: 1px solid transparent !important;
            background: transparent !important;
            color: #334155 !important;
            font-size: 12.8px !important;
            font-weight: 500 !important;
            white-space: nowrap !important;
            flex-shrink: 0 !important;
            box-shadow: none !important;
            transition: background-color 0.14s ease, color 0.14s ease !important;
        }
        .st-key-nav_pills [data-testid="stButtonGroup"] button p {
            color: inherit !important;
            font-size: 12.8px !important;
            font-weight: inherit !important;
            margin: 0 !important;
            white-space: nowrap !important;
        }
        .st-key-nav_pills [data-testid="stButtonGroup"] button:hover {
            background: #EEF2FF !important;
            color: #5638F5 !important;
        }
        .st-key-nav_pills [data-testid="stButtonGroup"] button[kind="pillsActive"],
        .st-key-nav_pills [data-testid="stButtonGroup"] button[aria-pressed="true"],
        .st-key-nav_pills [data-testid="stButtonGroup"] button[aria-selected="true"] {
            background: #EEF2FF !important;
            color: #5638F5 !important;
            border-color: #C7D2FE !important;
            font-weight: 600 !important;
        }

        /* Right navbar area: Gmail pill + Bell + Account button */
        .hc-nav-right-wrap {
            display: flex;
            align-items: center;
            justify-content: flex-end;
            gap: 8px;
            flex-wrap: nowrap;
            min-width: 0;
        }
        .hc-top-pill {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: #ECFDF5;
            border: 1px solid #BBF7D0;
            color: #065F46;
            padding: 5px 10px;
            border-radius: 999px;
            font-size: 11.5px;
            font-weight: 600;
            white-space: nowrap;
            flex-shrink: 0;
        }
        .hc-top-pill-warn {
            background: #FFFBEB;
            border-color: #FDE68A;
            color: #92400E;
        }
        .hc-top-bell {
            position: relative;
            width: 32px;
            height: 32px;
            border-radius: 50%;
            background: #F8FAFC;
            border: 1px solid #E5E7EB;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }
        .hc-bell-badge {
            position: absolute;
            top: -3px;
            right: -3px;
            min-width: 15px;
            height: 15px;
            border-radius: 999px;
            background: #EF4444;
            color: #FFFFFF;
            font-size: 9px;
            font-weight: 700;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 0 3px;
        }

        /* Account & Menu slide-down drawer directly under navbar */
        .st-key-account_drawer {
            width: 100% !important;
            background: #FFFFFF !important;
            border-bottom: 1px solid #E5E7EB !important;
            padding: 14px 32px !important;
            box-shadow: 0 6px 18px rgba(17, 24, 39, 0.06) !important;
        }
        .st-key-account_drawer > [data-testid="stVerticalBlock"] {
            max-width: 1500px !important;
            margin: 0 auto !important;
            gap: 10px !important;
        }

        /* Fix Streamlit's default margin-bottom:-16px on stMarkdownContainer which collapses CSS Grid row tracks & causes card/input overlaps! */
        .st-key-site_main [data-testid="stMarkdownContainer"],
        .st-key-site_footer [data-testid="stMarkdownContainer"] {
            margin-bottom: 0 !important;
        }
        .st-key-site_main [data-testid="stMarkdownContainer"] p {
            margin-bottom: 4px !important;
        }
        .st-key-site_main [data-testid="stMarkdownContainer"] p:last-child {
            margin-bottom: 0 !important;
        }

        /* Remove ugly double inner border on st.form inside bordered cards */
        .stMain [data-testid="stForm"] {
            border: none !important;
            padding: 0 !important;
            background: transparent !important;
            box-shadow: none !important;
        }

        /* ================= MAIN CONTENT AREA (flex: 1, max 1500px, clears fixed navbar) ================= */
        .st-key-site_main {
            flex: 1 0 auto !important;
            width: 100% !important;
            max-width: 1500px !important;
            margin: 0 auto !important;
            padding: 88px 32px 36px 32px !important;
        }
        .st-key-site_main > [data-testid="stVerticalBlock"] {
            gap: 16px !important;
        }
        .st-key-site_main [data-testid="stHorizontalBlock"] {
            gap: 14px !important;
            align-items: stretch !important;
        }
        .st-key-site_main [data-testid="stColumn"] {
            min-width: 0 !important;
        }

        /* ================= GLOBAL BUTTONS ================= */
        .stMain div[data-testid="stButton"] > button,
        .stMain div[data-testid="stFormSubmitButton"] > button,
        .stMain div[data-testid="stDownloadButton"] > button {
            height: 36px !important;
            min-height: 36px !important;
            padding: 0 13px !important;
            border-radius: 9px !important;
            font-size: 12.8px !important;
            font-weight: 600 !important;
            border: 1px solid #E5E7EB !important;
            background-color: #FFFFFF !important;
            color: #111827 !important;
            box-shadow: 0 1px 2px rgba(17, 24, 39, 0.03) !important;
            white-space: nowrap !important;
            overflow: hidden !important;
            text-overflow: ellipsis !important;
            transition: background-color 0.14s ease, border-color 0.14s ease !important;
        }
        .stMain div[data-testid="stButton"] > button p,
        .stMain div[data-testid="stFormSubmitButton"] > button p,
        .stMain div[data-testid="stDownloadButton"] > button p {
            color: inherit !important;
            font-size: 12.8px !important;
            font-weight: inherit !important;
            margin: 0 !important;
            white-space: nowrap !important;
        }
        .stMain div[data-testid="stButton"] > button:hover,
        .stMain div[data-testid="stFormSubmitButton"] > button:hover,
        .stMain div[data-testid="stDownloadButton"] > button:hover {
            background-color: #F9FAFB !important;
            border-color: #D1D5DB !important;
        }
        .stMain div[data-testid="stButton"] > button[kind="primary"],
        .stMain div[data-testid="stFormSubmitButton"] > button[kind="primary"],
        .stMain div[data-testid="stDownloadButton"] > button[kind="primary"] {
            background: linear-gradient(135deg, #5638F5 0%, #7657FF 100%) !important;
            border: none !important;
            color: #FFFFFF !important;
            box-shadow: 0 2px 8px rgba(86, 56, 245, 0.25) !important;
        }
        .stMain div[data-testid="stButton"] > button[kind="primary"]:hover,
        .stMain div[data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {
            background: linear-gradient(135deg, #492CE0 0%, #6344F5 100%) !important;
        }

        /* Navbar Menu/Account toggle button crisp styling */
        .st-key-nav_menu_btn {
            min-width: 78px !important;
            flex-shrink: 0 !important;
        }
        .st-key-nav_menu_btn button {
            background: #F8FAFC !important;
            border: 1px solid #E5E7EB !important;
            color: #111827 !important;
            height: 34px !important;
            min-height: 34px !important;
            padding: 0 11px !important;
            border-radius: 8px !important;
            width: 100% !important;
        }
        .st-key-nav_menu_btn button:hover {
            background: #EEF2FF !important;
            border-color: #C7D2FE !important;
            color: #5638F5 !important;
        }

        /* ================= TYPOGRAPHY & INPUTS ================= */
        .stMain h1 { font-size: 24px !important; font-weight: 700 !important; color: #111827 !important; letter-spacing: -0.02em !important; }
        .stMain h2 { font-size: 17px !important; font-weight: 600 !important; color: #111827 !important; }
        .stMain h3 { font-size: 15px !important; font-weight: 600 !important; color: #111827 !important; }
        .stMain label, .stMain [data-testid="stWidgetLabel"] p {
            font-size: 12px !important; font-weight: 500 !important; color: #475569 !important;
        }
        .stMain .stTextInput, .stMain .stTextArea, .stMain .stSelectbox, .stMain .stNumberInput, .stMain .stDateInput {
            width: 100% !important;
            max-width: 100% !important;
        }
        .stMain .stTextInput input,
        .stMain .stTextArea textarea,
        .stMain .stNumberInput input,
        .stMain .stDateInput input,
        .stMain div[data-baseweb="select"] > div {
            border-radius: 9px !important;
            border: 1px solid #E5E7EB !important;
            background-color: #FFFFFF !important;
            color: #111827 !important;
            font-size: 13px !important;
            width: 100% !important;
        }
        .stMain .stTextInput input:focus,
        .stMain .stTextArea textarea:focus {
            border-color: #5638F5 !important;
            box-shadow: 0 0 0 3px #EEF2FF !important;
        }

        /* ================= CARDS (SINGLE BORDER, NO DOUBLE NESTING) ================= */
        .stMain div[data-testid="stVerticalBlockBorderWrapper"],
        .stMain [data-testid="stLayoutWrapper"] > div[style*="border"] {
            background-color: #FFFFFF !important;
            border: 1px solid #E5E7EB !important;
            border-radius: 14px !important;
            padding: 18px 20px !important;
            box-shadow: 0 2px 10px rgba(17, 24, 39, 0.03) !important;
            max-width: 100% !important;
            overflow: hidden !important;
        }
        .st-key-gmail_integ_card,
        .st-key-profile_comp_card {
            height: 100% !important;
            min-height: 224px !important;
            background: #FFFFFF !important;
            border: 1px solid #E5E7EB !important;
            border-radius: 14px !important;
            padding: 18px 20px !important;
            box-shadow: 0 2px 10px rgba(17, 24, 39, 0.03) !important;
            display: flex !important;
            flex-direction: column !important;
            justify-content: space-between !important;
        }
        .st-key-gmail_integ_card {
            background: linear-gradient(125deg, #FFFFFF 50%, #ECFDF5 100%) !important;
            border-color: #D1FAE5 !important;
        }
        .st-key-test_verify_card,
        .st-key-campaigns_card {
            background: #FFFFFF !important;
            border: 1px solid #E5E7EB !important;
            border-radius: 14px !important;
            padding: 16px 20px !important;
            box-shadow: 0 2px 10px rgba(17, 24, 39, 0.03) !important;
        }
        .st-key-test_verify_card [data-testid="stHorizontalBlock"],
        .st-key-campaigns_card [data-testid="stHorizontalBlock"] {
            align-items: center !important;
        }
        .st-key-gmail_integ_card div[data-testid="stVerticalBlockBorderWrapper"],
        .st-key-profile_comp_card div[data-testid="stVerticalBlockBorderWrapper"],
        .st-key-test_verify_card div[data-testid="stVerticalBlockBorderWrapper"],
        .st-key-campaigns_card div[data-testid="stVerticalBlockBorderWrapper"],
        .st-key-gmail_integ_card [data-testid="stLayoutWrapper"] > div[style*="border"],
        .st-key-profile_comp_card [data-testid="stLayoutWrapper"] > div[style*="border"],
        .st-key-test_verify_card [data-testid="stLayoutWrapper"] > div[style*="border"],
        .st-key-campaigns_card [data-testid="stLayoutWrapper"] > div[style*="border"] {
            border: none !important;
            background: transparent !important;
            box-shadow: none !important;
            padding: 0 !important;
        }

        .stMain div[data-testid="stExpander"] {
            background-color: #FFFFFF !important;
            border: 1px solid #E5E7EB !important;
            border-radius: 12px !important;
        }
        .stMain div[data-testid="stDataFrame"],
        .stMain div[data-testid="stDataEditor"] {
            border: 1px solid #E5E7EB !important;
            border-radius: 12px !important;
            overflow-x: auto !important;
            background: #FFFFFF !important;
            max-width: 100% !important;
        }
        .stMain button[data-baseweb="tab"] { font-size: 13px !important; font-weight: 500 !important; color: #64748B !important; }
        .stMain button[data-baseweb="tab"][aria-selected="true"] { color: #5638F5 !important; font-weight: 600 !important; }

        /* ================= WELCOME BANNER & WAVE KPI CARDS ================= */
        .hc-welcome {
            display: flex; align-items: center; justify-content: space-between; gap: 16px;
            background: linear-gradient(100deg, #E9E5FF 0%, #DFEBFF 52%, #E6F4F3 100%);
            border: 1px solid #DFE3F8;
            border-radius: 16px; padding: 20px 26px;
            box-shadow: 0 2px 10px rgba(86, 56, 245, 0.05);
            overflow: hidden;
        }
        .hc-welcome-title { font-size: 24px; font-weight: 800; color: #111827; letter-spacing: -0.025em; margin: 0; line-height: 1.2; }
        .hc-welcome-sub { font-size: 13.5px; color: #475569; margin: 5px 0 0 0; }
        .hc-welcome-art { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }

        .hc-wave-kpi {
            position: relative; overflow: hidden;
            background: #FFFFFF; border: 1px solid #E5E7EB;
            border-radius: 14px; padding: 16px 18px 18px 18px;
            box-shadow: 0 2px 8px rgba(17, 24, 39, 0.03);
            display: flex; align-items: center; gap: 14px;
            min-height: 106px; height: 100%;
        }
        .hc-wave-icon { width: 44px; height: 44px; border-radius: 50%; display: flex; align-items: center; justify-content: center; flex-shrink: 0; position: relative; z-index: 2; }
        .hc-wave-body { position: relative; z-index: 2; min-width: 0; }
        .hc-wave-val { font-size: 26px; font-weight: 800; color: #111827; line-height: 1.08; letter-spacing: -0.03em; }
        .hc-wave-label { font-size: 12.5px; font-weight: 500; color: #475569; margin-top: 2px; }
        .hc-wave-meta { font-size: 11.5px; font-weight: 600; margin-top: 3px; }
        .hc-wave-svg { position: absolute; right: 0; bottom: 0; width: 112px; height: 58px; pointer-events: none; z-index: 1; }

        .hc-kpi { background: #FFFFFF; border: 1px solid #E5E7EB; border-radius: 14px; padding: 16px 18px; box-shadow: 0 2px 8px rgba(17, 24, 39, 0.03); height: 100%; }
        .hc-kpi-top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
        .hc-kpi-label { font-size: 12.5px; font-weight: 500; color: #64748B; }
        .hc-kpi-icon { width: 32px; height: 32px; border-radius: 50%; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
        .hc-kpi-value { font-size: 25px; font-weight: 800; color: #111827; letter-spacing: -0.03em; line-height: 1.15; }
        .hc-kpi-desc { font-size: 11.5px; color: #64748B; margin-top: 3px; display: flex; align-items: center; gap: 5px; }

        /* ================= HEADERS, PILLS & SHARED COMPONENTS ================= */
        .hc-header { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; padding-bottom: 12px; border-bottom: 1px solid #E5E7EB; }
        .hc-title { font-size: 23px !important; font-weight: 700 !important; color: #111827 !important; margin: 0 !important; line-height: 1.25; }
        .hc-subtitle { font-size: 13px !important; color: #64748B !important; margin: 2px 0 0 0 !important; }
        .hc-card-title { font-size: 15px; font-weight: 700; color: #111827; margin: 0; line-height: 1.3; }
        .hc-card-sub { font-size: 12px; color: #64748B; margin: 2px 0 8px 0; line-height: 1.4; }
        .hc-dot { width: 7px; height: 7px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
        .hc-dot-green { background: #16A36A; }
        .hc-dot-amber { background: #F59E0B; }
        .hc-dot-red { background: #EF4444; }
        .hc-pill { display: inline-flex; align-items: center; gap: 5px; padding: 4px 10px; border-radius: 999px; font-size: 11.5px; font-weight: 600; white-space: nowrap; border: 1px solid transparent; }
        .hc-pill-sent { background: #ECFDF5; color: #047857; border-color: #BBF7D0; }
        .hc-pill-pending { background: #EEF2FF; color: #5638F5; border-color: #C7D2FE; }
        .hc-pill-draft { background: #FFFBEB; color: #B45309; border-color: #FDE68A; }
        .hc-pill-failed { background: #FEF2F2; color: #B91C1C; border-color: #FECACA; }
        .hc-pill-approved { background: #ECFDF5; color: #047857; border-color: #BBF7D0; }
        .hc-pill-custom { background: #EEF2FF; color: #5638F5; border-color: #C7D2FE; }
        .hc-pill-default { background: #F1F5F9; color: #334155; border-color: #CBD5E1; }
        .hc-pill-none { background: #FEF2F2; color: #B91C1C; border-color: #FECACA; }
        .hc-progress-track { width: 100%; height: 8px; background: #E9E5FF; border-radius: 999px; overflow: hidden; }
        .hc-progress-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #5638F5 0%, #7657FF 100%); }
        .hc-pf-row { display: flex; align-items: center; gap: 7px; font-size: 12.5px; font-weight: 500; color: #1E293B; margin: 4px 0; }
        .hc-big-check { width: 46px; height: 46px; border-radius: 50%; background: #D1FAE5; border: 5px solid #ECFDF5; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
        .hc-camp-head { display: grid; grid-template-columns: 1.5fr 1.6fr 2fr 1.6fr 0.9fr; gap: 10px; padding: 8px 10px; font-size: 11.5px; font-weight: 600; color: #64748B; border-bottom: 1px solid #E5E7EB; }
        .hc-co-badge { width: 28px; height: 28px; border-radius: 8px; background: #EEF2FF; color: #5638F5; font-size: 10.5px; font-weight: 700; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; }
        .hc-pdf-chip { display: inline-flex; align-items: center; gap: 5px; background: #EEF2FF; color: #4338CA; padding: 3px 8px; border-radius: 6px; font-size: 11.5px; font-weight: 600; max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
        .hc-empty { text-align: center; padding: 24px 16px; background: #F8F9FD; border: 1px dashed #D8DCEB; border-radius: 12px; color: #64748B; }
        .hc-empty-title { font-size: 13.5px; font-weight: 600; color: #334155; margin: 6px 0 2px 0; }
        .hc-empty-sub { font-size: 12px; color: #64748B; margin: 0; }
        .hc-mail-shell { background: #FFFFFF; border: 1px solid #E5E7EB; border-radius: 14px; box-shadow: 0 2px 10px rgba(17, 24, 39, 0.03); overflow: hidden; }
        .hc-mail-header { background: #F8F9FD; border-bottom: 1px solid #E5E7EB; padding: 15px 18px; }
        .hc-mail-subject { font-size: 16px; font-weight: 600; color: #111827; margin: 0 0 9px 0; }
        .hc-mail-meta-row { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
        .hc-mail-sender { display: flex; align-items: center; gap: 9px; }
        .hc-mail-avatar { width: 34px; height: 34px; border-radius: 50%; background: #003B3B; color: #FFFFFF; font-weight: 600; font-size: 12px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
        .hc-mail-body { padding: 18px 20px; font-size: 13.5px; line-height: 1.65; color: #111827; overflow-wrap: break-word; }
        .hc-mail-attachment { margin: 0 18px 16px 18px; padding: 10px 12px; border: 1px solid #E5E7EB; border-radius: 9px; background: #F8F9FD; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
        .hc-pdf-badge { width: 34px; height: 34px; border-radius: 7px; background: #EEF2FF; color: #5638F5; font-weight: 700; font-size: 10px; display: flex; align-items: center; justify-content: center; border: 1px solid #C7D2FE; flex-shrink: 0; }

        /* ================= FULL-WIDTH DARK FOOTER (NORMAL DOCUMENT FLOW) ================= */
        .st-key-site_footer {
            width: 100% !important;
            background: #111827 !important;
            border-top: 1px solid #1F2937 !important;
            padding: 40px 32px 24px 32px !important;
            margin: 0 !important;
            color: #CBD5E1 !important;
            position: relative !important;
            flex-shrink: 0 !important;
        }
        .st-key-site_footer > [data-testid="stVerticalBlock"] {
            max-width: 1500px !important;
            margin: 0 auto !important;
            gap: 16px !important;
        }
        .st-key-site_footer h4 {
            color: #FFFFFF !important;
            font-size: 13.5px !important;
            font-weight: 600 !important;
            margin: 0 0 8px 0 !important;
        }
        .st-key-site_footer div[data-testid="stButton"] > button {
            background: transparent !important;
            border: none !important;
            color: #A5B4FC !important;
            padding: 2px 0 !important;
            height: 26px !important;
            min-height: 26px !important;
            font-size: 12.8px !important;
            font-weight: 500 !important;
            box-shadow: none !important;
            justify-content: flex-start !important;
            text-align: left !important;
        }
        .st-key-site_footer div[data-testid="stButton"] > button > div,
        .st-key-site_footer div[data-testid="stButton"] > button [data-testid="stMarkdownContainer"] {
            justify-content: flex-start !important;
            text-align: left !important;
        }
        .st-key-site_footer div[data-testid="stButton"] > button p {
            color: #A5B4FC !important;
            font-size: 12.8px !important;
            margin: 0 !important;
        }
        .st-key-site_footer div[data-testid="stButton"] > button:hover p {
            color: #FFFFFF !important;
            text-decoration: underline !important;
        }
        .hc-footer-bottom {
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 8px;
            border-top: 1px solid #1F2937;
            padding-top: 16px;
            font-size: 12px;
            color: #94A3B8;
        }

        /* Hide mobile-only hamburger button & drawer on desktop/tablet (>= 768px) */
        .st-key-mobile_hamburger_btn {
            display: none !important;
        }
        /* Mobile slide-in navigation drawer overlay + body scroll lock */
        body:has(.st-key-mobile_nav_drawer),
        html:has(.st-key-mobile_nav_drawer) {
            overflow: hidden !important;
        }
        .st-key-mobile_nav_drawer {
            position: fixed !important;
            inset: 0 !important;
            z-index: 2500 !important;
            width: 100vw !important;
            height: 100vh !important;
            background: #FFFFFF !important;
            padding: 18px 18px 28px 18px !important;
            overflow-y: auto !important;
            box-shadow: 0 12px 40px rgba(17, 24, 39, 0.25) !important;
        }
        .st-key-mobile_nav_drawer div[data-testid="stButton"] > button {
            min-height: 44px !important;
            height: 44px !important;
            justify-content: flex-start !important;
            text-align: left !important;
            font-size: 15px !important;
            border-radius: 10px !important;
            margin-bottom: 4px !important;
        }
        .st-key-mobile_nav_drawer div[data-testid="stButton"] > button > div,
        .st-key-mobile_nav_drawer div[data-testid="stButton"] > button [data-testid="stMarkdownContainer"] {
            justify-content: flex-start !important;
            text-align: left !important;
            width: 100% !important;
        }

        /* Responsive chart guard so Altair never exceeds screen width */
        .stMain [data-testid="stVegaLiteChart"],
        .stMain [data-testid="stVegaLiteChart"] > div,
        .stMain .vega-embed {
            max-width: 100% !important;
            width: 100% !important;
            overflow-x: auto !important;
        }

        /* Responsive breakpoints (CSS Grid — zero clipping!) */
        /* Laptop (1024px - 1439px): generous navbar wrapping if tight */
        @media (max-width: 1439px) {
            .st-key-site_navbar { padding: 10px 24px !important; }
            .st-key-site_main { padding: 84px 24px 32px 24px !important; }
            .st-key-account_drawer { padding: 12px 24px !important; }
            .st-key-site_footer { padding: 36px 24px 22px 24px !important; }
            .st-key-nav_pills [data-testid="stButtonGroup"] button {
                padding: 0 9px !important;
                font-size: 12.2px !important;
            }
            .st-key-nav_pills [data-testid="stButtonGroup"] button p {
                font-size: 12.2px !important;
            }
        }

        /* Compact Laptop & Tablet (768px - 1180px): 2-row crisp navbar + 2x2 KPI grid */
        @media (max-width: 1180px) {
            .st-key-site_navbar { padding: 10px 20px !important; }
            .st-key-site_main { padding: 132px 20px 28px 20px !important; }
            .st-key-account_drawer { padding: 12px 20px !important; }
            .st-key-site_footer { padding: 32px 20px 20px 20px !important; }

            /* Clean 2-row navbar: Row 1 = Brand + Right Controls, Row 2 = Centered Pills */
            .st-key-site_navbar > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"],
            .st-key-site_navbar > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {
                display: grid !important;
                grid-template-columns: 1fr auto !important;
                gap: 8px 12px !important;
                align-items: center !important;
            }
            .st-key-site_navbar [data-testid="stColumn"]:nth-child(2) {
                grid-column: 1 / -1 !important;
                order: 3 !important;
                width: 100% !important;
                min-width: 0 !important;
                border-top: 1px solid #F1F5F9 !important;
                padding-top: 6px !important;
            }
            .st-key-site_navbar [data-testid="stColumn"]:nth-child(1) {
                order: 1 !important;
                width: auto !important;
            }
            .st-key-site_navbar [data-testid="stColumn"]:nth-child(3) {
                order: 2 !important;
                width: auto !important;
                min-width: 215px !important;
            }
            .st-key-site_navbar [data-testid="stColumn"]:nth-child(3) [data-testid="stHorizontalBlock"] {
                display: flex !important;
                flex-wrap: nowrap !important;
                gap: 8px !important;
                align-items: center !important;
                justify-content: flex-end !important;
            }

            /* 2x2 crisp KPI grid on tablet */
            .st-key-kpi_row [data-testid="stHorizontalBlock"] {
                display: grid !important;
                grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
                gap: 12px !important;
            }
            .st-key-kpi_row [data-testid="stColumn"] {
                width: 100% !important;
                min-width: 0 !important;
            }
            .hc-welcome-art { display: none !important; }
            .st-key-site_main div[data-testid="stButton"] > button,
            .st-key-site_main div[data-testid="stDownloadButton"] > button {
                padding: 0 9px !important;
                font-size: 12px !important;
            }
            .st-key-site_main div[data-testid="stButton"] > button p {
                font-size: 12px !important;
            }
            /* Prevent Ready-to-send pill from touching Send Test Email on 768px tablet */
            .st-key-test_verify_card [data-testid="stHorizontalBlock"] {
                display: grid !important;
                grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
                gap: 10px !important;
            }
            .st-key-test_verify_card [data-testid="stColumn"] {
                width: 100% !important;
                min-width: 0 !important;
            }
            .st-key-test_verify_card [data-testid="stColumn"]:nth-child(1) {
                grid-column: 1 / -1 !important;
            }
        }

        /* Mobile (<= 767px): App-like touch targets, hamburger drawer, 2-col KPI, 1-col very narrow */
        @media (max-width: 767px) {
            .st-key-site_navbar { padding: 10px 14px !important; }
            .st-key-site_main { padding: 86px 12px 24px 12px !important; }
            .st-key-account_drawer { padding: 12px 14px !important; }
            .st-key-site_footer { padding: 24px 16px 20px 16px !important; }

            /* Touch-friendly 44px minimum controls for Android & iPhone */
            .stMain div[data-testid="stButton"] > button,
            .stMain div[data-testid="stFormSubmitButton"] > button,
            .stMain div[data-testid="stDownloadButton"] > button,
            .stMain .stTextInput input,
            .stMain .stNumberInput input,
            .stMain .stDateInput input,
            .stMain div[data-baseweb="select"] > div {
                min-height: 44px !important;
                font-size: 14px !important;
            }
            .stMain div[data-testid="stButton"] > button p,
            .stMain div[data-testid="stFormSubmitButton"] > button p {
                font-size: 14px !important;
            }

            /* Large comfortable mobile PDF upload dropzone */
            .stMain [data-testid="stFileUploaderDropzone"] {
                padding: 18px 12px !important;
                min-height: 92px !important;
                border-radius: 12px !important;
            }

            /* Hide desktop pills, gmail badge & desktop Profile btn; show Logo left + Hamburger right */
            .st-key-nav_pills { display: none !important; }
            .hc-top-pill { display: none !important; }
            .hc-brand-tag { display: none !important; }
            .st-key-nav_menu_btn { display: none !important; }
            .hc-top-bell { display: none !important; }
            .st-key-mobile_hamburger_btn {
                display: block !important;
                min-width: 48px !important;
                width: 48px !important;
            }
            .st-key-mobile_hamburger_btn button {
                min-height: 44px !important;
                height: 44px !important;
                padding: 0 !important;
                font-size: 20px !important;
                border-radius: 10px !important;
                background: #F8FAFC !important;
                border: 1px solid #E5E7EB !important;
                color: #111827 !important;
            }
            .hc-brand-name { font-size: 15px !important; }

            /* Strictly 1-line mobile navbar: Logo left, Hamburger right (direct-child selectors!) */
            .st-key-site_navbar > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"],
            .st-key-site_navbar > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {
                display: flex !important;
                flex-direction: row !important;
                flex-wrap: nowrap !important;
                align-items: center !important;
                justify-content: space-between !important;
                gap: 8px !important;
            }
            .st-key-site_navbar > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(2),
            .st-key-site_navbar > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(2) {
                display: none !important;
            }
            .st-key-site_navbar > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(1),
            .st-key-site_navbar > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(1) {
                flex: 1 1 auto !important;
                width: auto !important;
                min-width: 0 !important;
                order: 1 !important;
            }
            .st-key-site_navbar > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(3),
            .st-key-site_navbar > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(3) {
                flex: 0 0 auto !important;
                width: auto !important;
                min-width: 52px !important;
                order: 2 !important;
            }
            .st-key-site_navbar > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(3) [data-testid="stHorizontalBlock"],
            .st-key-site_navbar > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(3) [data-testid="stHorizontalBlock"] {
                display: flex !important;
                flex-wrap: nowrap !important;
                gap: 0 !important;
                width: auto !important;
                justify-content: flex-end !important;
            }
            .st-key-site_navbar > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(3) [data-testid="stColumn"]:nth-child(1),
            .st-key-site_navbar > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(3) [data-testid="stColumn"]:nth-child(1) {
                display: none !important;
            }
            .st-key-site_navbar > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(3) [data-testid="stColumn"]:nth-child(2),
            .st-key-site_navbar > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(3) [data-testid="stColumn"]:nth-child(2) {
                display: block !important;
                width: auto !important;
                flex: 0 0 auto !important;
            }

            /* 2-column compact KPI grid on normal phones (375px-767px) with clean vertical gap */
            .st-key-kpi_row {
                margin-bottom: 4px !important;
            }
            .st-key-kpi_row .stHorizontalBlock,
            .st-key-kpi_row [data-testid="stHorizontalBlock"] {
                display: grid !important;
                grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
                grid-auto-rows: auto !important;
                row-gap: 12px !important;
                column-gap: 10px !important;
                align-items: stretch !important;
                width: 100% !important;
            }
            .st-key-kpi_row [data-testid="stColumn"] {
                width: 100% !important;
                min-width: 0 !important;
                height: auto !important;
                overflow: visible !important;
            }
            .st-key-kpi_row [data-testid="stColumn"] > div,
            .st-key-kpi_row [data-testid="stVerticalBlock"],
            .st-key-kpi_row [data-testid="stElementContainer"] {
                height: auto !important;
                min-height: 0 !important;
                gap: 0 !important;
                margin: 0 !important;
            }
            .hc-wave-kpi {
                min-height: 98px !important;
                height: 100% !important;
                padding: 13px 12px 15px 12px !important;
                gap: 10px !important;
                margin: 0 !important;
            }
            .hc-kpi {
                min-height: 98px !important;
                height: auto !important;
                margin: 0 !important;
                padding: 14px 14px !important;
            }
            .hc-wave-icon { width: 34px !important; height: 34px !important; }
            .hc-wave-val { font-size: 21px !important; }
            .hc-wave-label { font-size: 11.5px !important; }
            .hc-wave-meta { font-size: 10.5px !important; }
            .hc-wave-svg { width: 74px !important; height: 42px !important; }

            /* Stack ALL other main content & footer columns cleanly with zero overlap */
            .st-key-site_main [data-testid="stHorizontalBlock"],
            .st-key-site_footer [data-testid="stHorizontalBlock"],
            .st-key-account_drawer [data-testid="stHorizontalBlock"] {
                display: grid !important;
                grid-template-columns: minmax(0, 1fr) !important;
                grid-auto-rows: auto !important;
                row-gap: 12px !important;
                column-gap: 0 !important;
                align-items: stretch !important;
                width: 100% !important;
            }
            /* Re-apply 2-col override for kpi_row after generic stack rule */
            .st-key-site_main .st-key-kpi_row [data-testid="stHorizontalBlock"] {
                grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
                row-gap: 12px !important;
                column-gap: 10px !important;
            }
            .st-key-test_verify_card [data-testid="stHorizontalBlock"],
            .st-key-campaigns_card [data-testid="stHorizontalBlock"] {
                align-items: stretch !important;
                row-gap: 12px !important;
            }
            .st-key-test_verify_card [data-testid="stColumn"]:first-child,
            .st-key-campaigns_card [data-testid="stColumn"]:first-child {
                padding-bottom: 4px !important;
            }
            .st-key-site_main [data-testid="stColumn"],
            .st-key-site_footer [data-testid="stColumn"],
            .st-key-account_drawer [data-testid="stColumn"] {
                width: 100% !important;
                max-width: 100% !important;
                min-width: 0 !important;
                height: auto !important;
                flex: none !important;
            }
            .st-key-gmail_integ_card,
            .st-key-profile_comp_card {
                min-height: auto !important;
                height: auto !important;
                padding: 16px 14px !important;
            }
            .st-key-test_verify_card,
            .st-key-campaigns_card {
                padding: 16px 14px !important;
            }
            .st-key-site_footer div[data-testid="stButton"] > button {
                min-height: 34px !important;
                height: 34px !important;
                padding: 2px 0 !important;
            }
            .st-key-site_footer div[data-testid="stButton"] > button p {
                font-size: 13.5px !important;
            }
            .st-key-site_footer [data-testid="stVerticalBlock"] {
                gap: 6px !important;
            }
            .stMain code {
                word-break: break-word !important;
                overflow-wrap: anywhere !important;
            }
            .hc-welcome { padding: 15px 14px !important; flex-direction: column !important; align-items: flex-start !important; gap: 6px !important; }
            .hc-welcome-title { font-size: 19px !important; }
            .hc-welcome-sub { font-size: 12.5px !important; }
            .hc-welcome-art { display: none !important; }
            .hc-camp-head { display: none !important; }
            .hc-footer-bottom { flex-direction: column !important; align-items: flex-start !important; gap: 4px !important; }
            .st-key-test_verify_card .hc-card-sub { margin-bottom: 10px !important; }
            .st-key-site_footer h4 { margin-top: 8px !important; }
        }

        /* Very narrow phones (<= 374px, e.g. 360x800): 1-column KPI stack */
        @media (max-width: 374px) {
            .st-key-site_main .st-key-kpi_row [data-testid="stHorizontalBlock"],
            .st-key-kpi_row [data-testid="stHorizontalBlock"] {
                grid-template-columns: minmax(0, 1fr) !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
