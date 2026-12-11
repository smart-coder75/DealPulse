"""DealPulse web app.

One page with five views (Overview, Meetings, Ask, Payments, Activity).
It also keeps the Slack bot running while the app is open.
"""
from __future__ import annotations

import html
import queue
import threading
import uuid
from datetime import timedelta

import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(page_title="DealPulse", page_icon="⚡", layout="wide", initial_sidebar_state="collapsed")

from dealpulse.config import get_settings  # noqa: E402  (must come after set_page_config)
from dealpulse.db import JobRun, session_scope  # noqa: E402
from dealpulse.groq_limits import EVENTS as GROQ_EVENTS  # noqa: E402
from dealpulse.groq_limits import STATS as GROQ_STATS  # noqa: E402
from dealpulse.groq_limits import TPM_LIMIT, window_usage  # noqa: E402
from dealpulse.report import CATEGORY_LABELS, build_report, report_markdown  # noqa: E402
from dealpulse.stats import find_calls, fmt_date, local_today, rep_stats, report_period, team_totals, this_week  # noqa: E402

settings = get_settings()
esc = html.escape

# ----------------------------------------------------------------------------- look and feel

INK, PLUM, PLUM2, KHAKI, CORAL, OK, LINE = "#180F21", "#5A4880", "#8A7FA0", "#FFE07A", "#FF6B35", "#1F7A4D", "#ECE5DA"

