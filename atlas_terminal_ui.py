"""ATLAS presentation components (visual only; no pricing or financial logic).

Uses Streamlit's native theme via .streamlit/config.toml and CSS for small,
brand-specific refinements. Keep modelling in the existing engine modules.
"""
from html import escape

import streamlit as st

CSS = r"""
<style>
:root {
  --at-bg:#080f18; --at-panel:#101c2b; --at-panel-hi:#142235;
  --at-stroke:#26384b; --at-stroke-hi:#37516c;
  --at-text:#e7eef7; --at-dim:#8fa2b8;
  --at-cyan:#43d9cb; --at-blue:#67aaff;
  --at-red:#ff7786; --at-amber:#f5c46a;
}
html, body, [data-testid="stAppViewContainer"], .stApp {
  background:#080f18 !important; color:var(--at-text);
}
[data-testid="stMain"] {
  background:
    radial-gradient(circle at 88% 0%, rgba(56,121,155,.105),transparent 32%),
    linear-gradient(180deg,#09121d 0%,#080f18 38%) !important;
}
/* Ensure the hero starts BELOW Streamlit's floating toolbar, including while scrolling. */
[data-testid="stMainBlockContainer"], .main .block-container, .block-container {
  max-width:1510px !important;
  padding-top:6.25rem !important;
  padding-bottom:3.1rem !important;
  padding-left:2.5rem !important;
  padding-right:2.5rem !important;
}
[data-testid="stHeader"] {background:rgba(8,15,24,.96) !important; border-bottom:1px solid #18283a;}
[data-testid="stToolbar"] {color:var(--at-dim);}
[data-testid="stSidebar"] {
  background:#0d1723 !important; border-right:1px solid #243549 !important;
}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap:.83rem;}
[data-testid="stSidebar"] hr {border-color:#25364b !important;margin:.8rem 0 !important;}
[data-testid="stSidebar"] .block-container {padding:1rem !important;}
[data-testid="stSidebar"] [data-testid="stSidebarContent"] {padding-top:2.0rem;}
[data-testid="stSidebar"] div[role="radiogroup"] {gap:.15rem;}
[data-testid="stSidebar"] div[role="radiogroup"] label {
  border:1px solid transparent; padding:.4rem .55rem; border-radius:5px;
  min-height:2.15rem; transition:background .12s;
}
[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
  background:#172638; border-color:#26384c;
}
[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
  background:#163042;border-color:#276e70;
}
[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p {
  color:#b9fff0 !important;font-weight:700;
}
.atlas-brand {display:flex;align-items:center;gap:12px;padding:2px 2px 4px;}
.atlas-logo {
  height:42px;width:42px;display:flex;align-items:center;justify-content:center;
  border:1px solid #3b7778;background:linear-gradient(145deg,#153743,#10222f);
  color:#75f4df;font:700 24px/1 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  clip-path:polygon(0 0,86% 0,100% 14%,100% 100%,14% 100%,0 86%);
}
.atlas-brand-name {color:#f1f7ff;font:800 24px/1.05 ui-sans-serif,system-ui;letter-spacing:-.07em;}
.atlas-brand-sub {margin-top:4px;font:600 9px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace;
  color:#8ca5b8;letter-spacing:.10em;}
.atlas-side-label {
  color:#8ba0b6; font:700 10px/1.35 ui-monospace,SFMono-Regular,Menlo,monospace;
  letter-spacing:.14em;text-transform:uppercase;
  /* Give sidebar headings room before the nav items and new-case form. */
  display:block; padding:6px 3px 15px;
}
.atlas-side-status {border:1px solid #2c4156;background:#111f2f;padding:11px 12px;border-radius:7px;}
.atlas-side-status .name {font:700 17px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;color:#d7fff6;}
.atlas-side-status .sub {font:500 10px/1.6 ui-monospace,SFMono-Regular,Menlo,monospace;color:#8da3b8;}
.atlas-hero {
  position:relative;border:1px solid #2a4256;
  border-left:3px solid #43d9cb;background:#0d1927;
  border-radius:5px; padding:22px 26px 20px; margin:5px 0 20px;
  box-shadow:0 10px 25px rgba(0,0,0,.14);
}
.atlas-hero .meta {display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;
  color:#7f9fb3;font:700 10px/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  letter-spacing:.14em;}
.atlas-hero .meta .state {color:#5de5d0;}
.atlas-hero .wordmark {font:800 clamp(38px,4vw,58px)/1.09 ui-sans-serif,system-ui,-apple-system;
  letter-spacing:-.075em;color:#eef9ff;margin:14px 0 8px;}
.atlas-hero .wordmark em {color:#43d9cb;font-style:normal;}
.atlas-hero .lead {font:500 15px/1.65 ui-sans-serif,system-ui;color:#bccddd;
  max-width:910px;margin:0;}
.atlas-hero .capabilities {margin-top:16px;display:flex;gap:9px;flex-wrap:wrap;}
.atlas-chip {border:1px solid #2a4155;border-radius:3px;background:#111f2e;
  color:#9cb0c5;padding:6px 9px;font:600 10px/1.2 ui-monospace,SFMono-Regular,Menlo,monospace;
  letter-spacing:.045em;}
.atlas-chip .mark {color:#49d8c9;margin-right:7px;}
.atlas-casebar {display:grid;grid-template-columns:1.1fr 1fr 1fr 1fr;gap:1px;
  background:#27394d;border:1px solid #27394d;border-radius:5px;overflow:hidden;margin:3px 0 18px;}
.atlas-casebar .cell {padding:11px 15px;background:#0e1a28;min-width:0;}
.atlas-casebar .k {font:700 9px/1.3 ui-monospace,SFMono-Regular,Menlo,monospace;
 color:#7f94aa;letter-spacing:.12em;text-transform:uppercase;}
.atlas-casebar .v {font:700 14px/1.55 ui-monospace,SFMono-Regular,Menlo,monospace;
 color:#dfecfa;overflow-wrap:anywhere;}
.atlas-casebar .v.pos {color:#43d9cb;}
.atlas-casebar .v.warn {color:#f5c46a;}
.atlas-section {display:flex;align-items:flex-start;gap:15px;margin:26px 0 14px;}
.atlas-section .index {border:1px solid #315062;color:#58d8ce;background:#102531;
 border-radius:3px;font:700 11px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;
 padding:6px 7px;margin-top:3px;}
.atlas-section h2 {color:#eaf2fc !important;font-size:1.5rem !important;font-weight:700 !important;
 letter-spacing:-.04em !important;line-height:1.18 !important;margin:0 0 5px!important;}
.atlas-section p {color:#8da4ba;font:400 13px/1.55 ui-sans-serif,system-ui;
 margin:0!important;max-width:1000px;}
.atlas-kpi-grid {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:16px 0 24px;}
.atlas-kpi {min-width:0;min-height:170px;display:flex;flex-direction:column;
 border:1px solid #2a3e52;border-top:2px solid #3a5569;
 border-radius:5px;background:#101e2e;padding:16px 16px 14px;}
.atlas-kpi .label {font:700 10px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;
 letter-spacing:.085em;color:#9aadc1;text-transform:uppercase;margin-bottom:8px;}
.atlas-kpi .value {font:700 clamp(20px,2.4vw,32px)/1.14 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
 color:#e9f1fa;letter-spacing:-.055em;white-space:nowrap;}
.atlas-kpi .value.neg {color:#ff8490;}.atlas-kpi .value.pos {color:#52e1c2;}
.atlas-kpi .desc {font:500 11px/1.55 ui-sans-serif,system-ui;color:#8298ad;
 margin-top:7px;margin-bottom:16px;}
/* Flex pushes every accent rule to the SAME bottom position, even for wrapped captions. */
.atlas-kpi .accent {height:2px;flex:0 0 2px;background:#34475c;margin-top:auto;}
.atlas-kpi .accent.neg {background:#ff8490;}.atlas-kpi .accent.pos {background:#52e1c2;}
.atlas-status-row {display:flex;gap:10px;flex-wrap:wrap;margin:11px 0 16px;}
.atlas-status {display:flex;align-items:center;gap:9px;border:1px solid #283e52;
 background:#101d2c;border-radius:4px;padding:9px 13px;font:600 12px ui-monospace,SFMono-Regular,Menlo,monospace;color:#a9bad0;}
.atlas-status .dot {height:7px;width:7px;border-radius:50%;background:#43d9cb;}
.atlas-status.unavailable .dot {background:#f3bd62;}
.atlas-status b {color:#dae9f7;font-weight:600;}
.atlas-empty {background:#101c2b;border:1px dashed #37516a;border-radius:6px;
 padding:15px 17px;margin:17px 0;color:#aebfd2;}
.atlas-footer {font:500 10px/1.65 ui-monospace,SFMono-Regular,Menlo,monospace;
 color:#758ba1;border-top:1px solid #223449;padding-top:18px;margin-top:36px;letter-spacing:.04em;}
/* Keep the terminal tight: squared surfaces, hairline strokes, readable values. */
[data-testid="stMetric"] {background:#101e2e!important;border:1px solid #2a3f53;
 border-radius:5px;padding:15px 16px!important;}
[data-testid="stMetricLabel"] {color:#9aadc1!important;letter-spacing:.03em;}
[data-testid="stMetricValue"] {color:#e8f3ff!important;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace!important;}
[data-testid="stVerticalBlockBorderWrapper"] {background:#0e1c2b;
 border-color:#283e52!important;border-radius:5px!important;}
[data-testid="stDataFrame"] {border:1px solid #293d52!important;border-radius:4px!important;}
[data-testid="stExpander"] {border:1px solid #2b4054!important;border-radius:5px!important;background:#101c2a;}
[data-testid="stSlider"] [role="slider"] {background:#43d9cb!important;border-color:#43d9cb!important;}
[data-testid="stSlider"] [data-baseweb="slider"] div[role="progressbar"] {background:#43d9cb!important;}
[data-testid="stForm"] {background:#101d2b;border:1px solid #283d51;border-radius:5px;padding:10px 11px 16px;}
div[data-baseweb="input"] > div,div[data-baseweb="select"] > div,
[data-testid="stDateInput"] div[data-baseweb="input"] > div {
 background:#0c1927!important;border-color:#30475c!important;border-radius:4px!important;
}
div[data-baseweb="input"] input {color:#e5effb!important;}
.stButton button,.stDownloadButton button,.stFormSubmitButton button {
 border-radius:4px!important;border:1px solid #365671!important;
 background:#142b40!important;color:#d9edf8!important;
 font-weight:650!important;transition:background .14s, border-color .14s;
}
.stButton button:hover,.stDownloadButton button:hover,.stFormSubmitButton button:hover {
 border-color:#48a5ac!important;background:#1b3a4d!important;color:#fff!important;
}
.stFormSubmitButton button[kind="primary"] {background:#15736d!important;border-color:#259e8f!important;color:#f5ffff!important;}
.stFormSubmitButton button[kind="primary"]:hover {background:#188579!important;}
[data-testid="stAlert"] {border:1px solid #354f63!important;border-radius:5px!important;}
[data-testid="stMarkdownContainer"] h1,[data-testid="stMarkdownContainer"] h2,
[data-testid="stMarkdownContainer"] h3 {letter-spacing:-.035em;}
[class*="st-key-atlas_readout"] {
  background:#112533; border-color:#356476!important;
  border-left:4px solid #43D9CB!important; padding:1rem 1.25rem!important;
}
[class*="st-key-atlas_readout"] h3 {color:#aff7eb;}
[class*="st-key-atlas_readout"] p {line-height:1.6;}
[class*="st-key-atlas_plain_english"] {
  width:100%; background:#12202b; border-color:#345467!important;
  padding:1rem 1.25rem!important;
}
[class*="st-key-atlas_plain_english"] p {line-height:1.6;}
.stMarkdown hr {border-color:#293b50!important;margin:20px 0!important;}
@media (max-width:950px) {
 [data-testid="stMainBlockContainer"],.main .block-container,.block-container {
   padding-left:1.25rem!important;padding-right:1.25rem!important;padding-top:5.6rem!important;
 }
 .atlas-casebar {grid-template-columns:repeat(2,minmax(0,1fr));}
 .atlas-kpi-grid {grid-template-columns:repeat(2,minmax(0,1fr));}
 .atlas-hero {padding:18px 18px 20px;}
}
@media (max-width:520px) {
 .atlas-casebar,.atlas-kpi-grid {grid-template-columns:1fr;}
 .atlas-wordmark {font-size:35px;}
}
</style>
"""


