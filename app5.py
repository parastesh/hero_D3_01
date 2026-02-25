import streamlit as st
import sqlite3
import json
import base64
from datetime import date, datetime

# ══════════════════════════════════════════════════════════════════
#  DATABASE
# ══════════════════════════════════════════════════════════════════
DB = "timeline.db"

def get_conn():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_conn() as c:
        # Users
        c.execute("""CREATE TABLE IF NOT EXISTS users (
            id    INTEGER PRIMARY KEY AUTOINCREMENT,
            name  TEXT NOT NULL UNIQUE
        )""")
        # Event title presets (managed by Manager)
        c.execute("""CREATE TABLE IF NOT EXISTS event_titles (
            id    INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL UNIQUE
        )""")
        # SMC phases (managed by Manager)
        c.execute("""CREATE TABLE IF NOT EXISTS smc_phases (
            id    INTEGER PRIMARY KEY AUTOINCREMENT,
            name  TEXT NOT NULL UNIQUE,
            color TEXT NOT NULL DEFAULT '#3b82f6'
        )""")
        # Paths (masir) — replaces branches
        c.execute("""CREATE TABLE IF NOT EXISTS paths (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            name            TEXT NOT NULL,
            color           TEXT DEFAULT '#38bdf8',
            creator_user_id INTEGER DEFAULT NULL,
            parent_path_id  INTEGER DEFAULT NULL,
            parent_event_id INTEGER DEFAULT NULL,
            created         TEXT DEFAULT (datetime('now'))
        )""")
        # Events
        c.execute("""CREATE TABLE IF NOT EXISTS events (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            path_id    INTEGER NOT NULL DEFAULT 1,
            user_id    INTEGER DEFAULT NULL,
            title      TEXT NOT NULL,
            dt         TEXT NOT NULL,
            desc       TEXT,
            color      TEXT DEFAULT '#3b82f6',
            smc_phase  TEXT DEFAULT 'Accumulation',
            image      BLOB,
            image_name TEXT,
            created    TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(path_id) REFERENCES paths(id)
        )""")

        # Seed defaults
        c.execute("INSERT OR IGNORE INTO paths (id,name,color) VALUES (1,'مسیر اصلی','#38bdf8')")

        default_titles = [
            "تشخیص روند","شکست ساختار","نقطه ورود","هدف قیمتی",
            "استاپ لاس","تغییر کاراکتر","بلوک سفارش","گپ ارزش منصفانه",
            "جاروب نقدینگی","تجمع","توزیع","دستکاری"
        ]
        for t in default_titles:
            c.execute("INSERT OR IGNORE INTO event_titles (title) VALUES (?)", (t,))

        default_phases = [
            ("Accumulation","#22c55e"),("Manipulation","#f59e0b"),
            ("Distribution","#ef4444"),("Markup","#3b82f6"),("Markdown","#8b5cf6"),
            ("Break of Structure (BOS)","#06b6d4"),("Change of Character (CHoCH)","#ec4899"),
            ("Order Block","#f97316"),("Fair Value Gap (FVG)","#84cc16"),
            ("Liquidity Sweep","#e11d48"),("Mitigation Block","#0ea5e9"),
        ]
        for name, color in default_phases:
            c.execute("INSERT OR IGNORE INTO smc_phases (name,color) VALUES (?,?)", (name, color))

        # Migrate old events table if needed
        cols = [r[1] for r in c.execute("PRAGMA table_info(events)").fetchall()]
        for col, defn in [
            ('path_id',    'INTEGER NOT NULL DEFAULT 1'),
            ('user_id',    'INTEGER DEFAULT NULL'),
            ('image',      'BLOB'),
            ('image_name', 'TEXT'),
        ]:
            if col not in cols:
                c.execute(f"ALTER TABLE events ADD COLUMN {col} {defn}")

        # Migrate old branches → paths if old table exists
        try:
            old_branches = c.execute("SELECT * FROM branches").fetchall()
            for b in old_branches:
                b = dict(b)
                c.execute("INSERT OR IGNORE INTO paths (id,name,color,parent_event_id) VALUES (?,?,?,?)",
                          (b['id'], b['name'], b['color'], b.get('parent_event_id')))
            # map branch_id → path_id for events
            c.execute("UPDATE events SET path_id = branch_id WHERE path_id IS NULL OR path_id = 0")
        except Exception:
            pass