st.markdown(
    """
<style>
:root{--ink:#180F21;--ink2:#2B1745;--plum:#5A4880;--plum2:#8A7FA0;--khaki:#FFE07A;--khaki2:#FFE797;--khakid:#B39D55;
--lemon:#FFF3C4;--coral:#FF6B35;--cream:#FBF7F1;--paper:#fff;--line:#ECE5DA;--line2:#E2D9CB;--thistle:#D3C8D8;
--ghost:#F6F2FC;--muted:#6E6C66;--ok:#1F7A4D;--okbg:#E2F1E8;--warn:#8A6D1F;--warnbg:#FFF3C4;--bad:#B3261E;--badbg:#FFE4EA;
--shadow:0 1px 2px rgba(24,15,33,.05),0 12px 32px -24px rgba(24,15,33,.35);}
header[data-testid="stHeader"]{display:none;}
[data-testid="stElementContainer"]:has(> div > div > style),[data-testid="stElementContainer"]:has(style){display:none;}
.block-container > div{gap:0;}
[data-testid="stSidebarCollapsedControl"],section[data-testid="stSidebar"]{display:none;}
.block-container{padding:0 0 48px 0 !important;max-width:100% !important;}
.st-key-band{background:var(--ink);color:var(--cream);padding:18px clamp(16px,3vw,40px) 46px;position:relative;overflow:hidden;gap:0;}
.st-key-band::after{content:"";position:absolute;right:-120px;top:-160px;width:420px;height:420px;border-radius:50%;
 background:radial-gradient(circle,rgba(90,72,128,.55),transparent 70%);pointer-events:none;}
.st-key-band p,.st-key-band h1{color:var(--cream);}
.st-key-body{padding:0 clamp(16px,3vw,40px);margin-top:-26px;position:relative;z-index:2;}
.brand{display:flex;align-items:center;gap:12px;}
.brand .logo{width:38px;height:38px;border-radius:11px;background:var(--khaki);display:grid;place-items:center;}
.brand b{display:block;font-size:17px;letter-spacing:-.02em;color:var(--cream);}
.brand small{display:block;color:var(--plum2);font-size:12px;}
.eyebrow{font-size:12px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--khaki);margin-top:26px;}
.band-title{max-width:900px;font-size:clamp(26px,3vw,40px);font-weight:800;line-height:1.25;letter-spacing:-.02em;margin:8px 0 10px;color:var(--cream);}
.band-title em{font-style:normal;color:var(--ink);background:var(--khaki);padding:0 .18em;border-radius:10px;}
.band-tip{color:var(--thistle);font-size:16px;max-width:680px;margin:0;}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px;}
.chip{border:1px solid rgba(255,255,255,.16);color:var(--cream);background:rgba(255,255,255,.05);border-radius:999px;padding:5px 12px;font-size:13px;font-weight:600;}
.chip i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:7px;background:#6b6478;}
.chip i.on{background:#5CD08F;box-shadow:0 0 0 3px rgba(92,208,143,.18);}
.meta{margin-top:12px;color:var(--plum2);font:500 13px "JetBrains Mono",monospace;}
/* nav (segmented control inside the dark band) */
.st-key-band [role="radiogroup"]{margin-left:auto;width:fit-content;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.1);border-radius:12px;padding:3px;gap:2px;}
.st-key-band button[data-variant="segmented_control"]{background:transparent !important;border:0 !important;border-radius:9px !important;box-shadow:none !important;}
.st-key-band button[data-variant="segmented_control"] p{color:var(--thistle);font-weight:700;}
.st-key-band button[data-variant="segmented_control"][data-selected="true"]{background:var(--khaki) !important;}
.st-key-band button[data-variant="segmented_control"][data-selected="true"] p{color:var(--ink) !important;}
button[data-variant="pills"][data-selected="true"]{background:var(--ink) !important;border-color:var(--ink) !important;}
button[data-variant="pills"][data-selected="true"] p{color:var(--khaki) !important;}
/* cards */
[class*="st-key-card"]{background:var(--paper);border:1px solid var(--line);border-radius:16px;padding:22px;box-shadow:var(--shadow);}
.card-title{font-size:15px;font-weight:800;margin:0 0 2px;}
.muted{color:var(--muted);font-size:14px;}
.step-head{display:flex;align-items:center;gap:12px;margin-bottom:4px;}
.num{width:30px;height:30px;border-radius:50%;background:var(--ink);color:var(--khaki);display:grid;place-items:center;font-weight:800;font-size:14px;flex:none;}
.step-head h3{font-size:18px;margin:0;padding:0;}
/* stat tiles */
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin:18px 0 4px;}
.stat{background:var(--paper);border:1px solid var(--line);border-radius:16px;padding:18px 20px;box-shadow:var(--shadow);position:relative;overflow:hidden;}
.stat::before{content:"";position:absolute;left:0;top:0;bottom:0;width:5px;background:var(--khaki);}
.stat.ink::before{background:var(--ink);} .stat.coral::before{background:var(--coral);} .stat.plum::before{background:var(--plum);}
.stat span{display:block;font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);}
.stat b{display:block;font-size:32px;font-weight:800;letter-spacing:-.02em;margin-top:4px;}
.stat small{color:var(--muted);font-size:12.5px;}
/* leaderboard */
.lb{width:100%;border-collapse:collapse;font-size:14px;}
.lb th{font-size:11px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);}
.lb td{padding:11px 6px;border-bottom:1px solid var(--line);vertical-align:middle;}
.lb tr:last-child td{border-bottom:0;}
.avatar{display:inline-grid;place-items:center;width:30px;height:30px;border-radius:50%;background:var(--plum);color:var(--cream);font-weight:700;font-size:12px;margin-right:10px;}
.rate{display:flex;align-items:center;gap:10px;min-width:150px;}
.rate .track{flex:1;height:8px;border-radius:8px;background:var(--ghost);overflow:hidden;}
.rate .track span{display:block;height:100%;background:var(--khaki);border-radius:8px;}
.mono{font-family:"JetBrains Mono",monospace;font-size:13px;}
/* tags */
.tag{display:inline-block;font-size:11px;font-weight:800;letter-spacing:.04em;text-transform:uppercase;padding:3px 8px;border-radius:6px;background:var(--ghost);color:var(--plum);}
.tag.ok{background:var(--okbg);color:var(--ok);} .tag.warn{background:var(--warnbg);color:var(--warn);}
.tag.bad{background:var(--badbg);color:var(--bad);} .tag.ink{background:var(--ink);color:var(--khaki);}
/* feed */
.feed{list-style:none;margin:0;padding:0;}
.feed li{display:grid;grid-template-columns:150px 110px 1fr;gap:12px;align-items:baseline;padding:10px 4px;border-top:1px solid var(--line);font-size:14px;}
.feed li:first-child{border-top:0;}
.feed time{font:500 12px "JetBrains Mono",monospace;color:var(--plum2);}
.feed .why{color:var(--muted);font-size:13px;white-space:pre-line;}
/* stepper */
.stepper{list-style:none;margin:10px 0 0;padding:0;}
.stepper li{display:flex;gap:14px;align-items:flex-start;padding:9px 0;position:relative;}
.stepper li:not(:last-child)::after{content:"";position:absolute;left:13px;top:40px;bottom:-8px;width:2px;background:var(--line);}
.stepper .dot{width:28px;height:28px;border-radius:50%;background:var(--lemon);border:2px solid var(--khakid);display:grid;place-items:center;flex:none;font-weight:800;font-size:12px;}
.stepper b{display:block;font-size:14px;} .stepper small{color:var(--muted);font-size:13px;}
/* buttons */
.stButton button[kind="primary"]{background:var(--khaki);color:var(--ink);border:0;font-weight:700;box-shadow:0 8px 18px -12px rgba(179,157,85,.9);}
.stButton button[kind="primary"]:hover{background:var(--khaki2);color:var(--ink);}
.stButton button[kind="primary"] p{color:var(--ink);}
.stButton button[kind="secondary"]{background:var(--paper);border:1.5px solid var(--line2);font-weight:700;}
.stButton button[kind="secondary"]:hover{border-color:var(--plum2);background:var(--ghost);color:var(--ink);}
[data-testid="stChatMessage"]{background:var(--paper);border:1px solid var(--line);border-radius:16px;padding:14px 18px;}
.section-h{font-size:20px;font-weight:800;letter-spacing:-.02em;margin:26px 0 10px;}
</style>
""",
    unsafe_allow_html=True,
)