def inject_theme() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def sidebar_identity() -> None:
    st.markdown('''<div class="atlas-brand"><div class="atlas-logo">A</div>
        <div><div class="atlas-brand-name">ATLAS</div>
        <div class="atlas-brand-sub">MARKETS · FINANCIALS · CREDIT<br>RESEARCH TERMINAL / 2.3.1</div></div></div>''',
        unsafe_allow_html=True)


def sidebar_caption(value: str) -> None:
    st.markdown(f'<div class="atlas-side-label">{escape(value)}</div>',unsafe_allow_html=True)


def hero() -> None:
    st.markdown('''<div class="atlas-hero">
      <div class="meta"><span>ATLAS // FINANCIAL INTELLIGENCE WORKSTATION</span>
      <span class="state">● RESEARCH MODE / LOCAL</span></div>
      <div class="wordmark">ATLAS<em>.</em></div>
      <p class="lead">An event-driven research terminal connecting price action, SEC fundamentals, earnings attribution and operating-risk scenarios.</p>
      <div class="capabilities">
        <span class="atlas-chip"><span class="mark">01</span>MARKET SIGNAL</span>
        <span class="atlas-chip"><span class="mark">02</span>SEC INTELLIGENCE</span>
        <span class="atlas-chip"><span class="mark">03</span>VALUATION</span>
        <span class="atlas-chip"><span class="mark">04</span>RISK LAB</span>
      </div>
    </div>''',unsafe_allow_html=True)


