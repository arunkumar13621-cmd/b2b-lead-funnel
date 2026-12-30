"""Single-file HTML dashboard: stat tiles, charts with tooltips, and table views."""
from __future__ import annotations

import html
import re
from datetime import datetime

import numpy as np

from .charts import esc, pct

THEME = """
:root{color-scheme:light;--surface-1:#ffffff;--page:#f9f9f9;--text-primary:#191919;--text-secondary:#666666;
--grid:#e7e7e7;--axis:#c2c2c2;--series-1:#257de0;--series-2:#f47230;--neutral:#a3a3a3;
--border:rgba(11,11,11,0.10);--focus:#257de0}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])){color-scheme:dark;--surface-1:#191919;
--page:#0b0b0b;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;--series-1:#338ced;
--series-2:#e76624;--neutral:#6b6b6b;--border:rgba(255,255,255,0.10);--focus:#338ced}}
:root[data-theme="dark"]{color-scheme:dark;--surface-1:#191919;--page:#0b0b0b;--text-primary:#efefef;
--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;--series-1:#338ced;--series-2:#e76624;--neutral:#6b6b6b;
--border:rgba(255,255,255,0.10);--focus:#338ced}
"""

PAGE_CSS = """
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--text-primary);font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1440px;margin:0 auto;padding:28px 28px 48px}
h1{font-size:22px;margin:0 0 4px;font-weight:650}
h2{font-size:15px;margin:0 0 10px;font-weight:600}
p{margin:0 0 8px}
.sub{color:var(--text-secondary);max-width:980px}
.top{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;margin-bottom:18px}
button{font:inherit;color:var(--text-primary);background:var(--surface-1);border:1px solid var(--border);border-radius:8px;padding:6px 12px;cursor:pointer}
.kpis{display:grid;grid-template-columns:1.4fr repeat(4,1fr);gap:12px;margin-bottom:12px}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:12px;padding:16px 18px}
.hero .value{font-size:52px;font-weight:600;line-height:1.05}
.tile .value{font-size:26px;font-weight:600;line-height:1.2}
.label{color:var(--text-secondary);font-size:13px}
.note{color:var(--text-secondary);font-size:12.5px;margin-top:6px}
.grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-bottom:12px}
.full{margin-bottom:12px}
svg.chart{width:100%;height:auto;display:block}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid);vertical-align:top}
th{color:var(--text-secondary);font-weight:600}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
details{margin-top:12px}
summary{cursor:pointer;font-weight:600;padding:6px 0}
#tip{position:fixed;pointer-events:none;z-index:10;background:var(--surface-1);color:var(--text-primary);
border:1px solid var(--border);border-radius:8px;padding:8px 10px;font-size:12.5px;max-width:340px;
box-shadow:0 4px 16px rgba(0,0,0,.12)}
#tip strong{display:block;margin-bottom:2px}
ul.defs{margin:6px 0 0 18px;padding:0}
ul.defs li{margin-bottom:4px}
@media (max-width:1000px){.kpis{grid-template-columns:repeat(2,1fr)}.grid2{grid-template-columns:1fr}}
"""

SCRIPT = """
const tip=document.getElementById('tip');
function place(x,y){const r=tip.getBoundingClientRect();let l=x+14,t=y+14;
if(l+r.width>innerWidth-8)l=x-r.width-14;if(t+r.height>innerHeight-8)t=y-r.height-14;
tip.style.left=Math.max(8,l)+'px';tip.style.top=Math.max(8,t)+'px';}
function show(el,x,y){tip.replaceChildren();el.dataset.tip.split('|').forEach((line,i)=>{
const d=document.createElement(i===0?'strong':'div');d.textContent=line;tip.appendChild(d);});
tip.hidden=false;place(x,y);}
document.querySelectorAll('.tip').forEach(el=>{
el.addEventListener('mousemove',e=>show(el,e.clientX,e.clientY));
el.addEventListener('mouseleave',()=>{tip.hidden=true;});
el.addEventListener('focus',()=>{const b=el.getBoundingClientRect();show(el,b.left+b.width/2,b.top);});
el.addEventListener('blur',()=>{tip.hidden=true;});});
const btn=document.getElementById('theme');
btn.addEventListener('click',()=>{const root=document.documentElement;
const dark=root.dataset.theme? root.dataset.theme==='dark' : matchMedia('(prefers-color-scheme: dark)').matches;
root.dataset.theme=dark?'light':'dark';btn.textContent=dark?'Dark mode':'Light mode';});
"""