LOGO = ('<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#180F21" stroke-width="2.4" '
        'stroke-linecap="round" stroke-linejoin="round"><polyline points="2 12 6 12 9 4 14 20 17 12 22 12"/></svg>')


def tag(text: str, kind: str = "") -> str:
    return f'<span class="tag {kind}">{esc(str(text))}</span>'


STATUS_TAG = {"matched": "ok", "paid_on_later_call": "ok", "awaiting_payment": "warn",
              "needs_review": "bad", "no_purchase": ""}


def initials(name: str) -> str:
    return "".join(p[0] for p in name.split()[:2]).upper()


# ----------------------------------------------------------------------------- Slack bot (runs in the background)


@st.cache_resource(show_spinner=False)
def start_slack_bot():
    """Starts once per server: keeps the Slack connection open while this app is running."""
    if not settings.has_slack_socket:
        return "not set up"
    try:
        from dealpulse.slack_bot import start_in_background

        start_in_background()
        return "online"
    except Exception as exc:  # noqa: BLE001
        return f"error: {exc}"


bot_status = start_slack_bot()

# ----------------------------------------------------------------------------- top band (brand, menu, title)

VIEWS = {
    "Overview": ("Sales team pulse", "Every sales call, <em>reviewed</em> and checked against real payments.",
                 "DealPulse reads your Google Meet calls, lets AI review them, and checks Airtable to see who actually paid."),
    "Meetings": ("All meetings", "Every call, with the <em>AI review</em>.",
                 "Filter by rep, objection or payment. Pick a meeting to read the summary, next steps and transcript."),
    "Ask": ("Ask in plain English", "Ask a question, get an answer <em>with proof</em>.",
            "The same assistant that answers in Slack. Each answer links to the calls it is based on."),
    "Payments": ("Airtable check", "A deal is closed only when <em>the money</em> arrives.",
                 "Each meeting is matched to the Airtable payments table by email first, then by name."),
    "Activity": ("Automation", "What ran, <em>when</em>, and how it went.",
                 "Scheduled runs, manual runs and every pause for the free Groq limit."),
}