# ── Getters / Setters ─────────────────────────────────────────────
def q(sql, params=()):
    with get_conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]

def run(sql, params=()):
    with get_conn() as c:
        cur = c.execute(sql, params)
        return cur.lastrowid

def get_users():   return q("SELECT * FROM users ORDER BY name")
def get_titles():  return q("SELECT * FROM event_titles ORDER BY title")
def get_phases():  return q("SELECT * FROM smc_phases ORDER BY name")
def get_paths():   return q("SELECT * FROM paths ORDER BY id")
def get_events():
    rows = q("""SELECT e.*, u.name as user_name, p.name as path_name
                FROM events e
                LEFT JOIN users u ON e.user_id = u.id
                LEFT JOIN paths p ON e.path_id = p.id
                ORDER BY e.dt, e.id""")
    for r in rows:
        if r.get('image'):
            r['image_b64'] = base64.b64encode(r['image']).decode()
        else:
            r['image_b64'] = None
        r.pop('image', None)
    return rows

init_db()

# ══════════════════════════════════════════════════════════════════
#  PAGE CONFIG
# ══════════════════════════════════════════════════════════════════
st.set_page_config(page_title="SMC Timeline", layout="wide", page_icon="📈")

TIME_OPTIONS = [f"{h:02d}:{m:02d}" for h in range(0,24) for m in (0,30)]

# ══════════════════════════════════════════════════════════════════
#  NAVIGATION
# ══════════════════════════════════════════════════════════════════
st.markdown("""
<style>
div[data-testid="stHorizontalBlock"] button { border-radius: 20px !important; }
</style>
""", unsafe_allow_html=True)

col_nav1, col_nav2, col_nav3 = st.columns([1,1,4])
with col_nav1:
    if st.button("📊 Timeline", use_container_width=True,
                 type="primary" if st.session_state.get("page","timeline")=="timeline" else "secondary"):
        st.session_state.page = "timeline"
        st.rerun()
with col_nav2:
    if st.button("⚙️ Manager", use_container_width=True,
                 type="primary" if st.session_state.get("page","timeline")=="manager" else "secondary"):
        st.session_state.page = "manager"
        st.rerun()

page = st.session_state.get("page", "timeline")
st.markdown("---")