def _strip_mark_titles(svg: str) -> str:
    """The dashboard has its own tooltip, so drop the per-mark native ones."""
    return re.sub(r'(<g class="tip"[^>]*>)<title>.*?</title>', r"\1", svg)


def _title(svg: str) -> str:
    found = re.search(r'<title id="[^"]+-t">(.*?)</title>', svg)
    return html.unescape(found.group(1)) if found else ""


def _p(value: float) -> str:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "reference"
    return "under 0.001" if value < 0.001 else f"{value:.3f}"


def _table(head: list[tuple[str, bool]], rows: list[list[str]]) -> str:
    th = "".join(f'<th class="{"n" if num else ""}">{esc(h)}</th>' for h, num in head)
    body = "".join("<tr>" + "".join(f'<td class="{"n" if head[i][1] else ""}">{esc(c)}</td>'
                                    for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def channel_rows(ch) -> list[list[str]]:
    return [[r.channel, f"{r.leads:,}", pct(r.share_of_leads), f"{pct(r.signed_rate)} ({r.signed_in_window})",
             f"{pct(r.active_rate)} ({r.active_sellers} of {r.deals_scored})",
             f"{r.active_per_1000:.0f} ({r.active_per_1000_lo:.0f} to {r.active_per_1000_hi:.0f})",
             _p(r.signed_p_holm), _p(r.active_p_holm)]
            for r in ch.itertuples()]


CHANNEL_HEAD = [("Lead source", False), ("Leads", True), ("Share of leads", True), ("Signed within 90 days", True),
                ("Sold within 90 days of signing", True), ("Active sellers per 1,000 leads (95% interval)", True),
                ("Signed rate vs organic, adjusted p", True), ("Sold rate vs organic, adjusted p", True)]


def render_dashboard(res: dict) -> str:
    s, t, charts = res["summary"], res["tables"], {k: _strip_mark_titles(v) for k, v in res["charts"].items()}
    ov = s["overall"]
    cov = s["coverage"]
    checks = res["checks"]
    counts = checks.status.value_counts().to_dict()
    unknown_share = t["channels"].set_index("channel").loc["Unknown source", "share_of_leads"]
    mix = s["mix"]
    m = t["monthly"]
    monthly_rows = [[r.contact_month.strftime("%b %Y"), f"{r.leads:,}", str(r.signed_in_window), pct(r.signed_rate),
                     pct(r.lcl) if r.in_cohort else "", pct(r.ucl) if r.in_cohort else "", r.signal]
                    for r in m.itertuples()]
    page_rows = [[r.landing_page_id, f"{r.leads:,}", str(r.signed_in_window), pct(r.raw_rate), pct(r.adjusted_rate),
                  f"{pct(r.interval_lo)} to {pct(r.interval_hi)}", r.verdict, r.main_channel]
                 for r in t["landing_pages"].itertuples()]
    check_rows = [[c.id, c.title, c.status, c.observed, c.note] for c in checks.itertuples()]
    bp = s["biggest_pages"]
    low = s["low_signing_channels"]
    mix_line = ""
    if mix:
        month = datetime.strptime(mix['month'], '%Y-%m').strftime('%B %Y')
        mix_line = (f"In {month}, the share fell to {pct(mix['actual_rate'])}. Lead-source mix explains only "
                    f"{abs(mix['mix_effect']) * 100:.1f} points of the {abs(mix['actual_rate'] - mix['baseline_rate']) * 100:.1f}-point drop; "
                    f"the rest happened inside the sources.")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>B2B lead funnel dashboard</title><style>{THEME}{PAGE_CSS}</style></head>
<body><main>
<div class="top"><div>
<h1>B2B lead funnel: from lead to signed seller to first sale</h1>
<p class="sub">Real, anonymized Olist marketplace data. Businesses that asked to sell on the marketplace (leads), the deals
that signed them, and their orders. Scored cohort: {ov['cohort_leads']:,} leads with first contact from Jan 1 to May 31, 2018.
Data checks: {counts.get('pass', 0)} passed, {counts.get('warn', 0)} warnings handled, {counts.get('info', 0)} notes, {counts.get('fail', 0)} failed.</p>
</div><button id="theme" type="button">Dark mode</button></div>

<section class="kpis">
<div class="card hero"><div class="label">Active sellers per 1,000 leads</div><div class="value">{ov['active_per_1000']:.0f}</div>
<div class="note">95% interval {ov['active_per_1000_ci'][0]:.0f} to {ov['active_per_1000_ci'][1]:.0f}. Signed within 90 days and sold within 90 days of signing.</div></div>
<div class="card tile"><div class="label">Leads signed within 90 days</div><div class="value">{pct(ov['signed_rate'])}</div>
<div class="note">{ov['signed_in_window']:,} of {ov['cohort_leads']:,} leads</div></div>
<div class="card tile"><div class="label">Signed sellers with a sale within 90 days</div><div class="value">{pct(ov['active_rate'])}</div>
<div class="note">{ov['active_sellers']} of {ov['deals_scored']} sellers with a full 90-day window</div></div>
<div class="card tile"><div class="label">Median days to sign</div><div class="value">{ov['median_days_to_sign']:.1f}</div>
<div class="note">Leads that signed within 90 days</div></div>
<div class="card tile"><div class="label">Leads with no recorded source</div><div class="value">{pct(unknown_share)}</div>
<div class="note">{pct(bp['unknown_source_share_on_biggest_pages'], 0)} of them came in through the two biggest landing pages</div></div>
</section>

<section class="grid2">
<div class="card"><h2>{esc(_title(charts['yield']))}</h2>{charts['yield']}<p class="note">Social, email and display bring {pct(low['share_of_leads'], 0)} of leads but
{pct(low['share_of_signed'], 0)} of signed sellers. Paid search sellers were more likely to make a first sale within 90 days, but that
gap is not firm once seven comparisons are adjusted for.</p></div>
<div class="card"><h2>{esc(_title(charts['signed']))}</h2>{charts['signed']}<p class="note">Organic and paid search sign at the same rate. Unknown-source leads look best because most of them
landed on the two strongest pages.</p></div>
</section>

<section class="card full"><h2>{esc(_title(charts['monthly']))}</h2>{charts['monthly']}<p class="note">{esc(mix_line)}</p></section>

<section class="grid2">
<div class="card"><h2>{esc(_title(charts['pages']))}</h2>{charts['pages']}<p class="note">{s['landing_pages']['pages_shown']} of {s['landing_pages']['pages_in_cohort']} pages
have {s['landing_pages']['min_leads']} or more leads and hold {pct(s['landing_pages']['share_of_leads_on_pages_shown'], 0)} of leads.
With the lead source held fixed, the two biggest pages had {bp['mh_odds_ratio']:.1f} times the odds of signing (Mantel-Haenszel, p under 0.001).</p></div>
<div class="card"><h2>{esc(_title(charts['time_to_sign']))}</h2>{charts['time_to_sign']}<p class="note">Median {s['time_to_sign']['median']:.1f} days for 2018 leads that signed;
{s['time_to_sign']['signed_after_90_days']} of {s['time_to_sign']['signed_ever']} took more than 90 days.</p></div>
</section>

<section class="card full"><h2>Lead sources (table view)</h2>{_table(CHANNEL_HEAD, channel_rows(t['channels']))}
<p class="note">Adjusted p-values use the Holm method across the seven comparisons with organic search.</p></section>

<section class="card full">
<details><summary>Monthly cohorts (table view)</summary>{_table([("Month", False), ("Leads", True), ("Signed within 90 days", True), ("Share", True), ("Lower limit", True), ("Upper limit", True), ("Status", False)], monthly_rows)}</details>
<details><summary>Landing pages (table view)</summary>{_table([("Landing page", False), ("Leads", True), ("Signed", True), ("Raw share", True), ("Adjusted", True), ("90% interval", True), ("Verdict", False), ("Main source", False)], page_rows)}</details>
<details><summary>Data checks</summary>{_table([("ID", False), ("Check", False), ("Status", False), ("Observed", False), ("Note", False)], check_rows)}</details>
<details open><summary>How to read these numbers</summary><ul class="defs">
<li><b>Lead:</b> a business that filled in a landing page form asking to sell on the marketplace (a marketing qualified lead).</li>
<li><b>Signed within 90 days:</b> the deal was won within 90 days of first contact. Every 2018 lead has a full 90-day window.</li>
<li><b>Sold within 90 days of signing:</b> at least one order that was not canceled or unavailable. Scored only for sellers who signed
early enough for the order file (complete through {cov['orders_last_complete_day']}) to cover all 90 days.</li>
<li><b>Active sellers per 1,000 leads:</b> 1,000 x share signed x share sold. Intervals come from 4,000 bootstrap draws.</li>
<li><b>Limits:</b> there is no cost data, so this is not cost per seller. A seller with no order in the file may still have sold, so
the sold rate is a lower bound best used to compare sources. Sources are observational, so a gap can reflect the audience a
source brings rather than the source itself.</li></ul></details>
</section>
</main><div id="tip" role="tooltip" hidden></div><script>{SCRIPT}</script></body></html>
"""
