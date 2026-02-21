import streamlit as st
import sqlite3
import json
from datetime import datetime

# ── DB setup ──────────────────────────────────────────────────────────────────
DB = "timeline.db"

def get_conn():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_conn() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            title     TEXT    NOT NULL,
            dt        TEXT    NOT NULL,
            desc      TEXT,
            color     TEXT    DEFAULT '#3b82f6',
            smc_phase TEXT    DEFAULT 'Accumulation',
            created   TEXT    DEFAULT (datetime('now'))
        )""")

def get_events():
    with get_conn() as c:
        rows = c.execute("SELECT * FROM events ORDER BY dt").fetchall()
    return [dict(r) for r in rows]

def add_event(title, dt, desc, color, smc_phase):
    with get_conn() as c:
        c.execute("INSERT INTO events (title,dt,desc,color,smc_phase) VALUES (?,?,?,?,?)",
                  (title, dt, desc, color, smc_phase))

def update_event(eid, title, dt, desc, color, smc_phase):
    with get_conn() as c:
        c.execute("UPDATE events SET title=?,dt=?,desc=?,color=?,smc_phase=? WHERE id=?",
                  (title, dt, desc, color, smc_phase, eid))

def delete_event(eid):
    with get_conn() as c:
        c.execute("DELETE FROM events WHERE id=?", (eid,))

init_db()

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(page_title="SMC Timeline", layout="wide", page_icon="📈")

SMC_PHASES = [
    "Accumulation", "Manipulation", "Distribution",
    "Markup", "Markdown", "Break of Structure (BOS)",
    "Change of Character (CHoCH)", "Order Block", "Fair Value Gap (FVG)",
    "Liquidity Sweep", "Mitigation Block"
]

PHASE_COLORS = {
    "Accumulation":              "#22c55e",
    "Manipulation":              "#f59e0b",
    "Distribution":              "#ef4444",
    "Markup":                    "#3b82f6",
    "Markdown":                  "#8b5cf6",
    "Break of Structure (BOS)":  "#06b6d4",
    "Change of Character (CHoCH)":"#ec4899",
    "Order Block":               "#f97316",
    "Fair Value Gap (FVG)":      "#84cc16",
    "Liquidity Sweep":           "#e11d48",
    "Mitigation Block":          "#0ea5e9",
}

# ── Sidebar: Add / Edit ───────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## ➕ رویداد جدید")
    with st.form("add_form", clear_on_submit=True):
        t  = st.text_input("عنوان *")
        dt = st.text_input("تاریخ/زمان *", placeholder="2024-01-15 10:30")
        ph = st.selectbox("مرحله SMC", SMC_PHASES)
        auto_color = PHASE_COLORS.get(ph, "#3b82f6")
        cl = st.color_picker("رنگ", auto_color)
        ds = st.text_area("توضیحات")
        submitted = st.form_submit_button("ذخیره رویداد", use_container_width=True)
        if submitted:
            if t and dt:
                try:
                    datetime.strptime(dt, "%Y-%m-%d %H:%M")
                    add_event(t, dt, ds, cl, ph)
                    st.success("رویداد اضافه شد ✓")
                    st.rerun()
                except ValueError:
                    st.error("فرمت تاریخ: YYYY-MM-DD HH:MM")
            else:
                st.warning("عنوان و تاریخ اجباریست")

    st.markdown("---")
    st.markdown("## ✏️ ویرایش / حذف")
    events = get_events()
    if events:
        opts = {f"{e['title']} — {e['dt']}": e['id'] for e in events}
        sel  = st.selectbox("انتخاب رویداد", list(opts.keys()))
        eid  = opts[sel]
        ev   = next(e for e in events if e['id'] == eid)
        with st.form("edit_form"):
            et  = st.text_input("عنوان", ev['title'])
            edt = st.text_input("تاریخ/زمان", ev['dt'])
            eph = st.selectbox("مرحله SMC", SMC_PHASES,
                               index=SMC_PHASES.index(ev['smc_phase']) if ev['smc_phase'] in SMC_PHASES else 0)
            ecl = st.color_picker("رنگ", ev['color'])
            eds = st.text_area("توضیحات", ev['desc'] or "")
            c1, c2 = st.columns(2)
            if c1.form_submit_button("بروزرسانی", use_container_width=True):
                update_event(eid, et, edt, eds, ecl, eph)
                st.success("بروز شد ✓")
                st.rerun()
            if c2.form_submit_button("🗑️ حذف", use_container_width=True):
                delete_event(eid)
                st.warning("حذف شد")
                st.rerun()
    else:
        st.info("هنوز رویدادی ندارید")

# ── Main: D3 Timeline ─────────────────────────────────────────────────────────
events = get_events()
events_json = json.dumps(events, ensure_ascii=False)

html = f"""
<!DOCTYPE html>
<html dir="ltr">
<head>
<meta charset="utf-8">
<style>
  @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;700&family=Vazirmatn:wght@300;400;600;700&display=swap');

  * {{ box-sizing: border-box; margin: 0; padding: 0; }}

  body {{
    background: #0a0e1a;
    font-family: 'Vazirmatn', sans-serif;
    color: #e2e8f0;
    min-height: 100vh;
    overflow-x: hidden;
  }}

  #header {{
    padding: 24px 32px 12px;
    border-bottom: 1px solid #1e2d40;
    display: flex;
    align-items: center;
    gap: 12px;
  }}
  #header h1 {{
    font-size: 22px;
    font-weight: 700;
    background: linear-gradient(135deg, #38bdf8, #818cf8);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    letter-spacing: -0.5px;
  }}
  #header span {{ font-size: 13px; color: #475569; font-family: 'JetBrains Mono', monospace; }}

  #legend {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    padding: 14px 32px;
    border-bottom: 1px solid #1e2d40;
  }}
  .leg-item {{
    display: flex; align-items: center; gap: 5px;
    font-size: 11px; color: #94a3b8;
    background: #111827; padding: 4px 10px; border-radius: 20px;
    border: 1px solid #1e2d40;
  }}
  .leg-dot {{ width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }}

  #chart-wrap {{
    overflow-y: auto;
    overflow-x: hidden;
    max-height: calc(100vh - 140px);
    padding: 20px 32px 40px;
  }}

  svg text {{ font-family: 'Vazirmatn', sans-serif; }}

  .event-node {{ cursor: pointer; transition: filter 0.2s; }}
  .event-node:hover {{ filter: brightness(1.3); }}

  #tooltip {{
    position: fixed;
    background: #0f172a;
    border: 1px solid #1e3a5f;
    border-radius: 10px;
    padding: 14px 18px;
    font-size: 13px;
    pointer-events: none;
    opacity: 0;
    transition: opacity 0.15s;
    max-width: 280px;
    box-shadow: 0 8px 30px rgba(0,0,0,0.6);
    z-index: 999;
  }}
  #tooltip .tt-title {{ font-weight: 700; font-size: 14px; margin-bottom: 4px; }}
  #tooltip .tt-time  {{ font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #64748b; margin-bottom: 8px; }}
  #tooltip .tt-phase {{ font-size: 12px; padding: 3px 8px; border-radius: 4px; display: inline-block; margin-bottom: 8px; font-weight: 600; }}
  #tooltip .tt-desc  {{ font-size: 12px; color: #94a3b8; line-height: 1.5; }}

  .no-events {{
    text-align: center; padding: 80px 20px;
    color: #334155; font-size: 15px;
  }}
  .no-events svg {{ margin-bottom: 16px; opacity: 0.3; }}