# ══════════════════════════════════════════════════════════════════
#  MANAGER PAGE
# ══════════════════════════════════════════════════════════════════
if page == "manager":
    st.markdown("## ⚙️ پنل مدیریت")

    tab_users, tab_titles, tab_phases = st.tabs(["👤 کاربران", "📝 عناوین رویداد", "📌 مراحل SMC"])

    # ── Users
    with tab_users:
        st.markdown("#### مدیریت کاربران")
        users = get_users()
        if users:
            for u in users:
                c1, c2 = st.columns([4,1])
                c1.markdown(f"👤 **{u['name']}**")
                if c2.button("حذف", key=f"del_u_{u['id']}"):
                    run("DELETE FROM users WHERE id=?", (u['id'],))
                    st.rerun()
        else:
            st.info("هنوز کاربری ثبت نشده")

        st.markdown("---")
        with st.form("add_user_form", clear_on_submit=True):
            new_user = st.text_input("نام کاربر جدید")
            if st.form_submit_button("➕ اضافه کردن کاربر", use_container_width=True):
                if new_user.strip():
                    try:
                        run("INSERT INTO users (name) VALUES (?)", (new_user.strip(),))
                        st.success(f"کاربر '{new_user}' اضافه شد ✓")
                        st.rerun()
                    except Exception:
                        st.error("این نام قبلاً ثبت شده")
                else:
                    st.warning("نام کاربر نمی‌تواند خالی باشد")

    # ── Event Titles
    with tab_titles:
        st.markdown("#### مدیریت عناوین رویداد")
        titles = get_titles()
        if titles:
            for t in titles:
                c1, c2 = st.columns([4,1])
                c1.markdown(f"• {t['title']}")
                if c2.button("حذف", key=f"del_t_{t['id']}"):
                    run("DELETE FROM event_titles WHERE id=?", (t['id'],))
                    st.rerun()
        else:
            st.info("هیچ عنوانی تعریف نشده")

        st.markdown("---")
        with st.form("add_title_form", clear_on_submit=True):
            new_title = st.text_input("عنوان جدید")
            if st.form_submit_button("➕ اضافه کردن عنوان", use_container_width=True):
                if new_title.strip():
                    try:
                        run("INSERT INTO event_titles (title) VALUES (?)", (new_title.strip(),))
                        st.success("عنوان اضافه شد ✓")
                        st.rerun()
                    except Exception:
                        st.error("این عنوان قبلاً وجود دارد")
                else:
                    st.warning("عنوان نمی‌تواند خالی باشد")

    # ── SMC Phases
    with tab_phases:
        st.markdown("#### مدیریت مراحل SMC")
        phases = get_phases()
        if phases:
            for ph in phases:
                c1, c2, c3 = st.columns([3,1,1])
                c1.markdown(f"<span style='color:{ph['color']}'>●</span> {ph['name']}", unsafe_allow_html=True)
                # Edit color inline
                new_color = c2.color_picker("", ph['color'], key=f"ph_col_{ph['id']}", label_visibility="collapsed")
                if new_color != ph['color']:
                    run("UPDATE smc_phases SET color=? WHERE id=?", (new_color, ph['id']))
                    st.rerun()
                if c3.button("حذف", key=f"del_ph_{ph['id']}"):
                    run("DELETE FROM smc_phases WHERE id=?", (ph['id'],))
                    st.rerun()
        else:
            st.info("هیچ مرحله‌ای تعریف نشده")

        st.markdown("---")
        with st.form("add_phase_form", clear_on_submit=True):
            pc1, pc2 = st.columns([3,1])
            new_phase = pc1.text_input("نام مرحله جدید")
            new_phase_color = pc2.color_picker("رنگ", "#3b82f6")
            if st.form_submit_button("➕ اضافه کردن مرحله", use_container_width=True):
                if new_phase.strip():
                    try:
                        run("INSERT INTO smc_phases (name,color) VALUES (?,?)",
                            (new_phase.strip(), new_phase_color))
                        st.success("مرحله اضافه شد ✓")
                        st.rerun()
                    except Exception:
                        st.error("این مرحله قبلاً وجود دارد")
                else:
                    st.warning("نام مرحله نمی‌تواند خالی باشد")

