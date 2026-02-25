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

def q(sql, params=()):
    with get_conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]

def run(sql, params=()):
    with get_conn() as c:
        cur = c.execute(sql, params)
        return cur.lastrowid

def init_db():
    with get_conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS users (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL UNIQUE,
            role       TEXT NOT NULL DEFAULT 'viewer'
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS event_titles (
            id    INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL UNIQUE
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS smc_phases (
            id    INTEGER PRIMARY KEY AUTOINCREMENT,
            name  TEXT NOT NULL UNIQUE,
            color TEXT NOT NULL DEFAULT '#3b82f6'
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS paths (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            name            TEXT NOT NULL,
            color           TEXT DEFAULT '#38bdf8',
            creator_user_id INTEGER DEFAULT NULL,
            parent_event_id INTEGER DEFAULT NULL,
            created         TEXT DEFAULT (datetime('now'))
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS events (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            path_id    INTEGER NOT NULL DEFAULT 1,
            user_id    INTEGER DEFAULT NULL,
            title      TEXT NOT NULL,
            dt         TEXT NOT NULL,
            desc       TEXT,
            color      TEXT DEFAULT '#3b82f6',
            smc_phase  TEXT DEFAULT '',
            image      BLOB,
            image_name TEXT,
            created    TEXT DEFAULT (datetime('now'))
        )""")

        # Seed main path
        c.execute("INSERT OR IGNORE INTO paths (id,name,color) VALUES (1,'مسیر اصلی','#38bdf8')")

        for t in ["تشخیص روند","شکست ساختار","نقطه ورود","هدف قیمتی","استاپ لاس",
                  "تغییر کاراکتر","بلوک سفارش","گپ ارزش منصفانه","جاروب نقدینگی",
                  "تجمع","توزیع","دستکاری"]:
            c.execute("INSERT OR IGNORE INTO event_titles (title) VALUES (?)", (t,))

        for name, color in [
            ("Accumulation","#22c55e"),("Manipulation","#f59e0b"),("Distribution","#ef4444"),
            ("Markup","#3b82f6"),("Markdown","#8b5cf6"),("Break of Structure (BOS)","#06b6d4"),
            ("Change of Character (CHoCH)","#ec4899"),("Order Block","#f97316"),
            ("Fair Value Gap (FVG)","#84cc16"),("Liquidity Sweep","#e11d48"),
            ("Mitigation Block","#0ea5e9"),
        ]:
            c.execute("INSERT OR IGNORE INTO smc_phases (name,color) VALUES (?,?)", (name, color))

        # Migrations
        cols = [r[1] for r in c.execute("PRAGMA table_info(events)").fetchall()]
        for col, defn in [('path_id','INTEGER NOT NULL DEFAULT 1'),('user_id','INTEGER DEFAULT NULL'),
                          ('image','BLOB'),('image_name','TEXT'),('smc_phase',"TEXT DEFAULT ''")]:
            if col not in cols:
                c.execute(f"ALTER TABLE events ADD COLUMN {col} {defn}")

        ucols = [r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()]
        if 'role' not in ucols:
            c.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'viewer'")

        # Remove orphan paths (paths whose parent_event_id points to deleted event)
        c.execute("""DELETE FROM paths WHERE id != 1 AND parent_event_id IS NOT NULL
                     AND parent_event_id NOT IN (SELECT id FROM events)""")

        # Migrate old branches table if exists
        try:
            old = c.execute("SELECT * FROM branches").fetchall()
            for b in old:
                b = dict(b)
                c.execute("INSERT OR IGNORE INTO paths (id,name,color,parent_event_id) VALUES (?,?,?,?)",
                          (b['id'],b['name'],b['color'],b.get('parent_event_id')))
            c.execute("UPDATE events SET path_id = branch_id WHERE path_id IS NULL OR path_id=0")
        except Exception:
            pass

init_db()

# ── Helpers ───────────────────────────────────────────────────────
def get_users():  return q("SELECT * FROM users ORDER BY name")
def get_titles(): return q("SELECT * FROM event_titles ORDER BY title")
def get_phases(): return q("SELECT * FROM smc_phases ORDER BY name")
def get_paths():  return q("SELECT * FROM paths ORDER BY id")

def get_events():
    rows = q("""SELECT e.*, u.name as user_name, p.name as path_name, p.color as path_color
                FROM events e
                LEFT JOIN users u ON e.user_id=u.id
                LEFT JOIN paths p ON e.path_id=p.id
                ORDER BY e.dt, e.id""")
    for r in rows:
        if r.get('image'):
            r['image_b64'] = base64.b64encode(r['image']).decode()
        else:
            r['image_b64'] = None
        r.pop('image', None)
    return rows

TIME_OPTIONS = [f"{h:02d}:{m:02d}" for h in range(0,24) for m in (0,30)]

# ══════════════════════════════════════════════════════════════════
#  PAGE CONFIG + SESSION
# ══════════════════════════════════════════════════════════════════
st.set_page_config(page_title="SMC Timeline", layout="wide", page_icon="📈")

if "page"         not in st.session_state: st.session_state.page = "timeline"
if "current_user" not in st.session_state: st.session_state.current_user = None
if "focus_path"   not in st.session_state: st.session_state.focus_path = None

# ── Global CSS ────────────────────────────────────────────────────
st.markdown("""
<style>
/* Nav buttons */
div[data-testid="stHorizontalBlock"] > div button {border-radius:20px!important}
/* Compact sidebar */
section[data-testid="stSidebar"] {min-width:310px!important;max-width:330px!important}
/* Remove default streamlit padding-bottom so chart fills screen */
.main .block-container {padding-bottom:0!important}
</style>
""", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════
#  TOP BAR: Nav + User selector
# ══════════════════════════════════════════════════════════════════
users = get_users()
user_names = ["— انتخاب کاربر —"] + [u['name'] for u in users]
user_map   = {u['name']: u for u in users}

top1, top2, top3, top4 = st.columns([1,1,2,2])
with top1:
    if st.button("📊 Timeline", use_container_width=True,
                 type="primary" if st.session_state.page=="timeline" else "secondary"):
        st.session_state.page="timeline"; st.rerun()
with top2:
    if st.button("⚙️ Manager", use_container_width=True,
                 type="primary" if st.session_state.page=="manager" else "secondary"):
        st.session_state.page="manager"; st.rerun()
with top3:
    sel_user_name = st.selectbox("👤 کاربر فعلی", user_names,
                                  index=user_names.index(st.session_state.current_user)
                                  if st.session_state.current_user in user_names else 0,
                                  label_visibility="collapsed")
    if sel_user_name != "— انتخاب کاربر —":
        st.session_state.current_user = sel_user_name
    else:
        st.session_state.current_user = None

cu = user_map.get(st.session_state.current_user) if st.session_state.current_user else None
cu_role = cu['role'] if cu else None  # 'manager','creator','viewer', or None

st.markdown("---")

# ══════════════════════════════════════════════════════════════════
#  MANAGER PAGE
# ══════════════════════════════════════════════════════════════════
if st.session_state.page == "manager":

    if cu_role != 'manager':
        st.warning("⛔ فقط مدیر می‌تواند به این بخش دسترسی داشته باشد.")
        # Allow a bootstrap: if no users exist at all, let first setup happen
        if not users:
            st.info("هنوز کاربری وجود ندارد. اولین کاربر را به عنوان Manager اضافه کنید:")
            with st.form("bootstrap"):
                bn = st.text_input("نام Manager")
                if st.form_submit_button("ایجاد Manager"):
                    if bn.strip():
                        run("INSERT OR IGNORE INTO users (name,role) VALUES (?,?)", (bn.strip(),'manager'))
                        st.success("Manager ساخته شد. صفحه را رفرش کنید.")
                        st.rerun()
        st.stop()

    st.markdown("## ⚙️ پنل مدیریت")
    tab_users, tab_titles, tab_phases, tab_paths, tab_events = st.tabs(
        ["👤 کاربران","📝 عناوین","📌 مراحل SMC","🛤️ مسیرها","🗓️ رویدادها"])

    # ── Users
    with tab_users:
        st.markdown("#### مدیریت کاربران و دسترسی‌ها")
        all_users = get_users()
        ROLES = {'manager':'🔑 Manager','creator':'✏️ ایجاد/ویرایش','viewer':'👁️ مشاهده'}
        for u in all_users:
            c1,c2,c3 = st.columns([3,2,1])
            c1.markdown(f"**{u['name']}**")
            new_role = c2.selectbox("", list(ROLES.keys()),
                                    index=list(ROLES.keys()).index(u['role']),
                                    format_func=lambda x: ROLES[x],
                                    key=f"role_{u['id']}", label_visibility="collapsed")
            if new_role != u['role']:
                run("UPDATE users SET role=? WHERE id=?", (new_role, u['id']))
                st.rerun()
            if c3.button("🗑️", key=f"du_{u['id']}"):
                run("DELETE FROM users WHERE id=?", (u['id'],))
                st.rerun()

        st.markdown("---")
        with st.form("add_user_form", clear_on_submit=True):
            c1,c2 = st.columns([3,2])
            nu = c1.text_input("نام کاربر جدید")
            nr = c2.selectbox("نقش", list(ROLES.keys()), format_func=lambda x: ROLES[x])
            if st.form_submit_button("➕ اضافه کردن", use_container_width=True):
                if nu.strip():
                    try:
                        run("INSERT INTO users (name,role) VALUES (?,?)", (nu.strip(), nr))
                        st.success("کاربر اضافه شد ✓"); st.rerun()
                    except: st.error("این نام قبلاً ثبت شده")
                else: st.warning("نام کاربر اجباریست")

    # ── Titles
    with tab_titles:
        st.markdown("#### عناوین رویداد")
        for t in get_titles():
            c1,c2 = st.columns([5,1])
            c1.markdown(f"• {t['title']}")
            if c2.button("🗑️", key=f"dt_{t['id']}"):
                run("DELETE FROM event_titles WHERE id=?", (t['id'],)); st.rerun()
        st.markdown("---")
        with st.form("add_title_form", clear_on_submit=True):
            nt = st.text_input("عنوان جدید")
            if st.form_submit_button("➕ اضافه", use_container_width=True):
                if nt.strip():
                    try: run("INSERT INTO event_titles (title) VALUES (?)",(nt.strip(),)); st.success("✓"); st.rerun()
                    except: st.error("تکراری")
                else: st.warning("اجباریست")

    # ── Phases
    with tab_phases:
        st.markdown("#### مراحل SMC")
        for ph in get_phases():
            c1,c2,c3 = st.columns([3,1,1])
            c1.markdown(f"<span style='color:{ph['color']}'>●</span> {ph['name']}", unsafe_allow_html=True)
            nc = c2.color_picker("", ph['color'], key=f"phc_{ph['id']}", label_visibility="collapsed")
            if nc != ph['color']:
                run("UPDATE smc_phases SET color=? WHERE id=?", (nc, ph['id'])); st.rerun()
            if c3.button("🗑️", key=f"dph_{ph['id']}"):
                run("DELETE FROM smc_phases WHERE id=?", (ph['id'],)); st.rerun()
        st.markdown("---")
        with st.form("add_phase_form", clear_on_submit=True):
            c1,c2 = st.columns([3,1])
            np_ = c1.text_input("نام مرحله")
            npc = c2.color_picker("رنگ","#3b82f6")
            if st.form_submit_button("➕ اضافه", use_container_width=True):
                if np_.strip():
                    try: run("INSERT INTO smc_phases (name,color) VALUES (?,?)",(np_.strip(),npc)); st.success("✓"); st.rerun()
                    except: st.error("تکراری")
                else: st.warning("اجباریست")

    # ── Paths (manager can delete any)
    with tab_paths:
        st.markdown("#### مدیریت مسیرها")
        all_paths = get_paths()
        for p in all_paths:
            c1,c2 = st.columns([5,1])
            c1.markdown(f"<span style='color:{p['color']}'>●</span> **{p['name']}**", unsafe_allow_html=True)
            if p['id'] != 1:
                if c2.button("🗑️", key=f"dp_{p['id']}"):
                    run("DELETE FROM events WHERE path_id=?", (p['id'],))
                    run("DELETE FROM paths WHERE id=?", (p['id'],))
                    st.rerun()

    # ── Events (manager can delete any)
    with tab_events:
        st.markdown("#### مدیریت رویدادها")
        all_events = get_events()
        if all_events:
            for ev in all_events:
                c1,c2 = st.columns([5,1])
                c1.markdown(f"**{ev['title']}** — {ev['dt']} | 👤 {ev.get('user_name','—')} | 🛤️ {ev.get('path_name','—')}")
                if c2.button("🗑️", key=f"dev_{ev['id']}"):
                    run("DELETE FROM events WHERE id=?", (ev['id'],)); st.rerun()
        else:
            st.info("رویدادی وجود ندارد")

# ══════════════════════════════════════════════════════════════════
#  TIMELINE PAGE
# ══════════════════════════════════════════════════════════════════
elif st.session_state.page == "timeline":

    can_create = cu_role in ('manager','creator')
    can_view   = cu_role in ('manager','creator','viewer')

    if not cu:
        st.info("👆 لطفاً از بالا یک کاربر انتخاب کنید.")
        st.stop()

    if not can_view:
        st.warning("⛔ دسترسی شما محدود است.")
        st.stop()

    paths  = get_paths()
    events = get_events()
    phases = get_phases()
    titles = get_titles()

    phase_color_map = {p['name']: p['color'] for p in phases}
    path_map        = {p['id']: p for p in paths}
    event_map       = {e['id']: e for e in events}
    title_list      = [t['title'] for t in titles] + ["✏️ عنوان دلخواه..."]
    phase_list      = [p['name'] for p in phases]

    # ── Path focus buttons (shown above sidebar+chart area)
    if paths:
        st.markdown("**🛤️ انتخاب مسیر برای نمایش:**")
        btn_cols = st.columns(len(paths) + 1)
        with btn_cols[0]:
            if st.button("🌐 همه مسیرها",
                         type="primary" if st.session_state.focus_path is None else "secondary",
                         use_container_width=True):
                st.session_state.focus_path = None; st.rerun()
        for i, p in enumerate(paths):
            with btn_cols[i+1]:
                is_focused = st.session_state.focus_path == p['id']
                label = f"● {p['name']}"
                if st.button(label, key=f"fp_{p['id']}",
                             type="primary" if is_focused else "secondary",
                             use_container_width=True):
                    st.session_state.focus_path = None if is_focused else p['id']
                    st.rerun()

    focus_path = st.session_state.focus_path
    focused_events = [e for e in events if focus_path is None or e['path_id'] == focus_path]
    focused_paths  = [p for p in paths if focus_path is None or p['id'] == focus_path]

    # ── Sidebar
    with st.sidebar:
        if can_create:
            # ── Add Event
            st.markdown("## ➕ رویداد جدید")
            with st.form("add_form", clear_on_submit=True):
                path_opts = {p['name']: p['id'] for p in paths}
                sel_path  = st.selectbox("🛤️ مسیر", list(path_opts.keys()))

                sel_title_opt = st.selectbox("📝 عنوان", title_list)
                custom_title  = ""
                if sel_title_opt == "✏️ عنوان دلخواه...":
                    custom_title = st.text_input("عنوان دلخواه")

                cd, ct = st.columns([3,2])
                with cd: ev_date = st.date_input("📅 تاریخ", value=date.today())
                with ct:
                    closest = min(TIME_OPTIONS, key=lambda x:
                        abs(int(x.split(':')[0])*60+int(x.split(':')[1]) -
                            (datetime.now().hour*60+datetime.now().minute)))
                    ev_time = st.selectbox("⏰", TIME_OPTIONS, index=TIME_OPTIONS.index(closest))

                sel_phase = st.selectbox("📌 مرحله SMC", phase_list) if phase_list else None
                ev_color  = st.color_picker("رنگ", phase_color_map.get(sel_phase,"#3b82f6"))
                ev_desc   = st.text_area("توضیحات")
                ev_img    = st.file_uploader("📊 چارت", type=["png","jpg","jpeg","webp"])

                if st.form_submit_button("💾 ذخیره رویداد", use_container_width=True):
                    final_title = custom_title.strip() if sel_title_opt=="✏️ عنوان دلخواه..." else sel_title_opt
                    if not final_title:
                        st.warning("عنوان اجباریست")
                    else:
                        dt_val    = f"{ev_date.strftime('%Y-%m-%d')} {ev_time}"
                        img_bytes = ev_img.read() if ev_img else None
                        img_name  = ev_img.name  if ev_img else None
                        run("""INSERT INTO events (path_id,user_id,title,dt,desc,color,smc_phase,image,image_name)
                               VALUES (?,?,?,?,?,?,?,?,?)""",
                            (path_opts[sel_path], cu['id'], final_title, dt_val,
                             ev_desc, ev_color, sel_phase or "", img_bytes, img_name))
                        st.success("رویداد اضافه شد ✓"); st.rerun()

            st.markdown("---")

            # ── New Path
            st.markdown("## 🛤️ مسیر جدید")
            with st.form("path_form", clear_on_submit=True):
                path_name  = st.text_input("نام مسیر *")
                path_color = st.color_picker("رنگ مسیر", "#f59e0b")

                start_type = st.radio("نقطه شروع",
                    ["از ابتدا", "از یک نقطه روی مسیر دیگه"])

                parent_event_id = None
                if start_type == "از یک نقطه روی مسیر دیگه":
                    if events:
                        # Show path selector first, then filter events
                        fork_path_opts = {p['name']: p['id'] for p in paths}
                        sel_fork_path  = st.selectbox("مسیر مبدأ", list(fork_path_opts.keys()))
                        fork_pid = fork_path_opts[sel_fork_path]
                        fork_events = [e for e in events if e['path_id'] == fork_pid]
                        if fork_events:
                            ev_fork_opts = {f"{e['title']} — {e['dt']}": e['id'] for e in fork_events}
                            sel_fork = st.selectbox("نقطه انشعاب", list(ev_fork_opts.keys()))
                            parent_event_id = ev_fork_opts[sel_fork]
                        else:
                            st.info("این مسیر رویدادی ندارد")
                    else:
                        st.info("هنوز رویدادی وجود ندارد")

                if st.form_submit_button("🛤️ ایجاد مسیر", use_container_width=True):
                    if path_name.strip():
                        run("INSERT INTO paths (name,color,creator_user_id,parent_event_id) VALUES (?,?,?,?)",
                            (path_name.strip(), path_color, cu['id'], parent_event_id))
                        st.success(f"مسیر '{path_name}' ساخته شد ✓"); st.rerun()
                    else:
                        st.warning("نام مسیر اجباریست")

            st.markdown("---")

            # ── Edit / Delete own
            st.markdown("## ✏️ ویرایش / حذف")
            # Creator sees own items; manager sees all
            my_events = events if cu_role=='manager' else [e for e in events if e.get('user_id')==cu['id']]
            my_paths  = [p for p in paths if p['id']!=1 and (cu_role=='manager' or p.get('creator_user_id')==cu['id'])]

            tab_ev, tab_pt = st.tabs(["رویداد","مسیر"])

            with tab_ev:
                if my_events:
                    ev_edit_opts = {f"{e['title']} — {e['dt']}": e['id'] for e in my_events}
                    sel_e = st.selectbox("رویداد", list(ev_edit_opts.keys()))
                    eid   = ev_edit_opts[sel_e]
                    ev    = event_map[eid]
                    with st.form("edit_form"):
                        et_opt = st.selectbox("عنوان", title_list,
                            index=title_list.index(ev['title']) if ev['title'] in title_list else len(title_list)-1)
                        et_custom = ""
                        if et_opt == "✏️ عنوان دلخواه...":
                            et_custom = st.text_input("عنوان دلخواه", ev['title'])

                        ev_dt = ev['dt'].split(' ') if ' ' in ev['dt'] else [ev['dt'],"09:00"]
                        try: ev_date_o = datetime.strptime(ev_dt[0],"%Y-%m-%d").date()
                        except: ev_date_o = date.today()
                        ed1,ed2 = st.columns([3,2])
                        with ed1: edt_date = st.date_input("تاریخ", ev_date_o, key="edt")
                        with ed2:
                            tidx = TIME_OPTIONS.index(ev_dt[1]) if ev_dt[1] in TIME_OPTIONS else 18
                            edt_time = st.selectbox("ساعت", TIME_OPTIONS, index=tidx, key="ett")

                        eph_idx = phase_list.index(ev['smc_phase']) if ev.get('smc_phase') in phase_list else 0
                        eph = st.selectbox("مرحله", phase_list, index=eph_idx) if phase_list else ""
                        ecl = st.color_picker("رنگ", ev['color'])
                        eds = st.text_area("توضیحات", ev['desc'] or "")
                        ni  = st.file_uploader("📊 چارت جدید", type=["png","jpg","jpeg","webp"], key="ei")

                        ec1,ec2 = st.columns(2)
                        if ec1.form_submit_button("✅ بروزرسانی", use_container_width=True):
                            ft  = et_custom.strip() if et_opt=="✏️ عنوان دلخواه..." else et_opt
                            edt = f"{edt_date.strftime('%Y-%m-%d')} {edt_time}"
                            if ni:
                                run("UPDATE events SET title=?,dt=?,desc=?,color=?,smc_phase=?,image=?,image_name=? WHERE id=?",
                                    (ft,edt,eds,ecl,eph,ni.read(),ni.name,eid))
                            else:
                                run("UPDATE events SET title=?,dt=?,desc=?,color=?,smc_phase=? WHERE id=?",
                                    (ft,edt,eds,ecl,eph,eid))
                            st.success("✓"); st.rerun()
                        if ec2.form_submit_button("🗑️ حذف", use_container_width=True):
                            run("DELETE FROM events WHERE id=?", (eid,))
                            st.warning("حذف شد"); st.rerun()
                else:
                    st.info("رویداد قابل ویرایشی ندارید")

            with tab_pt:
                if my_paths:
                    pt_opts = {p['name']: p['id'] for p in my_paths}
                    sel_del = st.selectbox("مسیر", list(pt_opts.keys()))
                    if st.button("🗑️ حذف مسیر و رویدادهایش", use_container_width=True):
                        run("DELETE FROM events WHERE path_id=?", (pt_opts[sel_del],))
                        run("DELETE FROM paths WHERE id=?", (pt_opts[sel_del],))
                        if st.session_state.focus_path == pt_opts[sel_del]:
                            st.session_state.focus_path = None
                        st.warning("مسیر حذف شد"); st.rerun()
                else:
                    st.info("مسیری برای حذف ندارید")
        else:
            # Viewer
            st.markdown("### 👁️ حالت مشاهده")
            st.info(f"شما به عنوان **{cu['name']}** فقط می‌توانید Timeline را مشاهده کنید.")

    # ── D3 Chart ──────────────────────────────────────────────────
    paths_json       = json.dumps(focused_paths,  ensure_ascii=False)
    events_json      = json.dumps(focused_events, ensure_ascii=False)
    all_paths_json   = json.dumps(paths,          ensure_ascii=False)
    phase_colors_json= json.dumps(phase_color_map,ensure_ascii=False)

    # Calculate dynamic height based on event count
    ev_count = len(focused_events)
    chart_h  = max(500, ev_count * 100 + 120)

    html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Vazirmatn:wght@300;400;600;700&display=swap');
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{height:100%;overflow:hidden}}
body{{background:#070c18;font-family:'Vazirmatn',sans-serif;color:#e2e8f0;
     display:flex;flex-direction:column}}

#header{{padding:10px 18px 8px;border-bottom:1px solid #0f2744;
        display:flex;align-items:center;justify-content:space-between;flex-shrink:0}}
#header h1{{font-size:16px;font-weight:700;
           background:linear-gradient(135deg,#38bdf8,#818cf8);
           -webkit-background-clip:text;-webkit-text-fill-color:transparent}}
.stats{{font-size:10px;color:#334155;font-family:'JetBrains Mono',monospace}}

#pl{{display:flex;flex-wrap:wrap;gap:5px;padding:6px 18px;
    border-bottom:1px solid #0f2744;flex-shrink:0}}
.path-pill{{display:flex;align-items:center;gap:4px;font-size:11px;color:#cbd5e1;
           background:#0d1829;padding:3px 9px;border-radius:20px;border:1px solid;font-weight:600}}
.path-dot{{width:8px;height:8px;border-radius:50%;flex-shrink:0}}

#ll{{display:flex;flex-wrap:wrap;gap:4px;padding:5px 18px;
    border-bottom:1px solid #0f2744;flex-shrink:0}}
.leg{{display:flex;align-items:center;gap:3px;font-size:9.5px;color:#64748b;
     background:#0d1829;padding:2px 7px;border-radius:20px;border:1px solid #0f2744}}
.leg-dot{{width:6px;height:6px;border-radius:50%}}

/* SCROLLABLE CHART AREA — grows to fill remaining page */
#wrap{{flex:1;overflow:auto;padding:16px 18px 30px;}}
#svg-container{{position:relative}}

.img-card{{position:absolute;cursor:pointer;z-index:10}}
.img-card img{{width:70px;height:52px;object-fit:cover;border-radius:6px;
              border:1px solid #1e3a5f;display:block;
              transition:all .25s ease;box-shadow:0 4px 12px rgba(0,0,0,.5)}}
.img-card:hover img{{width:260px;height:195px;border-radius:10px;
                    border-color:#38bdf8;box-shadow:0 16px 50px rgba(0,0,0,.85);
                    position:relative;z-index:100}}
.img-label{{font-size:8.5px;color:#475569;text-align:center;margin-top:2px;
           font-family:'JetBrains Mono',monospace;white-space:nowrap;
           overflow:hidden;text-overflow:ellipsis;max-width:70px;
           transition:max-width .25s}}
.img-card:hover .img-label{{max-width:260px;color:#94a3b8}}

#tooltip{{position:fixed;background:#08111f;border:1px solid #1e3a5f;
         border-radius:10px;padding:12px 15px;font-size:12px;
         pointer-events:none;opacity:0;transition:opacity .15s;
         max-width:260px;box-shadow:0 12px 40px rgba(0,0,0,.8);z-index:9999}}
.tt-title{{font-weight:700;font-size:13px;margin-bottom:2px}}
.tt-user{{font-size:10px;color:#64748b;margin-bottom:3px}}
.tt-time{{font-family:'JetBrains Mono',monospace;font-size:9.5px;color:#475569;margin-bottom:4px}}
.tt-path{{font-size:10px;margin-bottom:4px;font-weight:600}}
.tt-phase{{font-size:9.5px;padding:2px 6px;border-radius:4px;
          display:inline-block;margin-bottom:4px;font-weight:700}}
.tt-desc{{font-size:10.5px;color:#94a3b8;line-height:1.5}}
.empty{{text-align:center;padding:80px;color:#1e3a5f;font-size:13px}}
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
  PATHS.length+' مسیر  |  '+EVENTS.length+' رویداد';

const pl = document.getElementById('pl');
PATHS.forEach(p=>{{
  const d=document.createElement('div');
  d.className='path-pill';
  d.style.borderColor=p.color+'55';
  d.innerHTML='<div class="path-dot" style="background:'+p.color+'"></div>'+p.name;
  pl.appendChild(d);
}});

const usedPhases=[...new Set(EVENTS.map(e=>e.smc_phase).filter(Boolean))];
const ll=document.getElementById('ll');
usedPhases.forEach(p=>{{
  const c=PC[p]||'#64748b';
  const d=document.createElement('div');
  d.className='leg';
  d.innerHTML='<div class="leg-dot" style="background:'+c+'"></div>'+p;
  ll.appendChild(d);
}});

if(!EVENTS.length){{
  document.getElementById('wrap').innerHTML=
    '<div class="empty">🗓️<br><br>هنوز رویدادی ثبت نشده</div>';
}}else{{draw();}}

function draw(){{
  EVENTS.forEach(e=>e._d=new Date(e.dt));
  const sorted=[...EVENTS].sort((a,b)=>a._d-b._d);
  const pMap={{}};
  PATHS.forEach(p=>pMap[p.id]=p);

  const pCol={{}};
  if(PATHS.length>0) pCol[PATHS[0].id]=0;
  let lft=-1,rgt=1;
  PATHS.slice(1).forEach(p=>{{
    if(Math.abs(lft)<=rgt){{pCol[p.id]=lft--;}}
    else{{pCol[p.id]=rgt++;}}
  }});

  const COL_W=340,NR=14,RH=100,CARD_W=200,CARD_H=72,PT=50;
  const allCols=Object.values(pCol);
  const minC=allCols.length?Math.min(...allCols):0;
  const maxC=allCols.length?Math.max(...allCols):0;
  const svgW=(maxC-minC+1)*COL_W+300;
  const svgH=PT+sorted.length*RH+60;

  const ax=col=>(col-minC)*COL_W+130;

  const svg=d3.select('#svg').attr('width',svgW).attr('height',svgH);
  svg.selectAll('*').remove();
  document.querySelectorAll('.img-card').forEach(el=>el.remove());

  const defs=svg.append('defs');
  const gf=defs.append('filter').attr('id','glow');
  gf.append('feGaussianBlur').attr('stdDeviation','3').attr('result','blur');
  const fm=gf.append('feMerge');
  fm.append('feMergeNode').attr('in','blur');
  fm.append('feMergeNode').attr('in','SourceGraphic');

  // Draw path axes
  PATHS.forEach(p=>{{
    const bevs=sorted.filter(e=>e.path_id===p.id);
    if(!bevs.length)return;
    const col=pCol[p.id]??0;
    const x=ax(col);

    let yStart=PT;
    if(p.parent_event_id!=null){{
      const pi=sorted.findIndex(e=>e.id===p.parent_event_id);
      if(pi>=0)yStart=PT+pi*RH+RH/2;
    }}
    const lastI=sorted.findIndex(e=>e.id===bevs[bevs.length-1].id);
    const yEnd=PT+lastI*RH+RH/2;

    if(p.parent_event_id!=null){{
      const pev=EVENTS.find(e=>e.id===p.parent_event_id);
      if(pev){{
        const pCol2=pCol[pev.path_id]??0;
        const px=ax(pCol2);
        const pi=sorted.findIndex(e=>e.id===p.parent_event_id);
        const py=PT+pi*RH+RH/2;
        svg.append('path')
          .attr('d',`M${{px}},${{py}} C${{px}},${{py+50}} ${{x}},${{yStart-40}} ${{x}},${{yStart}}`)
          .attr('stroke',p.color).attr('stroke-width',1.5)
          .attr('fill','none').attr('stroke-dasharray','5,3').attr('opacity',.55);
      }}
    }}

    svg.append('line')
      .attr('x1',x).attr('y1',yStart).attr('x2',x).attr('y2',yEnd)
      .attr('stroke',p.color)
      .attr('stroke-width',PATHS[0]?.id===p.id?2:1.5)
      .attr('stroke-dasharray',PATHS[0]?.id===p.id?'none':'6,3')
      .attr('opacity',.3);

    // Path label
    svg.append('text').attr('x',x).attr('y',yStart-18)
      .attr('text-anchor','middle').attr('fill',p.color)
      .attr('font-size',11).attr('font-weight','700')
      .attr('font-family',"'Vazirmatn',sans-serif").text(p.name);
  }});

  const tip=d3.select('#tooltip');
  const container=document.getElementById('svg-container');

  sorted.forEach((ev,i)=>{{
    const y=PT+i*RH+RH/2;
    const col=pCol[ev.path_id]??0;
    const x=ax(col);
    const ec=ev.color||PC[ev.smc_phase]||'#3b82f6';
    const pt=pMap[ev.path_id];
    const pc=pt?pt.color:'#38bdf8';
    const side=col>=0?'right':'left';
    const cardX=side==='right'?x+NR+10:x-NR-10-CARD_W;

    const g=svg.append('g').style('opacity',0).style('cursor','default');

    g.append('line')
      .attr('x1',x+(side==='right'?NR:-NR)).attr('y1',y)
      .attr('x2',side==='right'?cardX:cardX+CARD_W).attr('y2',y)
      .attr('stroke',ec).attr('stroke-width',1)
      .attr('stroke-dasharray','3,2').attr('opacity',.4);

    g.append('rect').attr('x',cardX).attr('y',y-CARD_H/2)
      .attr('width',CARD_W).attr('height',CARD_H)
      .attr('rx',8).attr('fill','#0b1628')
      .attr('stroke',ec).attr('stroke-width',1).attr('opacity',.93);

    g.append('rect').attr('x',cardX+8).attr('y',y-CARD_H/2+6)
      .attr('width',CARD_W-16).attr('height',13)
      .attr('rx',3).attr('fill',ec).attr('opacity',.15);
    g.append('text').attr('x',cardX+CARD_W/2).attr('y',y-CARD_H/2+16)
      .attr('text-anchor','middle').attr('fill',ec)
      .attr('font-size',8).attr('font-weight','700')
      .attr('font-family',"'Vazirmatn',sans-serif")
      .text(ev.smc_phase||'');

    const ttl=ev.title.length>24?ev.title.slice(0,24)+'…':ev.title;
    g.append('text').attr('x',cardX+CARD_W/2).attr('y',y+1)
      .attr('text-anchor','middle').attr('fill','#e2e8f0')
      .attr('font-size',12).attr('font-weight','600')
      .attr('font-family',"'Vazirmatn',sans-serif").text(ttl);

    if(ev.user_name){{
      g.append('text').attr('x',cardX+CARD_W/2).attr('y',y+15)
        .attr('text-anchor','middle').attr('fill','#475569')
        .attr('font-size',9).attr('font-family',"'JetBrains Mono',monospace")
        .text('@'+ev.user_name);
    }}

    g.append('text').attr('x',cardX+CARD_W/2).attr('y',y+28)
      .attr('text-anchor','middle').attr('fill','#1e3a5f')
      .attr('font-size',8.5).attr('font-family',"'JetBrains Mono',monospace")
      .text(ev.dt);

    if(ev.image_b64){{
      const imgX=side==='right'?cardX+CARD_W+8:cardX-80;
      const ext=(ev.image_name||'chart.png').split('.').pop().toLowerCase();
      const mime=ext==='jpg'||ext==='jpeg'?'image/jpeg':ext==='webp'?'image/webp':'image/png';
      const div=document.createElement('div');
      div.className='img-card';
      div.style.left=imgX+'px';
      div.style.top=(y-27)+'px';
      div.innerHTML='<img src="data:'+mime+';base64,'+ev.image_b64+'" alt="'+(ev.image_name||'chart')+'">'
        +'<div class="img-label">'+(ev.image_name||'chart')+'</div>';
      container.appendChild(div);
    }}

    g.append('circle').attr('cx',x).attr('cy',y).attr('r',NR+5)
      .attr('fill',ec).attr('opacity',.07).attr('filter','url(#glow)');
    g.append('circle').attr('cx',x).attr('cy',y).attr('r',NR+2)
      .attr('fill','none').attr('stroke',pc).attr('stroke-width',1).attr('opacity',.35);
    g.append('circle').attr('cx',x).attr('cy',y).attr('r',NR)
      .attr('fill','#070c18').attr('stroke',ec).attr('stroke-width',2.5);
    g.append('circle').attr('cx',x).attr('cy',y).attr('r',5)
      .attr('fill',ec).attr('filter','url(#glow)');

    g.on('mousemove',evt=>{{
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

    g.transition().delay(i*40).duration(300).style('opacity',1);
  }});
}}
</script>
</body>
</html>"""

    import streamlit.components.v1 as components
    components.html(html, height=chart_h, scrolling=True)