connections = [
    ("Groq AI", settings.has_groq),
    ("Google Drive", settings.call_source == "drive" and settings.has_drive),
    ("Airtable", settings.has_airtable),
    ("Database", settings.db_kind == "postgres"),
    ("Slack bot", bot_status == "online"),
]

with st.container(key="band"):
    left, right = st.columns([1, 1.4], vertical_alignment="center")
    left.markdown(f'<div class="brand"><div class="logo">{LOGO}</div><div><b>DealPulse</b>'
                  f'<small>Sales call intelligence</small></div></div>', unsafe_allow_html=True)
    with right:
        view = st.segmented_control("Menu", list(VIEWS), default="Overview", key="view",
                                    label_visibility="collapsed") or "Overview"
    eyebrow, title, tip = VIEWS[view]
    chips = "".join(f'<span class="chip"><i class="{"on" if ok else ""}"></i>{esc(n)}</span>' for n, ok in connections)
    used = window_usage()
    st.markdown(
        f'<div class="eyebrow">{eyebrow}</div><div class="band-title">{title}</div><p class="band-tip">{tip}</p>'
        f'<div class="chips">{chips}</div>'
        f'<div class="meta">groq {used:,}/{TPM_LIMIT:,} tokens per min · model {esc(settings.agent_model)} · '
        f'today {local_today():%a %d %b %Y}</div>',
        unsafe_allow_html=True,
    )

body = st.container(key="body")


# ----------------------------------------------------------------------------- views


def run_step(label: str, fn) -> None:
    with st.status(label, expanded=True) as box:
        try:
            fn(lambda msg: box.write(msg))
            box.update(label=f"{label}: done", state="complete")
        except Exception as exc:  # noqa: BLE001
            box.update(label=f"{label}: failed", state="error")
            box.write(str(exc))


def step_card(col, key: str, n: int, title: str, text: str, button: str, enabled: bool):
    with col.container(key=f"card-{key}"):
        st.markdown(f'<div class="step-head"><span class="num">{n}</span><h3>{title}</h3></div>'
                    f'<p class="muted">{text}</p>', unsafe_allow_html=True)
        return st.button(button, key=f"btn-{key}", type="primary" if n == 1 else "secondary",
                         width="stretch", disabled=not enabled)


PERIODS = {
    "All time": lambda: (None, None),
    "This week": lambda: this_week(),
    "Last 7 days (report)": lambda: report_period(),
    "Last 30 days": lambda: (local_today() - timedelta(days=29), local_today()),
}


