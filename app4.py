import streamlit as st
import sqlite3
import json
import base64
from datetime import date, datetime

# ── DB ────────────────────────────────────────────────────────────────────────
DB = "timeline.db"

def get_conn():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS branches (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            name            TEXT NOT NULL,
            color           TEXT DEFAULT '#38bdf8',
            parent_event_id INTEGER DEFAULT NULL
        )""")
        c.execute("INSERT OR IGNORE INTO branches (id,name,color,parent_event_id) VALUES (1,'Main','#38bdf8',NULL)")

        c.execute("""CREATE TABLE IF NOT EXISTS events (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            title     TEXT NOT NULL,
            dt        TEXT NOT NULL,
            desc      TEXT,
            color     TEXT DEFAULT '#3b82f6',
            smc_phase TEXT DEFAULT 'Accumulation',
            created   TEXT DEFAULT (datetime('now'))
        )""")

        # Migrations
        existing_cols = [row[1] for row in c.execute("PRAGMA table_info(events)").fetchall()]
        for col, definition in [
            ('branch_id', 'INTEGER NOT NULL DEFAULT 1'),
            ('smc_phase', "TEXT DEFAULT 'Accumulation'"),
            ('color',     "TEXT DEFAULT '#3b82f6'"),
            ('desc',      'TEXT'),
            ('image',     'BLOB'),
            ('image_name','TEXT'),
        ]:
            if col not in existing_cols:
                c.execute(f"ALTER TABLE events ADD COLUMN {col} {definition}")

        br_cols = [row[1] for row in c.execute("PRAGMA table_info(branches)").fetchall()]
        if 'parent_event_id' not in br_cols:
            c.execute("ALTER TABLE branches ADD COLUMN parent_event_id INTEGER DEFAULT NULL")

def get_branches():
    with get_conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM branches ORDER BY id").fetchall()]

def get_events():
    with get_conn() as c:
        rows = c.execute("SELECT id,branch_id,title,dt,desc,color,smc_phase,image,image_name FROM events ORDER BY dt,id").fetchall()
        result = []
        for r in rows:
            d = dict(r)
            if d['image']:
                d['image_b64'] = base64.b64encode(d['image']).decode()
            else:
                d['image_b64'] = None
            d.pop('image', None)
            result.append(d)
        return result

def add_event(branch_id, title, dt, desc, color, smc_phase, img_bytes=None, img_name=None):
    with get_conn() as c:
        c.execute("INSERT INTO events (branch_id,title,dt,desc,color,smc_phase,image,image_name) VALUES (?,?,?,?,?,?,?,?)",
                  (branch_id, title, dt, desc, color, smc_phase, img_bytes, img_name))

def update_event(eid, title, dt, desc, color, smc_phase, img_bytes=None, img_name=None):
    with get_conn() as c:
        if img_bytes is not None:
            c.execute("UPDATE events SET title=?,dt=?,desc=?,color=?,smc_phase=?,image=?,image_name=? WHERE id=?",
                      (title, dt, desc, color, smc_phase, img_bytes, img_name, eid))
        else:
            c.execute("UPDATE events SET title=?,dt=?,desc=?,color=?,smc_phase=? WHERE id=?",
                      (title, dt, desc, color, smc_phase, eid))

def delete_event(eid):
    with get_conn() as c:
        c.execute("DELETE FROM events WHERE id=?", (eid,))

def add_branch(name, color, parent_event_id):
    with get_conn() as c:
        c.execute("INSERT INTO branches (name,color,parent_event_id) VALUES (?,?,?)",
                  (name, color, parent_event_id))

def delete_branch(bid):
    with get_conn() as c:
        c.execute("DELETE FROM events WHERE branch_id=?", (bid,))
        c.execute("DELETE FROM branches WHERE id=?", (bid,))

init_db()

# ── Page ──────────────────────────────────────────────────────────────────────
st.set_page_config(page_title="SMC Timeline", layout="wide", page_icon="📈")

SMC_PHASES = [
    "Accumulation","Manipulation","Distribution","Markup","Markdown",
    "Break of Structure (BOS)","Change of Character (CHoCH)",
    "Order Block","Fair Value Gap (FVG)","Liquidity Sweep","Mitigation Block"
]
PHASE_COLORS = {
    "Accumulation":"#22c55e","Manipulation":"#f59e0b","Distribution":"#ef4444",
    "Markup":"#3b82f6","Markdown":"#8b5cf6","Break of Structure (BOS)":"#06b6d4",
    "Change of Character (CHoCH)":"#ec4899","Order Block":"#f97316",
    "Fair Value Gap (FVG)":"#84cc16","Liquidity Sweep":"#e11d48","Mitigation Block":"#0ea5e9"
}

# Time options: every 30 min
TIME_OPTIONS = [f"{h:02d}:{m:02d}" for h in range(0,24) for m in (0,30)]

today_str = date.today().strftime("%Y-%m-%d")

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    branches   = get_branches()
    events     = get_events()
    branch_map = {b['id']: b for b in branches}
    event_map  = {e['id']: e for e in events}

    # ── Add event
    st.markdown("## ➕ رویداد جدید")
    with st.form("add_form", clear_on_submit=True):
        branch_opts = {b['name']: b['id'] for b in branches}
        sel_b = st.selectbox("شاخه", list(branch_opts.keys()))
        t  = st.text_input("عنوان *")

        col_d, col_t = st.columns([3,2])
        with col_d:
            dt_date = st.date_input("تاریخ", value=date.today())
        with col_t:
            now_time = datetime.now().strftime("%H:%M")
            # find closest time slot
            closest_time = min(TIME_OPTIONS, key=lambda x: abs(
                int(x.split(':')[0])*60+int(x.split(':')[1]) -
                (datetime.now().hour*60+datetime.now().minute)
            ))
            dt_time = st.selectbox("ساعت", TIME_OPTIONS,
                                   index=TIME_OPTIONS.index(closest_time))

        ph = st.selectbox("مرحله SMC", SMC_PHASES)
        cl = st.color_picker("رنگ", PHASE_COLORS.get(ph, "#3b82f6"))
        ds = st.text_area("توضیحات")
        img_file = st.file_uploader("📊 آپلود چارت (اختیاری)", type=["png","jpg","jpeg","webp"])

        if st.form_submit_button("💾 ذخیره رویداد", use_container_width=True):
            if t:
                dt_val = f"{dt_date.strftime('%Y-%m-%d')} {dt_time}"
                img_bytes = img_file.read() if img_file else None
                img_name  = img_file.name if img_file else None
                add_event(branch_opts[sel_b], t, dt_val, ds, cl, ph, img_bytes, img_name)
                st.success("رویداد اضافه شد ✓")
                st.rerun()
            else:
                st.warning("عنوان اجباریست")

    st.markdown("---")

    # ── Create branch from event
    st.markdown("## 🌿 شاخه جدید از رویداد")
    with st.form("branch_form", clear_on_submit=True):
        if events:
            ev_opts = {
                f"[{branch_map.get(e['branch_id'],{}).get('name','?')}] {e['title']} — {e['dt']}": e['id']
                for e in events
            }
            sel_ev = st.selectbox("از روی رویداد", list(ev_opts.keys()))
            bn = st.text_input("نام شاخه جدید *")
            bc = st.color_picker("رنگ شاخه", "#f59e0b")
            if st.form_submit_button("🔀 ایجاد شاخه", use_container_width=True):
                if bn:
                    add_branch(bn, bc, ev_opts[sel_ev])
                    st.success(f"شاخه '{bn}' ساخته شد ✓")
                    st.rerun()
                else:
                    st.warning("نام شاخه اجباریست")
        else:
            st.info("ابتدا یک رویداد اضافه کنید")

    st.markdown("---")

    # ── Edit / Delete
    st.markdown("## ✏️ ویرایش / حذف")
    tab_ev, tab_br = st.tabs(["رویداد", "شاخه"])

    with tab_ev:
        if events:
            ev_edit_opts = {f"{e['title']} — {e['dt']}": e['id'] for e in events}
            sel_e = st.selectbox("انتخاب رویداد", list(ev_edit_opts.keys()))
            eid = ev_edit_opts[sel_e]
            ev  = event_map[eid]
            with st.form("edit_form"):
                et  = st.text_input("عنوان", ev['title'])
                ev_date_str, ev_time_str = ev['dt'].split(' ') if ' ' in ev['dt'] else (ev['dt'], "09:00")
                try:
                    ev_date_obj = datetime.strptime(ev_date_str, "%Y-%m-%d").date()
                except:
                    ev_date_obj = date.today()
                ec1, ec2 = st.columns([3,2])
                with ec1:
                    edt_date = st.date_input("تاریخ", value=ev_date_obj, key="edit_date")
                with ec2:
                    t_idx = TIME_OPTIONS.index(ev_time_str) if ev_time_str in TIME_OPTIONS else 18
                    edt_time = st.selectbox("ساعت", TIME_OPTIONS, index=t_idx, key="edit_time")
                eph = st.selectbox("مرحله SMC", SMC_PHASES,
                                   index=SMC_PHASES.index(ev['smc_phase']) if ev['smc_phase'] in SMC_PHASES else 0)
                ecl = st.color_picker("رنگ", ev['color'])
                eds = st.text_area("توضیحات", ev['desc'] or "")
                new_img = st.file_uploader("📊 تغییر چارت (اختیاری)", type=["png","jpg","jpeg","webp"], key="edit_img")
                c1, c2 = st.columns(2)
                if c1.form_submit_button("✅ بروزرسانی", use_container_width=True):
                    edt_val = f"{edt_date.strftime('%Y-%m-%d')} {edt_time}"
                    new_img_bytes = new_img.read() if new_img else None
                    new_img_name  = new_img.name if new_img else None
                    update_event(eid, et, edt_val, eds, ecl, eph, new_img_bytes, new_img_name)
                    st.success("بروز شد ✓")
                    st.rerun()
                if c2.form_submit_button("🗑️ حذف", use_container_width=True):
                    delete_event(eid)
                    st.warning("حذف شد")
                    st.rerun()
        else:
            st.info("رویدادی وجود ندارد")

    with tab_br:
        non_main = [b for b in branches if b['id'] != 1]
        if non_main:
            br_del_opts = {b['name']: b['id'] for b in non_main}
            sel_del_br = st.selectbox("انتخاب شاخه", list(br_del_opts.keys()))
            if st.button("🗑️ حذف شاخه و رویدادهایش", use_container_width=True):
                delete_branch(br_del_opts[sel_del_br])
                st.warning("شاخه حذف شد")
                st.rerun()
        else:
            st.info("شاخه‌ای برای حذف وجود ندارد")

# ── D3 Chart ──────────────────────────────────────────────────────────────────
branches = get_branches()
events   = get_events()
branches_json = json.dumps(branches, ensure_ascii=False)
events_json   = json.dumps(events,   ensure_ascii=False)

html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Vazirmatn:wght@300;400;600;700&display=swap');
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#070c18;font-family:'Vazirmatn',sans-serif;color:#e2e8f0;overflow-x:hidden}}

#header{{padding:16px 24px 10px;border-bottom:1px solid #0f2744;display:flex;align-items:center;justify-content:space-between}}
#header h1{{font-size:18px;font-weight:700;background:linear-gradient(135deg,#38bdf8,#818cf8);-webkit-background-clip:text;-webkit-text-fill-color:transparent}}
.stats{{font-size:11px;color:#334155;font-family:'JetBrains Mono',monospace}}

#bl{{display:flex;flex-wrap:wrap;gap:6px;padding:8px 24px;border-bottom:1px solid #0f2744}}
.br-pill{{display:flex;align-items:center;gap:5px;font-size:11px;color:#cbd5e1;background:#0d1829;padding:3px 10px;border-radius:20px;border:1px solid;font-weight:600}}
.br-dot{{width:9px;height:9px;border-radius:50%;flex-shrink:0}}

#ll{{display:flex;flex-wrap:wrap;gap:5px;padding:7px 24px;border-bottom:1px solid #0f2744}}
.leg{{display:flex;align-items:center;gap:4px;font-size:10px;color:#64748b;background:#0d1829;padding:3px 8px;border-radius:20px;border:1px solid #0f2744}}
.leg-dot{{width:7px;height:7px;border-radius:50%}}

#wrap{{overflow:auto;padding:20px 24px 80px}}

/* Image card hover zoom */
.img-card {{
  position: absolute;
  cursor: pointer;
  transition: all 0.25s ease;
  z-index: 10;
}}
.img-card img {{
  width: 72px;
  height: 54px;
  object-fit: cover;
  border-radius: 6px;
  border: 1px solid #1e3a5f;
  display: block;
  transition: all 0.25s ease;
  box-shadow: 0 4px 12px rgba(0,0,0,0.5);
}}
.img-card:hover img {{
  width: 280px;
  height: 210px;
  border-radius: 10px;
  border-color: #38bdf8;
  box-shadow: 0 16px 50px rgba(0,0,0,0.85);
  z-index: 100;
  position: relative;
}}
.img-label {{
  font-size: 9px;
  color: #475569;
  text-align: center;
  margin-top: 3px;
  font-family: 'JetBrains Mono', monospace;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 72px;
  transition: max-width 0.25s ease;
}}
.img-card:hover .img-label {{
  max-width: 280px;
  color: #94a3b8;
}}

#svg-container {{ position: relative; }}

#tooltip{{position:fixed;background:#08111f;border:1px solid #1e3a5f;border-radius:10px;padding:13px 16px;font-size:13px;pointer-events:none;opacity:0;transition:opacity .15s;max-width:260px;box-shadow:0 12px 40px rgba(0,0,0,.8);z-index:999}}
.tt-title{{font-weight:700;font-size:14px;margin-bottom:3px}}
.tt-time{{font-family:'JetBrains Mono',monospace;font-size:10px;color:#475569;margin-bottom:5px}}
.tt-branch{{font-size:11px;margin-bottom:5px;font-weight:600}}
.tt-phase{{font-size:10px;padding:2px 7px;border-radius:4px;display:inline-block;margin-bottom:5px;font-weight:700}}
.tt-desc{{font-size:11px;color:#94a3b8;line-height:1.5}}
.empty{{text-align:center;padding:80px;color:#1e3a5f;font-size:14px}}
</style>
</head>
<body>
<div id="header">
  <h1>📈 Smart Money Timeline</h1>
  <div class="stats" id="stats"></div>
</div>
<div id="bl"></div>
<div id="ll"></div>
<div id="wrap">
  <div id="svg-container">
    <svg id="svg"></svg>
  </div>
</div>
<div id="tooltip"></div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.8.5/d3.min.js"></script>
<script>
const BRANCHES = {branches_json};
const EVENTS   = {events_json};

const PC = {{
  "Accumulation":"#22c55e","Manipulation":"#f59e0b","Distribution":"#ef4444",
  "Markup":"#3b82f6","Markdown":"#8b5cf6","Break of Structure (BOS)":"#06b6d4",
  "Change of Character (CHoCH)":"#ec4899","Order Block":"#f97316",
  "Fair Value Gap (FVG)":"#84cc16","Liquidity Sweep":"#e11d48","Mitigation Block":"#0ea5e9"
}};

document.getElementById('stats').textContent =
  BRANCHES.length + ' شاخه  |  ' + EVENTS.length + ' رویداد';

// Branch legend
const bl = document.getElementById('bl');
BRANCHES.forEach(b => {{
  const d = document.createElement('div');
  d.className = 'br-pill';
  d.style.borderColor = b.color + '55';
  d.innerHTML = '<div class="br-dot" style="background:'+b.color+'"></div>' + b.name;
  bl.appendChild(d);
}});

// Phase legend
const usedPhases = [...new Set(EVENTS.map(e => e.smc_phase))];
const ll = document.getElementById('ll');
usedPhases.forEach(p => {{
  const c = PC[p]||'#64748b';
  const d = document.createElement('div');
  d.className = 'leg';
  d.innerHTML = '<div class="leg-dot" style="background:'+c+'"></div>'+p;
  ll.appendChild(d);
}});

if (!EVENTS.length) {{
  document.getElementById('wrap').innerHTML =
    '<div class="empty">🗓️<br><br>هنوز رویدادی ثبت نشده<br>از سایدبار شروع کنید</div>';
}} else {{ draw(); }}

function draw() {{
  EVENTS.forEach(e => e._d = new Date(e.dt));
  const sorted = [...EVENTS].sort((a,b) => a._d - b._d);

  const bMap = {{}};
  BRANCHES.forEach(b => bMap[b.id] = b);

  const bCol = {{1: 0}};
  let lft = -1, rgt = 1;
  BRANCHES.filter(b => b.id !== 1).forEach(b => {{
    if (Math.abs(lft) <= rgt) {{ bCol[b.id] = lft--; }}
    else {{ bCol[b.id] = rgt++; }}
  }});

  const COL_W  = 340;
  const NR     = 14;
  const RH     = 100;   // slightly taller rows to fit image card
  const CARD_W = 200;
  const CARD_H = 70;
  const IMG_W  = 80;    // image card total width including gap
  const PT     = 50;

  const allCols = Object.values(bCol);
  const minC = Math.min(...allCols);
  const maxC = Math.max(...allCols);

  const svgW = (maxC - minC + 1) * COL_W + 200 + IMG_W * 2;
  const svgH = PT + sorted.length * RH + 60;

  const ax = col => (col - minC) * COL_W + 120;

  const svg = d3.select('#svg').attr('width', svgW).attr('height', svgH);
  svg.selectAll('*').remove();

  // Remove old image overlays
  document.querySelectorAll('.img-card').forEach(el => el.remove());

  const defs = svg.append('defs');
  const gf = defs.append('filter').attr('id','glow');
  gf.append('feGaussianBlur').attr('stdDeviation','3').attr('result','blur');
  const fm = gf.append('feMerge');
  fm.append('feMergeNode').attr('in','blur');
  fm.append('feMergeNode').attr('in','SourceGraphic');

  // Draw axes per branch
  BRANCHES.forEach(b => {{
    const bevs = sorted.filter(e => e.branch_id === b.id);
    if (!bevs.length) return;
    const col = bCol[b.id];
    const x   = ax(col);

    let yStart = PT;
    if (b.parent_event_id != null) {{
      const pi = sorted.findIndex(e => e.id === b.parent_event_id);
      if (pi >= 0) yStart = PT + pi * RH + RH / 2;
    }}
    const lastI = sorted.findIndex(e => e.id === bevs[bevs.length-1].id);
    const yEnd  = PT + lastI * RH + RH / 2;

    if (b.parent_event_id != null) {{
      const pev = EVENTS.find(e => e.id === b.parent_event_id);
      if (pev) {{
        const pCol = bCol[pev.branch_id];
        const px   = ax(pCol);
        const pi   = sorted.findIndex(e => e.id === b.parent_event_id);
        const py   = PT + pi * RH + RH / 2;
        svg.append('path')
          .attr('d', `M${{px}},${{py}} C${{px}},${{py+50}} ${{x}},${{yStart-40}} ${{x}},${{yStart}}`)
          .attr('stroke', b.color).attr('stroke-width', 1.5)
          .attr('fill','none').attr('stroke-dasharray','5,3').attr('opacity',.5);
      }}
    }}

    svg.append('line')
      .attr('x1',x).attr('y1',yStart).attr('x2',x).attr('y2',yEnd)
      .attr('stroke', b.color)
      .attr('stroke-width', b.id===1 ? 2 : 1.5)
      .attr('stroke-dasharray', b.id===1 ? 'none' : '6,3')
      .attr('opacity', .3);

    svg.append('text')
      .attr('x',x).attr('y', yStart - 10)
      .attr('text-anchor','middle')
      .attr('fill', b.color).attr('font-size',11).attr('font-weight','700')
      .attr('font-family',"'Vazirmatn',sans-serif")
      .text(b.name);
  }});

  const tip = d3.select('#tooltip');
  const container = document.getElementById('svg-container');

  sorted.forEach((ev, i) => {{
    const y    = PT + i * RH + RH / 2;
    const col  = bCol[ev.branch_id];
    const x    = ax(col);
    const ec   = ev.color || PC[ev.smc_phase] || '#3b82f6';
    const br   = bMap[ev.branch_id];
    const bc   = br ? br.color : '#38bdf8';

    const side  = col >= 0 ? 'right' : 'left';
    const cardX = side === 'right' ? x + NR + 10 : x - NR - 10 - CARD_W;

    const g = svg.append('g').style('opacity',0).style('cursor','default');

    // Connector line
    g.append('line')
      .attr('x1', x + (side==='right' ? NR : -NR)).attr('y1', y)
      .attr('x2', side==='right' ? cardX : cardX+CARD_W).attr('y2', y)
      .attr('stroke', ec).attr('stroke-width',1).attr('stroke-dasharray','3,2').attr('opacity',.4);

    // Card bg
    g.append('rect')
      .attr('x',cardX).attr('y',y-CARD_H/2)
      .attr('width',CARD_W).attr('height',CARD_H)
      .attr('rx',8).attr('fill','#0b1628')
      .attr('stroke',ec).attr('stroke-width',1).attr('opacity',.93);

    // Phase strip
    g.append('rect')
      .attr('x',cardX+8).attr('y',y-CARD_H/2+7)
      .attr('width',CARD_W-16).attr('height',14)
      .attr('rx',3).attr('fill',ec).attr('opacity',.15);
    g.append('text')
      .attr('x',cardX+CARD_W/2).attr('y',y-CARD_H/2+17)
      .attr('text-anchor','middle')
      .attr('fill',ec).attr('font-size',8.5).attr('font-weight','700')
      .attr('font-family',"'Vazirmatn',sans-serif")
      .text(ev.smc_phase);

    // Title
    const ttl = ev.title.length > 24 ? ev.title.slice(0,24)+'…' : ev.title;
    g.append('text')
      .attr('x',cardX+CARD_W/2).attr('y',y+4)
      .attr('text-anchor','middle')
      .attr('fill','#e2e8f0').attr('font-size',12).attr('font-weight','600')
      .attr('font-family',"'Vazirmatn',sans-serif")
      .text(ttl);

    // Date
    g.append('text')
      .attr('x',cardX+CARD_W/2).attr('y',y+20)
      .attr('text-anchor','middle')
      .attr('fill','#334155').attr('font-size',9)
      .attr('font-family',"'JetBrains Mono',monospace")
      .text(ev.dt);

    // ── Image card as HTML overlay next to the card ──
    if (ev.image_b64) {{
      const svgRect  = document.getElementById('svg').getBoundingClientRect();
      // Position image card on opposite side of text card, or further right/left
      const imgCardX = side === 'right'
        ? cardX + CARD_W + 8   // right of text card
        : cardX - 8 - 72;      // left of text card

      const div = document.createElement('div');
      div.className = 'img-card';
      div.style.left = imgCardX + 'px';
      div.style.top  = (y - 27) + 'px';   // vertically centered with node

      // Detect image type from name
      const ext = (ev.image_name || 'chart.png').split('.').pop().toLowerCase();
      const mime = ext === 'jpg' || ext === 'jpeg' ? 'image/jpeg'
                 : ext === 'webp' ? 'image/webp' : 'image/png';

      div.innerHTML =
        '<img src="data:'+mime+';base64,'+ev.image_b64+'" alt="'+( ev.image_name||'chart')+'">' +
        '<div class="img-label">'+(ev.image_name||'chart')+'</div>';

      container.appendChild(div);
    }}

    // Glow halo
    g.append('circle').attr('cx',x).attr('cy',y).attr('r',NR+5)
      .attr('fill',ec).attr('opacity',.07).attr('filter','url(#glow)');
    g.append('circle').attr('cx',x).attr('cy',y).attr('r',NR+2)
      .attr('fill','none').attr('stroke',bc).attr('stroke-width',1).attr('opacity',.35);
    g.append('circle').attr('cx',x).attr('cy',y).attr('r',NR)
      .attr('fill','#070c18').attr('stroke',ec).attr('stroke-width',2.5);
    g.append('circle').attr('cx',x).attr('cy',y).attr('r',5)
      .attr('fill',ec).attr('filter','url(#glow)');

    // Tooltip
    g.on('mousemove', evt => {{
      tip.style('opacity',1)
        .style('left',(evt.clientX+16)+'px')
        .style('top',(evt.clientY-10)+'px')
        .html('<div class="tt-title">'+ev.title+'</div>'
            + '<div class="tt-time">'+ev.dt+'</div>'
            + '<div class="tt-branch" style="color:'+bc+'">🌿 '+(br?br.name:'')+'</div>'
            + '<div class="tt-phase" style="background:'+ec+'22;color:'+ec+'">'+ev.smc_phase+'</div>'
            + (ev.desc ? '<div class="tt-desc">'+ev.desc+'</div>' : ''));
    }}).on('mouseleave', () => tip.style('opacity',0));

    g.transition().delay(i*50).duration(350).style('opacity',1);
  }});
}}
</script>
</body>
</html>"""

import streamlit.components.v1 as components

st.markdown("### 📊 Timeline رویدادها")
components.html(html, height=780, scrolling=True)