</style>
</head>
<body>

<div id="header">
  <h1>📈 Smart Money Timeline</h1>
  <span id="ev-count"></span>
</div>

<div id="legend"></div>

<div id="chart-wrap">
  <div id="chart"></div>
</div>

<div id="tooltip"></div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.8.5/d3.min.js"></script>
<script>
const RAW = {events_json};

const PHASE_COLORS = {{
  "Accumulation":              "#22c55e",
  "Manipulation":              "#f59e0b",
  "Distribution":              "#ef4444",
  "Markup":                    "#3b82f6",
  "Markdown":                  "#8b5cf6",
  "Break of Structure (BOS)":  "#06b6d4",
  "Change of Character (CHoCH)":"#ec4899",
  "Order Block":               "#f97316",
  "Fair Value Gap (FVG)":      "#84cc16",
  "Liquidity Sweep":           "#e11d48",
  "Mitigation Block":          "#0ea5e9",
}};

// Legend
const usedPhases = [...new Set(RAW.map(e => e.smc_phase))];
const leg = d3.select("#legend");
usedPhases.forEach(p => {{
  const c = PHASE_COLORS[p] || "#64748b";
  const item = leg.append("div").attr("class","leg-item");
  item.append("div").attr("class","leg-dot").style("background", c);
  item.append("span").text(p);
}});

d3.select("#ev-count").text(RAW.length + " رویداد");

if (RAW.length === 0) {{
  d3.select("#chart").html(`
    <div class="no-events">
      <div style="font-size:48px">🗓️</div>
      <p>هنوز رویدادی ثبت نشده<br>از سایدبار یک رویداد اضافه کنید</p>
    </div>`);
}} else {{
  drawTimeline(RAW);
}}