def overview() -> None:
    s1, s2, s3 = st.columns(3, gap="medium")
    go1 = step_card(s1, "ingest", 1, "Pull new meetings", "Find new Meet recordings in Google Drive, turn audio into text and let AI review each call.",
                    "Run now", settings.has_groq)
    go2 = step_card(s2, "match", 2, "Match payments", "Look up Airtable payments and mark the deals that were really paid.",
                    "Check Airtable", settings.has_airtable)
    go3 = step_card(s3, "report", 3, "Send weekly report", "Post each rep's calls, closed deals and close rate to the Slack channel.",
                    "Send to Slack", settings.has_slack and bool(settings.slack_report_channel))
    if go1:
        from dealpulse.ingest import ingest

        run_step("Pulling new meetings", lambda say: ingest(trigger="streamlit", progress=say))
    if go2:
        from dealpulse.airtable_sync import sync_purchases

        def _sync(say):
            r = sync_purchases(trigger="streamlit")
            say(f"{r['payments']} payments read · {r['matched']} deals closed · newly closed: {r['newly_closed'] or 'none'}")

        run_step("Matching payments", _sync)
    if go3:
        from dealpulse.slack_utils import post_weekly_report

        run_step("Sending weekly report", lambda say: say(post_weekly_report(trigger="streamlit")["text"]))

    st.markdown('<div class="section-h">Team numbers</div>', unsafe_allow_html=True)
    period = st.pills("Period", list(PERIODS), default="All time", label_visibility="collapsed") or "All time"
    start, end = PERIODS[period]()
    rows = rep_stats(start, end)
    team = team_totals(rows)
    st.markdown(
        '<div class="stats">'
        f'<div class="stat ink"><span>Meetings</span><b>{team["calls"]}</b><small>sales calls reviewed</small></div>'
        f'<div class="stat"><span>Closed deals</span><b>{team["closed"]}</b><small>payment found in Airtable</small></div>'
        f'<div class="stat coral"><span>Close rate</span><b>{team["close_rate"]:.0f}%</b><small>closed ÷ meetings</small></div>'
        f'<div class="stat plum"><span>Revenue</span><b>${team["revenue"]:,.0f}</b><small>{team["awaiting_payment"]} still awaiting payment</small></div>'
        '</div>',
        unsafe_allow_html=True,
    )
    if not rows:
        st.info("No meetings yet. Click **Run now** in step 1.")
        return

    left, right = st.columns([1.35, 1], gap="medium")
    with left.container(key="card-board"):
        trs = "".join(
            f'<tr><td><span class="avatar">{initials(r["rep"])}</span><b>{esc(r["rep"])}</b></td>'
            f'<td class="mono">{r["calls"]}</td><td class="mono">{r["closed"]}</td>'
            f'<td><div class="rate"><div class="track"><span style="width:{min(r["close_rate"], 100):.0f}%"></span></div>'
            f'<span class="mono">{r["close_rate"]:.0f}%</span></div></td>'
            f'<td class="mono">${r["revenue"]:,.0f}</td>'
            f'<td>{tag(r["awaiting_payment"], "warn") if r["awaiting_payment"] else "–"}</td></tr>'
            for r in rows
        )
        st.markdown('<p class="card-title">Rep leaderboard</p><p class="muted">Sorted by closed deals.</p>'
                    '<table class="lb"><tr><th>Rep</th><th>Calls</th><th>Closed</th><th>Close rate</th><th>Revenue</th>'
                    f'<th>Awaiting</th></tr>{trs}</table>', unsafe_allow_html=True)
    with right.container(key="card-objections"):
        calls = find_calls(start=start, end=end)
        counts = pd.Series([CATEGORY_LABELS.get(c.objection_category or "none") for c in calls]).value_counts()
        df = counts.rename_axis("Objection").reset_index(name="Calls")
        st.markdown('<p class="card-title">What holds deals back</p><p class="muted">Main objection in each meeting.</p>',
                    unsafe_allow_html=True)
        chart = (
            alt.Chart(df).mark_bar(cornerRadiusEnd=6, height=18)
            .encode(x=alt.X("Calls:Q", title=None, axis=alt.Axis(tickMinStep=1, grid=False)),
                    y=alt.Y("Objection:N", sort="-x", title=None),
                    color=alt.condition(alt.datum.Objection == "No objection", alt.value(KHAKI), alt.value(INK)),
                    tooltip=["Objection", "Calls"])
            .properties(height=max(180, 30 * len(df)))
            .configure_view(strokeWidth=0)
            .configure_axis(labelFont="Plus Jakarta Sans", labelFontSize=12, labelColor="#180F21", domain=False, ticks=False)
        )
        st.altair_chart(chart, width="stretch")

    with st.container(key="card-chart"):
        st.markdown('<p class="card-title">Calls vs closed deals per rep</p>', unsafe_allow_html=True)
        long = pd.DataFrame(rows).melt(id_vars="rep", value_vars=["calls", "closed"], var_name="What", value_name="Count")
        long["What"] = long["What"].map({"calls": "Calls", "closed": "Closed"})
        bars = (
            alt.Chart(long).mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, size=22)
            .encode(x=alt.X("rep:N", title=None, axis=alt.Axis(labelAngle=0)), xOffset="What:N",
                    y=alt.Y("Count:Q", title=None, axis=alt.Axis(tickMinStep=1)),
                    color=alt.Color("What:N", scale=alt.Scale(range=[INK, KHAKI]), legend=alt.Legend(orient="top", title=None)),
                    tooltip=["rep", "What", "Count"])
            .properties(height=260).configure_view(strokeWidth=0)
            .configure_axis(labelFont="Plus Jakarta Sans", labelColor="#180F21", gridColor="#F2F1EF", domain=False, ticks=False)
        )
        st.altair_chart(bars, width="stretch")

    with st.expander("Preview of the Saturday Slack report"):
        st.markdown(report_markdown(build_report()))