# ══════════════════════════════════════════════════════════════════
#  TIMELINE PAGE
# ══════════════════════════════════════════════════════════════════
elif page == "timeline":

    users  = get_users()
    titles = get_titles()
    phases = get_phases()
    paths  = get_paths()
    events = get_events()

    phase_color_map = {p['name']: p['color'] for p in phases}
    path_map  = {p['id']: p for p in paths}
    event_map = {e['id']: e for e in events}
    user_map  = {u['id']: u for u in users}

    user_opts  = {u['name']: u['id'] for u in users}
    title_list = [t['title'] for t in titles] + ["✏️ عنوان دلخواه..."]
    phase_list = [p['name'] for p in phases]

    # ── Sidebar
    with st.sidebar:

        # ── Add Event
        st.markdown("## ➕ رویداد جدید")
        with st.form("add_form", clear_on_submit=True):
            if not users:
                st.warning("ابتدا در Manager کاربر تعریف کنید")
            if not paths:
                st.warning("ابتدا یک مسیر بسازید")

            # User
            sel_user = st.selectbox("👤 کاربر", list(user_opts.keys()) if user_opts else ["—"])

            # Path
            path_opts = {p['name']: p['id'] for p in paths}
            sel_path  = st.selectbox("🛤️ مسیر", list(path_opts.keys()))

            # Title from list + custom
            sel_title_opt = st.selectbox("📝 عنوان", title_list)
            custom_title  = ""
            if sel_title_opt == "✏️ عنوان دلخواه...":
                custom_title = st.text_input("عنوان دلخواه")

            # Date + Time
            cd, ct = st.columns([3,2])
            with cd:
                ev_date = st.date_input("📅 تاریخ", value=date.today())
            with ct:
                closest = min(TIME_OPTIONS, key=lambda x: abs(
                    int(x.split(':')[0])*60+int(x.split(':')[1]) -
                    (datetime.now().hour*60+datetime.now().minute)
                ))
                ev_time = st.selectbox("⏰ ساعت", TIME_OPTIONS, index=TIME_OPTIONS.index(closest))

            # SMC Phase
            sel_phase = st.selectbox("📌 مرحله SMC", phase_list) if phase_list else None
            auto_color = phase_color_map.get(sel_phase, "#3b82f6") if sel_phase else "#3b82f6"
            ev_color   = st.color_picker("رنگ", auto_color)
            ev_desc    = st.text_area("توضیحات")
            ev_img     = st.file_uploader("📊 چارت (اختیاری)", type=["png","jpg","jpeg","webp"])

            if st.form_submit_button("💾 ذخیره رویداد", use_container_width=True):
                final_title = custom_title.strip() if sel_title_opt == "✏️ عنوان دلخواه..." else sel_title_opt
                if not final_title:
                    st.warning("عنوان اجباریست")
                elif not users:
                    st.warning("ابتدا کاربر تعریف کنید")
                else:
                    dt_val    = f"{ev_date.strftime('%Y-%m-%d')} {ev_time}"
                    uid       = user_opts.get(sel_user)
                    img_bytes = ev_img.read() if ev_img else None
                    img_name  = ev_img.name  if ev_img else None
                    run("""INSERT INTO events (path_id,user_id,title,dt,desc,color,smc_phase,image,image_name)
                           VALUES (?,?,?,?,?,?,?,?,?)""",
                        (path_opts[sel_path], uid, final_title, dt_val,
                         ev_desc, ev_color, sel_phase or "", img_bytes, img_name))
                    st.success("رویداد اضافه شد ✓")
                    st.rerun()

        st.markdown("---")

        # ── New Path
        st.markdown("## 🛤️ مسیر جدید")
        with st.form("path_form", clear_on_submit=True):
            if not users:
                st.warning("ابتدا کاربر تعریف کنید")

            sel_path_user = st.selectbox("👤 سازنده مسیر", list(user_opts.keys()) if user_opts else ["—"])
            path_name  = st.text_input("نام مسیر *")
            path_color = st.color_picker("رنگ مسیر", "#f59e0b")

            start_type = st.radio("نقطه شروع", ["از ابتدا (رویداد جدید)", "از یک نقطه روی مسیر دیگه"])

            parent_event_id = None
            if start_type == "از یک نقطه روی مسیر دیگه" and events:
                ev_fork_opts = {
                    f"[{e.get('path_name','?')}] {e['title']} — {e['dt']}": e['id']
                    for e in events
                }
                sel_fork = st.selectbox("نقطه انشعاب", list(ev_fork_opts.keys()))
                parent_event_id = ev_fork_opts[sel_fork]

            if st.form_submit_button("🛤️ ایجاد مسیر", use_container_width=True):
                if path_name.strip() and users:
                    uid = user_opts.get(sel_path_user)
                    run("INSERT INTO paths (name,color,creator_user_id,parent_event_id) VALUES (?,?,?,?)",
                        (path_name.strip(), path_color, uid, parent_event_id))
                    st.success(f"مسیر '{path_name}' ساخته شد ✓")
                    st.rerun()
                elif not path_name.strip():
                    st.warning("نام مسیر اجباریست")

        st.markdown("---")

        # ── Edit / Delete
        st.markdown("## ✏️ ویرایش / حذف")
        tab_ev, tab_pt = st.tabs(["رویداد", "مسیر"])

        with tab_ev:
            if events:
                ev_edit_opts = {f"{e['title']} — {e['dt']} [{e.get('user_name','')}]": e['id'] for e in events}
                sel_e = st.selectbox("انتخاب رویداد", list(ev_edit_opts.keys()))
                eid   = ev_edit_opts[sel_e]
                ev    = event_map[eid]
                with st.form("edit_form"):
                    # User
                    cur_uid  = ev.get('user_id')
                    cur_uname = user_map.get(cur_uid, {}).get('name') if cur_uid else None
                    eu_idx   = list(user_opts.keys()).index(cur_uname) if cur_uname in user_opts else 0
                    et_user  = st.selectbox("👤 کاربر", list(user_opts.keys()), index=eu_idx) if user_opts else st.text_input("کاربر","")

                    # Title
                    et_title_opt = st.selectbox("عنوان", title_list,
                        index=title_list.index(ev['title']) if ev['title'] in title_list else len(title_list)-1)
                    et_custom = ""
                    if et_title_opt == "✏️ عنوان دلخواه...":
                        et_custom = st.text_input("عنوان دلخواه", ev['title'])

                    # Date/Time
                    ev_dt_parts = ev['dt'].split(' ') if ' ' in ev['dt'] else [ev['dt'], "09:00"]
                    try:
                        ev_date_o = datetime.strptime(ev_dt_parts[0], "%Y-%m-%d").date()
                    except:
                        ev_date_o = date.today()
                    ed1, ed2 = st.columns([3,2])
                    with ed1:
                        edt_date = st.date_input("تاریخ", ev_date_o, key="ed_date")
                    with ed2:
                        t_idx = TIME_OPTIONS.index(ev_dt_parts[1]) if ev_dt_parts[1] in TIME_OPTIONS else 18
                        edt_time = st.selectbox("ساعت", TIME_OPTIONS, index=t_idx, key="ed_time")

                    eph_idx = phase_list.index(ev['smc_phase']) if ev['smc_phase'] in phase_list else 0
                    eph = st.selectbox("مرحله SMC", phase_list, index=eph_idx) if phase_list else ""
                    ecl = st.color_picker("رنگ", ev['color'])
                    eds = st.text_area("توضیحات", ev['desc'] or "")
                    new_img = st.file_uploader("📊 تغییر چارت", type=["png","jpg","jpeg","webp"], key="ei")

                    ec1, ec2 = st.columns(2)
                    if ec1.form_submit_button("✅ بروزرسانی", use_container_width=True):
                        final_t  = et_custom.strip() if et_title_opt == "✏️ عنوان دلخواه..." else et_title_opt
                        edt_val  = f"{edt_date.strftime('%Y-%m-%d')} {edt_time}"
                        euid     = user_opts.get(et_user) if user_opts else None
                        ni_bytes = new_img.read() if new_img else None
                        ni_name  = new_img.name  if new_img else None
                        if ni_bytes:
                            run("UPDATE events SET user_id=?,title=?,dt=?,desc=?,color=?,smc_phase=?,image=?,image_name=? WHERE id=?",
                                (euid, final_t, edt_val, eds, ecl, eph, ni_bytes, ni_name, eid))
                        else:
                            run("UPDATE events SET user_id=?,title=?,dt=?,desc=?,color=?,smc_phase=? WHERE id=?",
                                (euid, final_t, edt_val, eds, ecl, eph, eid))
                        st.success("بروز شد ✓")
                        st.rerun()
                    if ec2.form_submit_button("🗑️ حذف", use_container_width=True):
                        run("DELETE FROM events WHERE id=?", (eid,))
                        st.warning("حذف شد")
                        st.rerun()
            else:
                st.info("رویدادی وجود ندارد")

        with tab_pt:
            non_main = [p for p in paths if p['id'] != 1]
            if non_main:
                pt_opts = {p['name']: p['id'] for p in non_main}
                sel_del = st.selectbox("انتخاب مسیر", list(pt_opts.keys()))
                if st.button("🗑️ حذف مسیر و رویدادهایش", use_container_width=True):
                    run("DELETE FROM events WHERE path_id=?", (pt_opts[sel_del],))
                    run("DELETE FROM paths WHERE id=?", (pt_opts[sel_del],))
                    st.warning("مسیر حذف شد")
                    st.rerun()
            else:
                st.info("مسیری برای حذف وجود ندارد")

    # ── D3 Chart ──────────────────────────────────────────────────
    paths   = get_paths()
    events  = get_events()
    paths_json  = json.dumps(paths,  ensure_ascii=False)
    events_json = json.dumps(events, ensure_ascii=False)
    phase_colors_json = json.dumps(phase_color_map, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Vazirmatn:wght@300;400;600;700&display=swap');
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#070c18;font-family:'Vazirmatn',sans-serif;color:#e2e8f0}}

#header{{padding:14px 22px 10px;border-bottom:1px solid #0f2744;display:flex;align-items:center;justify-content:space-between}}
#header h1{{font-size:17px;font-weight:700;background:linear-gradient(135deg,#38bdf8,#818cf8);-webkit-background-clip:text;-webkit-text-fill-color:transparent}}
.stats{{font-size:11px;color:#334155;font-family:'JetBrains Mono',monospace}}

#pl{{display:flex;flex-wrap:wrap;gap:6px;padding:8px 22px;border-bottom:1px solid #0f2744}}
.path-pill{{display:flex;align-items:center;gap:5px;font-size:11px;color:#cbd5e1;background:#0d1829;padding:3px 10px;border-radius:20px;border:1px solid;font-weight:600}}
.path-dot{{width:9px;height:9px;border-radius:50%;flex-shrink:0}}

#ll{{display:flex;flex-wrap:wrap;gap:5px;padding:6px 22px;border-bottom:1px solid #0f2744}}
.leg{{display:flex;align-items:center;gap:4px;font-size:10px;color:#64748b;background:#0d1829;padding:3px 8px;border-radius:20px;border:1px solid #0f2744}}
.leg-dot{{width:7px;height:7px;border-radius:50%}}

#wrap{{overflow:auto;padding:20px 22px 80px}}
#svg-container{{position:relative}}

.img-card{{position:absolute;cursor:pointer;z-index:10}}
.img-card img{{width:72px;height:54px;object-fit:cover;border-radius:6px;border:1px solid #1e3a5f;display:block;transition:all .25s ease;box-shadow:0 4px 12px rgba(0,0,0,.5)}}
.img-card:hover img{{width:280px;height:210px;border-radius:10px;border-color:#38bdf8;box-shadow:0 16px 50px rgba(0,0,0,.85);position:relative;z-index:100}}
.img-label{{font-size:9px;color:#475569;text-align:center;margin-top:2px;font-family:'JetBrains Mono',monospace;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:72px;transition:max-width .25s}}
.img-card:hover .img-label{{max-width:280px;color:#94a3b8}}

#tooltip{{position:fixed;background:#08111f;border:1px solid #1e3a5f;border-radius:10px;padding:13px 16px;font-size:13px;pointer-events:none;opacity:0;transition:opacity .15s;max-width:270px;box-shadow:0 12px 40px rgba(0,0,0,.8);z-index:999}}
.tt-title{{font-weight:700;font-size:14px;margin-bottom:2px}}
.tt-user{{font-size:11px;color:#64748b;margin-bottom:4px}}
.tt-time{{font-family:'JetBrains Mono',monospace;font-size:10px;color:#475569;margin-bottom:5px}}
.tt-path{{font-size:11px;margin-bottom:5px;font-weight:600}}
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
<div id="pl"></div>
<div id="ll"></div>
<div id="wrap"><div id="svg-container"><svg id="svg"></svg></div></div>
<div id="tooltip"></div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.8.5/d3.min.js"></script>
<script>
const PATHS  = {paths_json};
const EVENTS = {events_json};
const PC     = {phase_colors_json};

document.getElementById('stats').textContent =
  PATHS.length + ' مسیر  |  ' + EVENTS.length + ' رویداد';

// Path pills
const pl = document.getElementById('pl');
PATHS.forEach(p => {{
  const d = document.createElement('div');
  d.className='path-pill';
  d.style.borderColor = p.color+'55';
  d.innerHTML='<div class="path-dot" style="background:'+p.color+'"></div>'+p.name;
  pl.appendChild(d);
}});

// Phase legend
const usedPhases = [...new Set(EVENTS.map(e=>e.smc_phase).filter(Boolean))];
const ll = document.getElementById('ll');
usedPhases.forEach(p => {{
  const c = PC[p]||'#64748b';
  const d = document.createElement('div');
  d.className='leg';
  d.innerHTML='<div class="leg-dot" style="background:'+c+'"></div>'+p;
  ll.appendChild(d);
}});

if (!EVENTS.length) {{
  document.getElementById('wrap').innerHTML=
    '<div class="empty">🗓️<br><br>هنوز رویدادی ثبت نشده<br>از سایدبار شروع کنید</div>';
}} else {{ draw(); }}

function draw() {{
  EVENTS.forEach(e => e._d = new Date(e.dt));
  const sorted = [...EVENTS].sort((a,b) => a._d - b._d);
  const pMap   = {{}};
  PATHS.forEach(p => pMap[p.id] = p);

  // Assign horizontal column to each path
  // Main path (id=1) → col 0, others alternate ±1, ±2
  const pCol = {{[PATHS[0]?.id||1]: 0}};
  let lft=-1, rgt=1;
  PATHS.slice(1).forEach(p => {{
    if (Math.abs(lft) <= rgt) {{ pCol[p.id] = lft--; }}
    else {{ pCol[p.id] = rgt++; }}
  }});

  const COL_W=340, NR=14, RH=100, CARD_W=200, CARD_H=72, PT=50;
  const allCols = Object.values(pCol);
  const minC = Math.min(...allCols);
  const maxC = Math.max(...allCols);
  const svgW = (maxC-minC+1)*COL_W + 300;
  const svgH = PT + sorted.length*RH + 60;

  const ax = col => (col-minC)*COL_W + 130;

  const svg = d3.select('#svg').attr('width',svgW).attr('height',svgH);
  svg.selectAll('*').remove();
  document.querySelectorAll('.img-card').forEach(el=>el.remove());

  const defs = svg.append('defs');
  const gf   = defs.append('filter').attr('id','glow');
  gf.append('feGaussianBlur').attr('stdDeviation','3').attr('result','blur');
  const fm = gf.append('feMerge');
  fm.append('feMergeNode').attr('in','blur');
  fm.append('feMergeNode').attr('in','SourceGraphic');

  // Draw path axes
  PATHS.forEach(p => {{
    const bevs = sorted.filter(e => e.path_id === p.id);
    if (!bevs.length) return;
    const col = pCol[p.id] ?? 0;
    const x   = ax(col);

    let yStart = PT;
    if (p.parent_event_id != null) {{
      const pi = sorted.findIndex(e => e.id === p.parent_event_id);
      if (pi >= 0) yStart = PT + pi*RH + RH/2;
    }}
    const lastI = sorted.findIndex(e => e.id === bevs[bevs.length-1].id);
    const yEnd  = PT + lastI*RH + RH/2;

    // Curved connector from fork point
    if (p.parent_event_id != null) {{
      const pev = EVENTS.find(e => e.id === p.parent_event_id);
      if (pev) {{
        const pCol2 = pCol[pev.path_id] ?? 0;
        const px = ax(pCol2);
        const pi = sorted.findIndex(e => e.id === p.parent_event_id);
        const py = PT + pi*RH + RH/2;
        svg.append('path')
          .attr('d',`M${{px}},${{py}} C${{px}},${{py+50}} ${{x}},${{yStart-40}} ${{x}},${{yStart}}`)
          .attr('stroke',p.color).attr('stroke-width',1.5)
          .attr('fill','none').attr('stroke-dasharray','5,3').attr('opacity',.55);
      }}
    }}

    // Axis line
    svg.append('line')
      .attr('x1',x).attr('y1',yStart).attr('x2',x).attr('y2',yEnd)
      .attr('stroke',p.color)
      .attr('stroke-width', PATHS[0]?.id===p.id ? 2 : 1.5)
      .attr('stroke-dasharray', PATHS[0]?.id===p.id ? 'none' : '6,3')
      .attr('opacity',.3);

    // Path label + creator name
    const creatorName = p.creator_user_id
      ? (EVENTS.find(e=>e.user_id===p.creator_user_id)?.user_name || '')
      : '';
    svg.append('text')
      .attr('x',x).attr('y',yStart-18)
      .attr('text-anchor','middle')
      .attr('fill',p.color).attr('font-size',11).attr('font-weight','700')
      .attr('font-family',"'Vazirmatn',sans-serif")
      .text(p.name);
    if (creatorName) {{
      svg.append('text')
        .attr('x',x).attr('y',yStart-5)
        .attr('text-anchor','middle')
        .attr('fill','#475569').attr('font-size',9)
        .attr('font-family',"'JetBrains Mono',monospace")
        .text('@'+creatorName);
    }}
  }});

  const tip = d3.select('#tooltip');
  const container = document.getElementById('svg-container');

  // Draw events
  sorted.forEach((ev, i) => {{
    const y   = PT + i*RH + RH/2;
    const col = pCol[ev.path_id] ?? 0;
    const x   = ax(col);
    const ec  = ev.color || PC[ev.smc_phase] || '#3b82f6';
    const pt  = pMap[ev.path_id];
    const pc  = pt ? pt.color : '#38bdf8';

    const side  = col >= 0 ? 'right' : 'left';
    const cardX = side==='right' ? x+NR+10 : x-NR-10-CARD_W;

    const g = svg.append('g').style('opacity',0).style('cursor','default');

    // Connector
    g.append('line')
      .attr('x1',x+(side==='right'?NR:-NR)).attr('y1',y)
      .attr('x2',side==='right'?cardX:cardX+CARD_W).attr('y2',y)
      .attr('stroke',ec).attr('stroke-width',1).attr('stroke-dasharray','3,2').attr('opacity',.4);

    // Card
    g.append('rect')
      .attr('x',cardX).attr('y',y-CARD_H/2)
      .attr('width',CARD_W).attr('height',CARD_H)
      .attr('rx',8).attr('fill','#0b1628')
      .attr('stroke',ec).attr('stroke-width',1).attr('opacity',.93);

    // Phase strip
    g.append('rect')
      .attr('x',cardX+8).attr('y',y-CARD_H/2+6)
      .attr('width',CARD_W-16).attr('height',13)
      .attr('rx',3).attr('fill',ec).attr('opacity',.15);
    g.append('text')
      .attr('x',cardX+CARD_W/2).attr('y',y-CARD_H/2+16)
      .attr('text-anchor','middle')
      .attr('fill',ec).attr('font-size',8).attr('font-weight','700')
      .attr('font-family',"'Vazirmatn',sans-serif")
      .text(ev.smc_phase||'');

    // Title
    const ttl = ev.title.length>24 ? ev.title.slice(0,24)+'…' : ev.title;
    g.append('text')
      .attr('x',cardX+CARD_W/2).attr('y',y+1)
      .attr('text-anchor','middle')
      .attr('fill','#e2e8f0').attr('font-size',12).attr('font-weight','600')
      .attr('font-family',"'Vazirmatn',sans-serif")
      .text(ttl);

    // User name on card
    if (ev.user_name) {{
      g.append('text')
        .attr('x',cardX+CARD_W/2).attr('y',y+15)
        .attr('text-anchor','middle')
        .attr('fill','#475569').attr('font-size',9)
        .attr('font-family',"'JetBrains Mono',monospace")
        .text('@'+ev.user_name);
    }}

    // Date
    g.append('text')
      .attr('x',cardX+CARD_W/2).attr('y',y+28)
      .attr('text-anchor','middle')
      .attr('fill','#1e3a5f').attr('font-size',8.5)
      .attr('font-family',"'JetBrains Mono',monospace")
      .text(ev.dt);

    // Image card overlay
    if (ev.image_b64) {{
      const imgSide = side==='right' ? cardX+CARD_W+8 : cardX-80;
      const ext = (ev.image_name||'chart.png').split('.').pop().toLowerCase();
      const mime = ext==='jpg'||ext==='jpeg'?'image/jpeg':ext==='webp'?'image/webp':'image/png';
      const div = document.createElement('div');
      div.className='img-card';
      div.style.left = imgSide+'px';
      div.style.top  = (y-27)+'px';
      div.innerHTML =
        '<img src="data:'+mime+';base64,'+ev.image_b64+'" alt="'+(ev.image_name||'chart')+'">' +
        '<div class="img-label">'+(ev.image_name||'chart')+'</div>';
      container.appendChild(div);
    }}

    // Glow + circles
    g.append('circle').attr('cx',x).attr('cy',y).attr('r',NR+5)
      .attr('fill',ec).attr('opacity',.07).attr('filter','url(#glow)');
    g.append('circle').attr('cx',x).attr('cy',y).attr('r',NR+2)
      .attr('fill','none').attr('stroke',pc).attr('stroke-width',1).attr('opacity',.35);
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
            +(ev.user_name?'<div class="tt-user">👤 '+ev.user_name+'</div>':'')
            +'<div class="tt-time">'+ev.dt+'</div>'
            +'<div class="tt-path" style="color:'+pc+'">🛤️ '+(pt?pt.name:'')+'</div>'
            +(ev.smc_phase?'<div class="tt-phase" style="background:'+ec+'22;color:'+ec+'">'+ev.smc_phase+'</div>':'')
            +(ev.desc?'<div class="tt-desc">'+ev.desc+'</div>':''));
    }}).on('mouseleave',()=>tip.style('opacity',0));

    g.transition().delay(i*45).duration(350).style('opacity',1);
  }});
}}
</script>
</body>
</html>"""

    import streamlit.components.v1 as components
    st.markdown("### 📊 Timeline رویدادها")
    components.html(html, height=800, scrolling=True)