def casebar(ticker: str, benchmark: str, event: str, cutoff: str, source: str) -> None:
    mode = 'SAVED / CHECK FRESHNESS' if 'fallback' in str(source).lower() else 'YAHOO / LIVE FETCH'
    mode_class = 'warn' if 'fallback' in str(source).lower() else 'pos'
    cards = [
        ('RESEARCH PAIR', f'{ticker} / {benchmark}', ''),
        ('EVENT SESSION', event, ''),
        ('FILING CUTOFF', cutoff, ''),
        ('PRICE SOURCE', mode, mode_class),
    ]
    body = ''.join(
        f'<div class="cell"><div class="k">{escape(label)}</div>'
        f'<div class="v {tone}">{escape(str(value))}</div></div>'
        for label,value,tone in cards
    )
    st.markdown('<div class="atlas-casebar">'+body+'</div>',unsafe_allow_html=True)


def sidebar_case(ticker: str, benchmark: str, event: str, cutoff: str) -> None:
    st.markdown(f'''<div class="atlas-side-status">
      <div class="name">{escape(ticker)} / {escape(benchmark)}</div>
      <div class="sub">EVENT {escape(event)}<br>CUTOFF {escape(cutoff)}</div>
    </div>''',unsafe_allow_html=True)


def section(index: str, heading: str, detail: str = '') -> None:
    st.markdown(f'''<div class="atlas-section"><div class="index">{escape(index)}</div>
      <div><h2>{escape(heading)}</h2><p>{escape(detail)}</p></div></div>''',unsafe_allow_html=True)