def meetings() -> None:
    calls = find_calls()
    if not calls:
        st.info("No meetings yet.")
        return
    with st.container(key="card-filters"):
        f1, f2, f3 = st.columns(3)
        rep_f = f1.selectbox("Sales rep", ["Everyone"] + sorted({c.rep_name for c in calls}))
        cat_f = f2.selectbox("Main objection", ["Any"] + list(CATEGORY_LABELS.values()))
        closed_f = f3.selectbox("Payment", ["Any", "Paid (closed)", "Not paid yet"])
    shown = [
        c for c in calls
        if (rep_f == "Everyone" or c.rep_name == rep_f)
        and (cat_f == "Any" or CATEGORY_LABELS.get(c.objection_category or "none") == cat_f)
        and (closed_f == "Any" or c.is_closed == (closed_f == "Paid (closed)"))
    ]
    st.markdown(f'<div class="section-h">{len(shown)} meetings</div>', unsafe_allow_html=True)
    table = pd.DataFrame([{
        "#": c.id, "Date": fmt_date(c.call_start), "Rep": c.rep_name, "Prospect": c.prospect_name,
        "Paid": "Yes" if c.is_closed else "No", "Payment check": c.match_status.replace("_", " "),
        "Objection": CATEGORY_LABELS.get(c.objection_category or "none"), "Said on the call": c.call_outcome,
        "Source": c.transcript_source, "Recording": c.link,
    } for c in shown])
    st.dataframe(table, hide_index=True, width="stretch", height=360,
                 column_config={"Recording": st.column_config.LinkColumn("Recording", display_text="open ↗")})

    if not shown:
        return
    pick = st.selectbox("Open a meeting", shown,
                        format_func=lambda c: f"#{c.id} · {c.prospect_name} with {c.rep_name} · {fmt_date(c.call_start)}")
    a, b = st.columns([1.6, 1], gap="medium")
    with a.container(key="card-detail"):
        st.markdown(f'<p class="card-title" style="font-size:20px">{esc(pick.prospect_name)} '
                    f'<span class="muted">with {esc(pick.rep_name)}</span></p>'
                    f'<p class="muted">{fmt_date(pick.call_start)} · {pick.duration_minutes or "?"} min · '
                    f'text from {esc(str(pick.transcript_source))}</p>', unsafe_allow_html=True)
        if pick.analysis_error and not pick.analyzed_at:
            st.error(pick.analysis_error)
        st.markdown(f"**Summary**  \n{pick.summary or '–'}")
        st.markdown(f"**Main objection** · {CATEGORY_LABELS.get(pick.objection_category or 'none')}  \n{pick.main_objection or '–'}")
        if pick.reason_not_closed:
            st.markdown(f"**Why it did not close**  \n{pick.reason_not_closed}")
        st.markdown(f"**Next steps**  \n{pick.next_steps or '–'}")
        if pick.key_moments:
            st.markdown("**Key moments**\n" + "\n".join(f"- {m}" for m in pick.key_moments))
    with b.container(key="card-paycheck"):
        kind = STATUS_TAG.get(pick.match_status, "")
        st.markdown(f'<p class="card-title">Payment check</p>{tag(pick.match_status.replace("_", " "), kind)}',
                    unsafe_allow_html=True)
        if pick.is_closed:
            st.markdown(f"**${pick.purchase_amount:,.0f}** · {pick.purchase_product or ''}  \npaid on {pick.purchase_date}")
        st.caption(pick.match_note or "")
        st.markdown(f"**Said on the call:** {pick.call_outcome}  \n**Mood:** {pick.sentiment} · "
                    f"**Interest:** {'●' * int(pick.interest_level or 0)}{'○' * (5 - int(pick.interest_level or 0))}  \n"
                    f"**Email:** {pick.prospect_email}")
        if pick.link:
            st.link_button("Open recording ↗", pick.link, width="stretch")
    with st.expander("Full transcript"):
        st.text(pick.transcript or "")