function drawTimeline(data) {{
  data.forEach(d => {{ d.date = new Date(d.dt); }});
  data.sort((a,b) => a.date - b.date);

  const W        = document.getElementById("chart-wrap").clientWidth - 64;
  const NODE_R   = 14;
  const ROW_H    = 90;
  const AXIS_X   = 180;
  const LABEL_W  = 170;
  const H        = data.length * ROW_H + 60;

  const svg = d3.select("#chart")
    .append("svg")
    .attr("width", W)
    .attr("height", H);

  // Glow filter
  const defs = svg.append("defs");
  const filter = defs.append("filter").attr("id","glow");
  filter.append("feGaussianBlur").attr("stdDeviation","3").attr("result","blur");
  const merge = filter.append("feMerge");
  merge.append("feMergeNode").attr("in","blur");
  merge.append("feMergeNode").attr("in","SourceGraphic");

  // Axis line
  svg.append("line")
    .attr("x1", AXIS_X).attr("y1", 20)
    .attr("x2", AXIS_X).attr("y2", H - 20)
    .attr("stroke", "#1e3a5f")
    .attr("stroke-width", 2)
    .attr("stroke-dasharray", "4,4");

  // Top cap
  svg.append("circle")
    .attr("cx", AXIS_X).attr("cy", 20).attr("r", 4)
    .attr("fill", "#1e3a5f");
  svg.append("circle")
    .attr("cx", AXIS_X).attr("cy", H-20).attr("r", 4)
    .attr("fill", "#1e3a5f");

  const tooltip = d3.select("#tooltip");

  data.forEach((d, i) => {{
    const y    = 30 + i * ROW_H + ROW_H / 2;
    const col  = d.color || PHASE_COLORS[d.smc_phase] || "#3b82f6";
    const side = i % 2 === 0 ? "right" : "left"; // alternate sides

    const g = svg.append("g").attr("class","event-node");

    // Connector line
    const lineX2 = side === "right" ? AXIS_X + 160 : AXIS_X - 160;
    g.append("line")
      .attr("x1", AXIS_X).attr("y1", y)
      .attr("x2", lineX2).attr("y2", y)
      .attr("stroke", col).attr("stroke-width", 1)
      .attr("stroke-dasharray","3,3").attr("opacity", 0.5);

    // Card background
    const cardX = side === "right" ? AXIS_X + 25 : AXIS_X - 225;
    const cardW = 200;
    const cardH = 64;
    g.append("rect")
      .attr("x", cardX).attr("y", y - cardH/2)
      .attr("width", cardW).attr("height", cardH)
      .attr("rx", 8)
      .attr("fill", "#0f172a")
      .attr("stroke", col).attr("stroke-width", 1)
      .attr("opacity", 0.9);

    // Phase badge
    g.append("rect")
      .attr("x", cardX + 8).attr("y", y - cardH/2 + 8)
      .attr("width", cardW - 16).attr("height", 16)
      .attr("rx", 3)
      .attr("fill", col).attr("opacity", 0.15);

    g.append("text")
      .attr("x", cardX + cardW/2).attr("y", y - cardH/2 + 19)
      .attr("text-anchor","middle")
      .attr("fill", col).attr("font-size", 9).attr("font-weight","700")
      .text(d.smc_phase);

    // Title
    const titleText = d.title.length > 22 ? d.title.slice(0,22)+"…" : d.title;
    g.append("text")
      .attr("x", cardX + cardW/2).attr("y", y + 2)
      .attr("text-anchor","middle")
      .attr("fill", "#e2e8f0").attr("font-size", 12).attr("font-weight","600")
      .text(titleText);

    // Date
    const fmt = d3.timeFormat("%Y-%m-%d %H:%M");
    g.append("text")
      .attr("x", cardX + cardW/2).attr("y", y + 18)
      .attr("text-anchor","middle")
      .attr("fill","#475569").attr("font-size", 10)
      .attr("font-family","'JetBrains Mono',monospace")
      .text(fmt(d.date));

    // Axis node circle
    const circleG = svg.append("g").attr("class","event-node");

    circleG.append("circle")
      .attr("cx", AXIS_X).attr("cy", y).attr("r", NODE_R + 4)
      .attr("fill", col).attr("opacity", 0.1)
      .attr("filter","url(#glow)");

    circleG.append("circle")
      .attr("cx", AXIS_X).attr("cy", y).attr("r", NODE_R)
      .attr("fill", "#0a0e1a")
      .attr("stroke", col).attr("stroke-width", 2.5);

    // Inner dot
    circleG.append("circle")
      .attr("cx", AXIS_X).attr("cy", y).attr("r", 5)
      .attr("fill", col).attr("filter","url(#glow)");

    // Tooltip events on circle
    circleG
      .on("mousemove", (event) => {{
        tooltip
          .style("opacity", 1)
          .style("left", (event.clientX + 16) + "px")
          .style("top",  (event.clientY - 10) + "px")
          .html(`
            <div class="tt-title">${{d.title}}</div>
            <div class="tt-time">${{d.dt}}</div>
            <div class="tt-phase" style="background:${{col}}22;color:${{col}}">${{d.smc_phase}}</div>
            ${{d.desc ? `<div class="tt-desc">${{d.desc}}</div>` : ''}}
          `);
      }})
      .on("mouseleave", () => tooltip.style("opacity", 0));

    // Animate in
    g.style("opacity", 0)
      .transition().delay(i * 60).duration(400)
      .style("opacity", 1);
    circleG.style("opacity", 0)
      .transition().delay(i * 60 + 100).duration(300)
      .style("opacity", 1);
  }});
}}
</script>
</body>
</html>
"""

import streamlit.components.v1 as components

st.markdown("### 📊 Timeline رویدادها")
components.html(html, height=700, scrolling=True)