def kpis(cards: list[tuple[str, str, str, str]]) -> None:
    """Each card: (label, value, caption, tone), tone in {'pos','neg',''} only."""
    blocks=[]
    for label,value,desc,tone in cards:
        tone = tone if tone in ('pos','neg') else ''
        blocks.append(f'''<div class="atlas-kpi"><div class="label">{escape(label)}</div>
          <div class="value {tone}">{escape(value)}</div><div class="desc">{escape(desc)}</div>
          <div class="accent {tone}"></div></div>''')
    st.markdown('<div class="atlas-kpi-grid">'+''.join(blocks)+'</div>',unsafe_allow_html=True)


def statuses(cards: list[tuple[str,bool]]) -> None:
    blocks=[]
    for label,available in cards:
        blocks.append(f'''<div class="atlas-status {'available' if available else 'unavailable'}">
        <span class="dot"></span><b>{escape(label)}</b>
        <span>{'AVAILABLE' if available else 'UNAVAILABLE'}</span></div>''')
    st.markdown('<div class="atlas-status-row">'+''.join(blocks)+'</div>', unsafe_allow_html=True)


def workspace_card(title: str, description: str) -> None:
    st.markdown(f'**{escape(title)}**')
    st.caption(description)


def footer() -> None:
    st.markdown('''<div class="atlas-footer">ATLAS // INDEPENDENT FINANCIAL RESEARCH PROTOTYPE
    &nbsp; • &nbsp; NOT INVESTMENT ADVICE &nbsp; • &nbsp; VERIFY MODEL ASSUMPTIONS & SOURCE DATA BEFORE PUBLICATION</div>''',
        unsafe_allow_html=True)

# All chart helpers are display-only: their input numbers come from ATLAS engines.
def _finish_chart(chart):
    return (chart.configure_view(stroke=None, fill="#101c2b")
            .configure_axis(labelColor="#94aac0", titleColor="#b9cbdd", gridColor="#223449", tickColor="#344b62", domainColor="#344b62", labelFontSize=11, titleFontSize=11)
            .configure_legend(labelColor="#c3d4e3", titleColor="#c3d4e3", labelFontSize=11))