SUGGESTIONS = [
    "How many calls did Jake make this week?",
    "Which deals closed this month?",
    "Show me calls where pricing was the main objection",
    "Summarize the call with Peter Collins",
]


def ask_view() -> None:
    if "thread" not in st.session_state:
        st.session_state.thread = f"web:{uuid.uuid4()}"
        st.session_state.chat = []
    with st.container(key="card-suggest"):
        st.markdown('<p class="card-title">Try one of these</p>', unsafe_allow_html=True)
        cols = st.columns(len(SUGGESTIONS) + 1)
        clicked = None
        for col, q in zip(cols, SUGGESTIONS):
            if col.button(q, key=f"sug-{q}", width="stretch"):
                clicked = q
        if cols[-1].button("↺ New chat", width="stretch"):
            st.session_state.thread = f"web:{uuid.uuid4()}"
            st.session_state.chat = []
    st.write("")
    for role, text in st.session_state.chat:
        st.chat_message(role, avatar="🧑" if role == "user" else "⚡").markdown(text)
    typed = st.chat_input("Ask anything about your sales calls…", disabled=not settings.has_groq)
    question = typed or clicked
    if not question:
        return
    st.chat_message("user", avatar="🧑").markdown(question)
    from dealpulse.agent import ask

    with st.chat_message("assistant", avatar="⚡"):
        # The agent runs in a thread so this page can show "waiting for Groq" messages live.
        waits: queue.Queue = queue.Queue()
        result: dict = {}
        thread_id = st.session_state.thread
        worker = threading.Thread(
            target=lambda: result.update(answer=ask(question, thread_id=thread_id, on_wait=waits.put)), daemon=True)
        worker.start()
        with st.status("Reading the meetings…", expanded=False) as box:
            while worker.is_alive() or not waits.empty():
                try:
                    msg = waits.get(timeout=0.3)
                    box.update(label=msg, state="running", expanded=True)
                    box.write(msg)
                except queue.Empty:
                    pass
            box.update(label="Answer ready", state="complete", expanded=False)
        answer = result.get("answer", "Sorry, I could not answer that.")
        st.markdown(answer)
    st.session_state.chat += [("user", question), ("assistant", answer)]


def payments() -> None:
    calls = find_calls()
    left, right = st.columns([1, 2], gap="medium")
    with left.container(key="card-rules"):
        w = settings.purchase_window_days
        st.markdown(
            '<p class="card-title">How a meeting is matched</p><ul class="stepper">'
            '<li><span class="dot">1</span><div><b>Email first</b><small>Invite email = payment email. Capitals, spaces, '
            '+tags and Gmail dots are ignored.</small></div></li>'
            '<li><span class="dot">2</span><div><b>Then the full name</b><small>Only if no email matches, and only when '
            'just one prospect has that name. Unclear cases go to “needs review”.</small></div></li>'
            f'<li><span class="dot">3</span><div><b>Right dates</b><small>Paid from 1 day before to {w} days after the '
            'call. Credit goes to the latest call before the payment.</small></div></li>'
            '<li><span class="dot">4</span><div><b>Refunds don’t count</b><small>Instalments are added up. No payment yet '
            f'= “awaiting payment”, checked again every run; after {w} days = “no purchase”.</small></div></li></ul>',
            unsafe_allow_html=True,
        )
    with right:
        if not calls:
            st.info("No meetings yet.")
            return
        df = pd.DataFrame([{
            "#": c.id, "Call date": fmt_date(c.call_start), "Prospect": c.prospect_name, "Email": c.prospect_email,
            "Rep": c.rep_name, "Result": c.match_status.replace("_", " "), "Matched by": c.match_method or "–",
            "Amount $": c.purchase_amount, "Paid on": c.purchase_date, "Note": c.match_note,
        } for c in calls])
        counts = df["Result"].value_counts()
        st.markdown('<div class="stats" style="margin-top:0">' + "".join(
            f'<div class="stat {["ink", "", "coral", "plum"][i % 4]}"><span>{esc(k)}</span><b>{v}</b></div>'
            for i, (k, v) in enumerate(counts.items())) + "</div>", unsafe_allow_html=True)
        st.dataframe(df, hide_index=True, width="stretch", height=430)
    if settings.has_airtable and st.button("Show Airtable payments with no meeting"):
        from dealpulse.airtable_sync import fetch_payments, match_payments
        from dealpulse.db import utcnow

        out = match_payments(calls, fetch_payments(), settings.purchase_window_days, utcnow().date())
        st.dataframe(pd.DataFrame(out["unlinked"]), hide_index=True, width="stretch")


def activity() -> None:
    with session_scope() as s:
        runs = s.query(JobRun).order_by(JobRun.started_at.desc()).limit(40).all()
    left, right = st.columns([1.6, 1], gap="medium")
    with left.container(key="card-runs"):
        st.markdown('<p class="card-title">Automation runs</p><p class="muted">Latest first. “schedule” = GitHub '
                    'Actions (every 6 hours, report on Saturday 09:00 UTC).</p>', unsafe_allow_html=True)
        if runs:
            kinds = {"success": "ok", "failed": "bad", "running": "warn"}
            items = "".join(
                f'<li><time>{r.started_at:%d %b %H:%M} UTC</time>{tag(r.status, kinds.get(r.status, ""))}'
                f'<div><b>{esc(r.job)}</b> <span class="tag">{esc(r.trigger)}</span>'
                f'{" <span class=mono>" + str(round((r.finished_at - r.started_at).total_seconds())) + "s</span>" if r.finished_at else ""}'
                f'<div class="why">{esc((r.detail or "")[:300])}</div></div></li>'
                for r in runs
            )
            st.markdown(f'<ul class="feed">{items}</ul>', unsafe_allow_html=True)
        else:
            st.info("Nothing has run yet.")
    with right.container(key="card-groq"):
        used = window_usage()
        st.markdown(
            f'<p class="card-title">Groq free limit</p><p class="muted">{TPM_LIMIT:,} tokens per minute. When it is used '
            'up, DealPulse waits and then carries on by itself.</p>'
            f'<div class="rate" style="margin:12px 0"><div class="track"><span style="width:{min(used / TPM_LIMIT, 1) * 100:.0f}%">'
            f'</span></div><span class="mono">{used:,}</span></div>'
            f'<p class="muted mono">this session · {GROQ_STATS["calls"]} calls · {GROQ_STATS["tokens"]:,} tokens · '
            f'{GROQ_STATS["waits"]} waits ({GROQ_STATS["waited_seconds"]:.0f}s)</p>',
            unsafe_allow_html=True,
        )
        if GROQ_EVENTS:
            items = "".join(f'<li><time>{esc(e["time"][11:])}</time>{tag(e["event"], "warn")}<div class="why">'
                            f'{esc(e["message"])}</div></li>' for e in list(GROQ_EVENTS)[::-1][:30])
            st.markdown(f'<ul class="feed" style="--c:3">{items}</ul>', unsafe_allow_html=True)
        else:
            st.markdown('<p class="muted">No waits so far in this session.</p>', unsafe_allow_html=True)


with body:
    {"Overview": overview, "Meetings": meetings, "Ask": ask_view, "Payments": payments, "Activity": activity}[view]()