def market_chart(performance) -> None:
    import altair as alt
    chart_data = performance.rename_axis('Date').reset_index().melt(
        'Date', var_name='Asset', value_name='Cumulative return (%)')
    assets = list(performance.columns)
    palette = ['#43D9CB', '#7C9EFA', '#F5C46A', '#C7A9EF']
    colors = palette[:len(assets)]
    chart = (alt.Chart(chart_data)
             .mark_line(strokeWidth=2.8)
             .encode(
                x=alt.X('Date:T', title=None, axis=alt.Axis(format='%b %d', labelAngle=0)),
                y=alt.Y('Cumulative return (%):Q', title='Rebased return (%)'),
                color=alt.Color('Asset:N', scale=alt.Scale(domain=assets,range=colors),
                                legend=alt.Legend(title=None, orient='top')),
                tooltip=[alt.Tooltip('Date:T', title='Date'), alt.Tooltip('Asset:N'),
                         alt.Tooltip('Cumulative return (%):Q', format='+.2f', title='Return (%)')],
             )
             .properties(height=290))
    st.altair_chart(_finish_chart(chart), width='stretch')


def contribution_chart(effects) -> None:
    import altair as alt
    data = effects.rename_axis('Driver').reset_index()
    chart = (alt.Chart(data).mark_bar(size=28,cornerRadiusEnd=3)
             .encode(x=alt.X('Contribution (pp):Q', title='Share price contribution (pp)'),
                     y=alt.Y('Driver:N', title=None,sort=None),
                     color=alt.condition(alt.datum['Contribution (pp)'] >= 0,
                                         alt.value('#43D9CB'),alt.value('#FF7786')),
                     tooltip=[alt.Tooltip('Driver:N'),
                              alt.Tooltip('Contribution (pp):Q', format='+.2f')])
             .properties(height=150))
    st.altair_chart(_finish_chart(chart),width='stretch')


def scenario_chart(display) -> None:
    import altair as alt
    data = display.rename_axis('Scenario').reset_index()
    chart = (alt.Chart(data).mark_bar(cornerRadiusEnd=2)
             .encode(x=alt.X('Scenario:N', title=None, sort=None,
                             axis=alt.Axis(labelAngle=0)),
                     y=alt.Y('Operating income ($bn):Q', title='Operating income (USD bn)'),
                     color=alt.condition(alt.datum['Operating income ($bn)'] >= 0,
                                         alt.value('#43D9CB'),alt.value('#FF7786')),
                     tooltip=[alt.Tooltip('Scenario:N'),
                              alt.Tooltip('Operating income ($bn):Q',format=',.2f')])
             .properties(height=250))
    st.altair_chart(_finish_chart(chart),width='stretch')


def headroom_chart(display) -> None:
    import altair as alt
    frame = display.copy().rename_axis('Revenue decline (%)').reset_index()
    data = frame.melt('Revenue decline (%)',var_name='Series',value_name='Operating income ($bn)')
    series = list(display.columns)
    colors = ['#43D9CB','#7C9EFA','#F5C46A']
    chart = (alt.Chart(data).mark_line(strokeWidth=2.3)
             .encode(x=alt.X('Revenue decline (%):Q',title='Revenue decline (%)'),
                     y=alt.Y('Operating income ($bn):Q',title='Operating income (USD bn)'),
                     color=alt.Color('Series:N',scale=alt.Scale(domain=series,range=colors[:len(series)]),
                                     legend=alt.Legend(title=None,orient='top')),
                     tooltip=[alt.Tooltip('Revenue decline (%):Q',format='.0f'),
                              alt.Tooltip('Series:N'),
                              alt.Tooltip('Operating income ($bn):Q',format=',.2f')])
             .properties(height=300))
    st.altair_chart(_finish_chart(chart),width='stretch')


def benchmark_sensitivity_chart(results, car_column="3-day CAR (pp)") -> None:
    """Model-adjusted CAR by benchmark; preserves each numerical result exactly."""
    import altair as alt
    data = results[[car_column]].rename_axis("Benchmark").reset_index()
    chart = (alt.Chart(data).mark_bar(cornerRadiusEnd=3, size=34)
             .encode(
                 x=alt.X("Benchmark:N", title=None, sort=None,
                         axis=alt.Axis(labelAngle=0)),
                 y=alt.Y(f"{car_column}:Q", title="Cumulative abnormal return (pp)"),
                 color=alt.condition(alt.datum[car_column] < 0,
                                     alt.value("#FF7786"), alt.value("#43D9CB")),
                 tooltip=[alt.Tooltip("Benchmark:N"),
                          alt.Tooltip(f"{car_column}:Q", format="+.2f")],
             ).properties(height=245))
    st.altair_chart(_finish_chart(chart), width="stretch")
