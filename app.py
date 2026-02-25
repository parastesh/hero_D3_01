import streamlit as st
import sqlite3
import json
import base64
from datetime import date, datetime

APP_NAME    = "SMC Timeline"
APP_VERSION = "v2.0"
APP_DESC    = "ابزار تحلیل و ثبت رویدادهای بازار بر اساس متدولوژی Smart Money Concept"

ROLE_LABELS = {"manager": "🔑 مدیر", "creator": "✏️ سازنده", "viewer": "👁️ ناظر"}

# ══════════════════════════════════════════════════════════════════
#  DB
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
        return c.execute(sql, params).lastrowid

def init_db():
    with get_conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS users (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            role TEXT NOT NULL DEFAULT 'viewer'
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

        # Seed: Manager default + main path
        c.execute("INSERT OR IGNORE INTO users (name,role) VALUES ('مدیر','manager')")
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
        for tbl, col, defn in [
            ("events","path_id","INTEGER NOT NULL DEFAULT 1"),
            ("events","user_id","INTEGER DEFAULT NULL"),
            ("events","image","BLOB"),
            ("events","image_name","TEXT"),
            ("events","smc_phase","TEXT DEFAULT ''"),
            ("users","role","TEXT NOT NULL DEFAULT 'viewer'"),
        ]:
            cols = [r[1] for r in c.execute(f"PRAGMA table_info({tbl})").fetchall()]
            if col not in cols:
                c.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {defn}")

        # Clean orphan paths
        c.execute("""DELETE FROM paths WHERE id!=1 AND parent_event_id IS NOT NULL
                     AND parent_event_id NOT IN (SELECT id FROM events)""")

        # Migrate old branches if exists
        try:
            for b in c.execute("SELECT * FROM branches").fetchall():
                b = dict(b)
                c.execute("INSERT OR IGNORE INTO paths (id,name,color,parent_event_id) VALUES (?,?,?,?)",
                          (b['id'],b['name'],b['color'],b.get('parent_event_id')))
            c.execute("UPDATE events SET path_id=branch_id WHERE path_id IS NULL OR path_id=0")
        except Exception:
            pass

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

def get_path_creator_name(path):
    if not path.get('creator_user_id'):
        return None
    users = get_users()
    u = next((u for u in users if u['id'] == path['creator_user_id']), None)
    return u['name'] if u else None

init_db()
TIME_OPTIONS = [f"{h:02d}:{m:02d}" for h in range(0,24) for m in (0,30)]

# ══════════════════════════════════════════════════════════════════
#  SESSION STATE
# ══════════════════════════════════════════════════════════════════
st.set_page_config(page_title=APP_NAME, layout="wide", page_icon="📈")

def ss(key, default):
    if key not in st.session_state:
        st.session_state[key] = default

ss("page", "timeline")
ss("current_user", "مدیر")   # default: مدیر
ss("focus_path", None)
ss("sidebar_form", None)      # which form is open in sidebar

# ══════════════════════════════════════════════════════════════════
#  GLOBAL CSS
# ══════════════════════════════════════════════════════════════════
st.markdown("""
<style>
/* Sidebar width */
section[data-testid="stSidebar"]{min-width:320px!important;max-width:340px!important}
/* Remove bottom padding on main */
.main .block-container{padding-bottom:4px!important;padding-top:8px!important}
/* Nav pills */
.stButton button{border-radius:18px!important;font-size:13px!important}
/* Info box top bar */
.top-info{
  background:linear-gradient(135deg,#0a1628 60%,#0d1f3c);
  border:1px solid #1e3a5f;border-radius:10px;
  padding:10px 16px;margin-bottom:10px;
  display:flex;align-items:center;gap:14px;
}
.top-info .user-badge{
  font-size:15px;font-weight:700;color:#e2e8f0;white-space:nowrap;
}
.top-info .role-tag{
  font-size:11px;padding:2px 10px;border-radius:20px;
  background:#0f2744;border:1px solid #1e3a5f;color:#94a3b8;
}
.top-info .spacer{flex:1}
.top-info .ver{font-size:10px;color:#334155;font-family:monospace}
/* Menu buttons row */
.menu-row{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px}
</style>
""", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════
#  TOP BAR
# ══════════════════════════════════════════════════════════════════
users    = get_users()
user_map = {u['name']: u for u in users}
user_names = [u['name'] for u in users]

col_a, col_b, col_e, col_c, col_d = st.columns([1.2, 1.2, 1.2, 2.5, 1.5])

with col_a:
    if st.button("📊 Timeline", use_container_width=True,
                 type="primary" if st.session_state.page=="timeline" else "secondary"):
        st.session_state.page = "timeline"
        st.session_state.sidebar_form = None
        st.rerun()

with col_b:
    if st.button("⚙️ مدیریت", use_container_width=True,
                 type="primary" if st.session_state.page=="manager" else "secondary"):
        st.session_state.page = "manager"
        st.session_state.sidebar_form = None
        st.rerun()

with col_e:
    if st.button("📈 چارت SMC", use_container_width=True,
                 type="primary" if st.session_state.page=="chart" else "secondary"):
        st.session_state.page = "chart"
        st.session_state.sidebar_form = None
        st.rerun()

with col_c:
    sel_user = st.selectbox(
        "کاربر",
        user_names if user_names else ["—"],
        index=user_names.index(st.session_state.current_user)
              if st.session_state.current_user in user_names else 0,
        label_visibility="collapsed"
    )
    st.session_state.current_user = sel_user if sel_user != "—" else None

with col_d:
    show_info = st.button("ℹ️ راهنما / درباره", use_container_width=True)

# Current user info
cu       = user_map.get(st.session_state.current_user) if st.session_state.current_user else None
cu_role  = cu['role'] if cu else None
cu_name  = cu['name'] if cu else "ناشناس"
role_lbl = ROLE_LABELS.get(cu_role, "—")

# Top info bar
if cu:
    st.markdown(f"""
    <div class="top-info">
      <span style="font-size:22px">👤</span>
      <span class="user-badge">شما با عنوان <b>{cu_name}</b> وارد شده‌اید</span>
      <span class="role-tag">{role_lbl}</span>
      <span class="spacer"></span>
      <span class="ver">{APP_NAME} {APP_VERSION}</span>
    </div>
    """, unsafe_allow_html=True)

# Info popup
if show_info:
    with st.expander("ℹ️ درباره محصول و راهنمای استفاده", expanded=True):
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"""
### 📈 {APP_NAME} {APP_VERSION}
{APP_DESC}

**امکانات اصلی:**
- ثبت رویدادهای بازار روی Timeline بصری
- مدیریت مسیرهای موازی (مثل Git branches)
- آپلود چارت برای هر رویداد
- سیستم دسترسی سه‌سطحی
""")
        with c2:
            st.markdown(f"""
### 🔐 سطوح دسترسی

| نقش | امکانات |
|-----|---------|
| 🔑 مدیر | همه چیز |
| ✏️ سازنده | ایجاد/ویرایش رویداد و مسیر خود |
| 👁️ ناظر | فقط مشاهده |

### 📖 راهنمای سریع
1. کاربر خود را از بالا انتخاب کنید
2. از منوی سایدبار فرم مورد نظر را باز کنید
3. رویداد یا مسیر جدید بسازید
4. روی دکمه‌های مسیر کلیک کنید تا فیلتر شود
""")

st.markdown("---")

# ══════════════════════════════════════════════════════════════════
#  MANAGER PAGE
# ══════════════════════════════════════════════════════════════════
if st.session_state.page == "manager":

    if cu_role != 'manager':
        st.warning("⛔ فقط مدیر می‌تواند به این بخش دسترسی داشته باشد.")
        st.stop()

    st.markdown("## ⚙️ پنل مدیریت")
    tab_users, tab_titles, tab_phases, tab_paths, tab_events = st.tabs(
        ["👤 کاربران", "📝 عناوین", "📌 مراحل SMC", "🛤️ مسیرها", "🗓️ رویدادها"])

    with tab_users:
        st.markdown("#### مدیریت کاربران")
        all_u = get_users()
        for u in all_u:
            c1,c2,c3 = st.columns([3,2,1])
            c1.markdown(f"**{u['name']}**")
            nr = c2.selectbox("", list(ROLE_LABELS.keys()),
                              index=list(ROLE_LABELS.keys()).index(u['role']),
                              format_func=lambda x: ROLE_LABELS[x],
                              key=f"r_{u['id']}", label_visibility="collapsed")
            if nr != u['role']:
                run("UPDATE users SET role=? WHERE id=?", (nr, u['id'])); st.rerun()
            if c3.button("🗑️", key=f"du_{u['id']}"):
                run("DELETE FROM users WHERE id=?", (u['id'],)); st.rerun()

        st.markdown("---")
        with st.form("add_user", clear_on_submit=True):
            uc1,uc2 = st.columns([3,2])
            nu = uc1.text_input("نام کاربر جدید")
            nr2 = uc2.selectbox("نقش", list(ROLE_LABELS.keys()), format_func=lambda x: ROLE_LABELS[x])
            if st.form_submit_button("➕ اضافه کردن", use_container_width=True):
                if nu.strip():
                    try: run("INSERT INTO users (name,role) VALUES (?,?)",(nu.strip(),nr2)); st.success("✓"); st.rerun()
                    except: st.error("نام تکراری است")
                else: st.warning("نام اجباریست")

    with tab_titles:
        for t in get_titles():
            c1,c2=st.columns([5,1]); c1.markdown(f"• {t['title']}")
            if c2.button("🗑️",key=f"dt_{t['id']}"): run("DELETE FROM event_titles WHERE id=?",(t['id'],)); st.rerun()
        st.markdown("---")
        with st.form("add_title", clear_on_submit=True):
            nt=st.text_input("عنوان جدید")
            if st.form_submit_button("➕ اضافه", use_container_width=True):
                if nt.strip():
                    try: run("INSERT INTO event_titles (title) VALUES (?)",(nt.strip(),)); st.success("✓"); st.rerun()
                    except: st.error("تکراری")

    with tab_phases:
        for ph in get_phases():
            c1,c2,c3=st.columns([3,1,1])
            c1.markdown(f"<span style='color:{ph['color']}'>●</span> {ph['name']}", unsafe_allow_html=True)
            nc=c2.color_picker("",ph['color'],key=f"phc_{ph['id']}",label_visibility="collapsed")
            if nc!=ph['color']: run("UPDATE smc_phases SET color=? WHERE id=?",(nc,ph['id'])); st.rerun()
            if c3.button("🗑️",key=f"dph_{ph['id']}"): run("DELETE FROM smc_phases WHERE id=?",(ph['id'],)); st.rerun()
        st.markdown("---")
        with st.form("add_phase", clear_on_submit=True):
            pc1,pc2=st.columns([3,1])
            np_=pc1.text_input("نام مرحله"); npc=pc2.color_picker("رنگ","#3b82f6")
            if st.form_submit_button("➕ اضافه", use_container_width=True):
                if np_.strip():
                    try: run("INSERT INTO smc_phases (name,color) VALUES (?,?)",(np_.strip(),npc)); st.success("✓"); st.rerun()
                    except: st.error("تکراری")

    with tab_paths:
        for p in get_paths():
            c1,c2=st.columns([5,1])
            creator = get_path_creator_name(p)
            creator_txt = f" (ساخته: {creator})" if creator else ""
            c1.markdown(f"<span style='color:{p['color']}'>●</span> **{p['name']}**{creator_txt}", unsafe_allow_html=True)
            if p['id']!=1:
                if c2.button("🗑️",key=f"dp_{p['id']}"):
                    run("DELETE FROM events WHERE path_id=?",(p['id'],))
                    run("DELETE FROM paths WHERE id=?",(p['id'],)); st.rerun()

    with tab_events:
        all_ev=get_events()
        if all_ev:
            for ev in all_ev:
                c1,c2=st.columns([5,1])
                c1.markdown(f"**{ev['title']}** — {ev['dt']} | 👤 {ev.get('user_name','—')} | 🛤️ {ev.get('path_name','—')}")
                if c2.button("🗑️",key=f"dev_{ev['id']}"): run("DELETE FROM events WHERE id=?",(ev['id'],)); st.rerun()
        else: st.info("رویدادی وجود ندارد")

# ══════════════════════════════════════════════════════════════════
#  TIMELINE PAGE
# ══════════════════════════════════════════════════════════════════
elif st.session_state.page == "timeline":

    can_create = cu_role in ('manager','creator')

    if not cu:
        st.info("👆 لطفاً از بالا یک کاربر انتخاب کنید.")
        st.stop()

    paths   = get_paths()
    events  = get_events()
    phases  = get_phases()
    titles  = get_titles()

    phase_color_map = {p['name']: p['color'] for p in phases}
    path_map        = {p['id']: p for p in paths}
    event_map       = {e['id']: e for e in events}
    title_list      = [t['title'] for t in titles] + ["✏️ عنوان دلخواه..."]
    phase_list      = [p['name'] for p in phases]

    # ── Path filter buttons
    if paths:
        btn_cols = st.columns(len(paths) + 1)
        with btn_cols[0]:
            if st.button("🌐 همه", use_container_width=True,
                         type="primary" if st.session_state.focus_path is None else "secondary"):
                st.session_state.focus_path = None; st.rerun()
        for i, p in enumerate(paths):
            creator = get_path_creator_name(p)
            btn_label = f"● {p['name']}" + (f" / {creator}" if creator else "")
            with btn_cols[i+1]:
                focused = st.session_state.focus_path == p['id']
                if st.button(btn_label, key=f"fp_{p['id']}", use_container_width=True,
                             type="primary" if focused else "secondary"):
                    st.session_state.focus_path = None if focused else p['id']
                    st.rerun()

    focus_path     = st.session_state.focus_path
    focused_events = [e for e in events if focus_path is None or e['path_id']==focus_path]
    focused_paths  = [p for p in paths if focus_path is None or p['id']==focus_path]

    # ══════════════════════════════════════════════════════════════
    #  SIDEBAR — Menu + Forms
    # ══════════════════════════════════════════════════════════════
    with st.sidebar:
        st.markdown("## 📋 منو")

        # ── Menu sections
        MENU = []
        if can_create:
            MENU += [
                ("event_new",    "➕ رویداد جدید"),
                ("path_new",     "🛤️ مسیر جدید"),
                ("event_edit",   "✏️ ویرایش رویداد"),
                ("path_delete",  "🗑️ حذف مسیر"),
            ]
        MENU += [
            ("help_access", "🔐 سطح دسترسی من"),
        ]

        # Sub-menu grouping
        st.markdown("#### 📁 مدیریت رویداد و مسیر" if can_create else "#### 📖 اطلاعات")

        for key, label in MENU:
            active = st.session_state.sidebar_form == key
            if st.button(label, key=f"menu_{key}", use_container_width=True,
                         type="primary" if active else "secondary"):
                st.session_state.sidebar_form = None if active else key
                st.rerun()

        st.markdown("---")
        form = st.session_state.sidebar_form

        # ── FORM: Add Event
        if form == "event_new" and can_create:
            st.markdown("### ➕ رویداد جدید")
            with st.form("add_form", clear_on_submit=True):
                path_opts = {p['name']: p['id'] for p in paths}
                sel_path  = st.selectbox("🛤️ مسیر", list(path_opts.keys()))

                sel_title_opt = st.selectbox("📝 عنوان", title_list)
                custom_title  = ""
                if sel_title_opt == "✏️ عنوان دلخواه...":
                    custom_title = st.text_input("عنوان دلخواه")

                cd,ct = st.columns([3,2])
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
                    ft = custom_title.strip() if sel_title_opt=="✏️ عنوان دلخواه..." else sel_title_opt
                    if not ft:
                        st.warning("عنوان اجباریست")
                    else:
                        dt_val    = f"{ev_date.strftime('%Y-%m-%d')} {ev_time}"
                        img_bytes = ev_img.read() if ev_img else None
                        img_name  = ev_img.name  if ev_img else None
                        run("""INSERT INTO events (path_id,user_id,title,dt,desc,color,smc_phase,image,image_name)
                               VALUES (?,?,?,?,?,?,?,?,?)""",
                            (path_opts[sel_path], cu['id'], ft, dt_val,
                             ev_desc, ev_color, sel_phase or "", img_bytes, img_name))
                        st.success("رویداد اضافه شد ✓"); st.rerun()

        # ── FORM: New Path
        elif form == "path_new" and can_create:
            st.markdown("### 🛤️ مسیر جدید")
            with st.form("path_form", clear_on_submit=True):
                path_name  = st.text_input("نام مسیر *")
                path_color = st.color_picker("رنگ مسیر", "#f59e0b")

                start_type = st.radio("نقطه شروع",
                    ["از ابتدا", "از یک نقطه روی مسیر دیگه"])

                parent_event_id = None
                if start_type == "از یک نقطه روی مسیر دیگه":
                    if paths:
                        fork_path_opts = {p['name']: p['id'] for p in paths}
                        sel_fork_path  = st.selectbox("مسیر مبدأ", list(fork_path_opts.keys()))
                        fork_pid = fork_path_opts[sel_fork_path]
                        fork_events = [e for e in events if e['path_id']==fork_pid]
                        if fork_events:
                            ev_fork_opts = {f"{e['title']} — {e['dt']}": e['id'] for e in fork_events}
                            sel_fork = st.selectbox("نقطه انشعاب", list(ev_fork_opts.keys()))
                            parent_event_id = ev_fork_opts[sel_fork]
                        else:
                            st.info("این مسیر رویدادی ندارد")
                    else:
                        st.info("هنوز مسیری وجود ندارد")

                if st.form_submit_button("🛤️ ایجاد مسیر", use_container_width=True):
                    if path_name.strip():
                        run("INSERT INTO paths (name,color,creator_user_id,parent_event_id) VALUES (?,?,?,?)",
                            (path_name.strip(), path_color, cu['id'], parent_event_id))
                        st.success(f"مسیر '{path_name}' ساخته شد ✓"); st.rerun()
                    else:
                        st.warning("نام مسیر اجباریست")

        # ── FORM: Edit Event
        elif form == "event_edit" and can_create:
            st.markdown("### ✏️ ویرایش رویداد")
            my_events = events if cu_role=='manager' else [e for e in events if e.get('user_id')==cu['id']]
            if my_events:
                ev_edit_opts = {f"{e['title']} — {e['dt']}": e['id'] for e in my_events}
                sel_e = st.selectbox("رویداد", list(ev_edit_opts.keys()))
                eid   = ev_edit_opts[sel_e]
                ev    = event_map[eid]
                with st.form("edit_form"):
                    et_opt = st.selectbox("عنوان", title_list,
                        index=title_list.index(ev['title']) if ev['title'] in title_list else len(title_list)-1)
                    et_custom=""
                    if et_opt=="✏️ عنوان دلخواه...":
                        et_custom=st.text_input("عنوان دلخواه",ev['title'])

                    ev_dt = ev['dt'].split(' ') if ' ' in ev['dt'] else [ev['dt'],"09:00"]
                    try: ev_date_o=datetime.strptime(ev_dt[0],"%Y-%m-%d").date()
                    except: ev_date_o=date.today()
                    ed1,ed2=st.columns([3,2])
                    with ed1: edt_date=st.date_input("تاریخ",ev_date_o,key="edt")
                    with ed2:
                        tidx=TIME_OPTIONS.index(ev_dt[1]) if ev_dt[1] in TIME_OPTIONS else 18
                        edt_time=st.selectbox("ساعت",TIME_OPTIONS,index=tidx,key="ett")

                    eph_idx=phase_list.index(ev['smc_phase']) if ev.get('smc_phase') in phase_list else 0
                    eph=st.selectbox("مرحله",phase_list,index=eph_idx) if phase_list else ""
                    ecl=st.color_picker("رنگ",ev['color'])
                    eds=st.text_area("توضیحات",ev['desc'] or "")
                    ni=st.file_uploader("📊 چارت جدید",type=["png","jpg","jpeg","webp"],key="ei")

                    ec1,ec2=st.columns(2)
                    if ec1.form_submit_button("✅ بروزرسانی",use_container_width=True):
                        ft=et_custom.strip() if et_opt=="✏️ عنوان دلخواه..." else et_opt
                        edt=f"{edt_date.strftime('%Y-%m-%d')} {edt_time}"
                        if ni:
                            run("UPDATE events SET title=?,dt=?,desc=?,color=?,smc_phase=?,image=?,image_name=? WHERE id=?",
                                (ft,edt,eds,ecl,eph,ni.read(),ni.name,eid))
                        else:
                            run("UPDATE events SET title=?,dt=?,desc=?,color=?,smc_phase=? WHERE id=?",
                                (ft,edt,eds,ecl,eph,eid))
                        st.success("✓"); st.rerun()
                    if ec2.form_submit_button("🗑️ حذف",use_container_width=True):
                        run("DELETE FROM events WHERE id=?",(eid,))
                        st.warning("حذف شد"); st.rerun()
            else:
                st.info("رویداد قابل ویرایشی ندارید")

        # ── FORM: Delete Path
        elif form == "path_delete" and can_create:
            st.markdown("### 🗑️ حذف مسیر")
            my_paths = [p for p in paths if p['id']!=1 and
                        (cu_role=='manager' or p.get('creator_user_id')==cu['id'])]
            if my_paths:
                pt_opts = {p['name']: p['id'] for p in my_paths}
                sel_del = st.selectbox("مسیر", list(pt_opts.keys()))
                st.warning("⚠️ همه رویدادهای این مسیر هم حذف می‌شوند!")
                if st.button("🗑️ حذف مسیر", use_container_width=True, type="primary"):
                    run("DELETE FROM events WHERE path_id=?",(pt_opts[sel_del],))
                    run("DELETE FROM paths WHERE id=?",(pt_opts[sel_del],))
                    if st.session_state.focus_path==pt_opts[sel_del]:
                        st.session_state.focus_path=None
                    st.warning("مسیر حذف شد"); st.rerun()
            else:
                st.info("مسیری برای حذف ندارید")

        # ── INFO: Access Level
        elif form == "help_access":
            st.markdown("### 🔐 سطح دسترسی شما")
            st.markdown(f"""
**کاربر:** {cu_name}
**نقش:** {role_lbl}

---
""")
            if cu_role == 'manager':
                st.success("✅ دسترسی کامل به همه امکانات")
                st.markdown("- ایجاد/حذف/ویرایش همه رویدادها\n- ایجاد/حذف همه مسیرها\n- مدیریت کاربران و تنظیمات")
            elif cu_role == 'creator':
                st.info("✏️ دسترسی ایجاد و ویرایش")
                st.markdown("- ایجاد رویداد و مسیر جدید\n- ویرایش/حذف رویدادها و مسیرهای خودتان\n- مشاهده همه مسیرها")
            else:
                st.warning("👁️ فقط مشاهده")
                st.markdown("- مشاهده همه Timeline\n- بدون امکان ایجاد یا ویرایش")

        elif form is None and can_create:
            st.markdown("""
<div style="color:#334155;font-size:13px;padding:10px;text-align:center;
            border:1px dashed #1e3a5f;border-radius:8px;margin-top:8px">
از منوی بالا یک گزینه انتخاب کنید
</div>
""", unsafe_allow_html=True)
        elif not can_create:
            st.markdown(f"""
<div style="color:#64748b;font-size:13px;padding:14px;text-align:center;
            border:1px solid #1e3a5f;border-radius:8px;margin-top:8px;background:#0b1628">
👁️ حالت مشاهده<br><br>
<b>{cu_name}</b> عزیز،<br>
شما دسترسی مشاهده دارید.<br>
برای ایجاد رویداد با مدیر تماس بگیرید.
</div>
""", unsafe_allow_html=True)

    # ══════════════════════════════════════════════════════════════
    #  D3 CHART
    # ══════════════════════════════════════════════════════════════
    paths_json        = json.dumps(focused_paths,   ensure_ascii=False)
    events_json       = json.dumps(focused_events,  ensure_ascii=False)
    all_paths_json    = json.dumps(paths,            ensure_ascii=False)
    phase_colors_json = json.dumps(phase_color_map,  ensure_ascii=False)

    # Build path→creator name map for JS
    path_creators = {}
    for p in paths:
        creator = get_path_creator_name(p)
        if creator:
            path_creators[p['id']] = creator
    path_creators_json = json.dumps(path_creators)

    ev_count = len(focused_events)
    chart_h  = max(500, ev_count * 100 + 140)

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
#header{{padding:8px 16px;border-bottom:1px solid #0f2744;
        display:flex;align-items:center;justify-content:space-between;flex-shrink:0}}
#header h1{{font-size:15px;font-weight:700;
           background:linear-gradient(135deg,#38bdf8,#818cf8);
           -webkit-background-clip:text;-webkit-text-fill-color:transparent}}
.stats{{font-size:10px;color:#334155;font-family:'JetBrains Mono',monospace}}
#pl{{display:flex;flex-wrap:wrap;gap:5px;padding:5px 16px;
    border-bottom:1px solid #0f2744;flex-shrink:0}}
.path-pill{{display:flex;align-items:center;gap:4px;font-size:10.5px;color:#cbd5e1;
           background:#0d1829;padding:3px 9px;border-radius:20px;border:1px solid;font-weight:600}}
.path-dot{{width:8px;height:8px;border-radius:50%;flex-shrink:0}}
.path-creator{{font-size:9px;color:#475569;margin-left:2px}}
#ll{{display:flex;flex-wrap:wrap;gap:4px;padding:5px 16px;
    border-bottom:1px solid #0f2744;flex-shrink:0}}
.leg{{display:flex;align-items:center;gap:3px;font-size:9.5px;color:#64748b;
     background:#0d1829;padding:2px 7px;border-radius:20px;border:1px solid #0f2744}}
.leg-dot{{width:6px;height:6px;border-radius:50%}}
#wrap{{flex:1;overflow:auto;padding:14px 16px 30px}}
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
.tt-phase{{font-size:9.5px;padding:2px 6px;border-radius:4px;display:inline-block;margin-bottom:4px;font-weight:700}}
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
const PATHS         = {paths_json};
const EVENTS        = {events_json};
const PC            = {phase_colors_json};
const PATH_CREATORS = {path_creators_json};

document.getElementById('stats').textContent =
  PATHS.length+' مسیر  |  '+EVENTS.length+' رویداد';

const pl=document.getElementById('pl');
PATHS.forEach(p=>{{
  const creator = PATH_CREATORS[p.id];
  const d=document.createElement('div');
  d.className='path-pill';
  d.style.borderColor=p.color+'55';
  d.innerHTML='<div class="path-dot" style="background:'+p.color+'"></div>'+p.name
    +(creator?'<span class="path-creator">/ '+creator+'</span>':'');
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
    '<div class="empty">🗓️<br><br>هنوز رویدادی ثبت نشده<br>از منوی سایدبار شروع کنید</div>';
}}else{{draw();}}

function draw(){{
  EVENTS.forEach(e=>e._d=new Date(e.dt));
  const sorted=[...EVENTS].sort((a,b)=>a._d-b._d);
  const pMap={{}};
  PATHS.forEach(p=>pMap[p.id]=p);

  const pCol={{}};
  if(PATHS.length>0)pCol[PATHS[0].id]=0;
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

    // Path label + creator
    const creator=PATH_CREATORS[p.id];
    svg.append('text').attr('x',x).attr('y',yStart-20)
      .attr('text-anchor','middle').attr('fill',p.color)
      .attr('font-size',11).attr('font-weight','700')
      .attr('font-family',"'Vazirmatn',sans-serif").text(p.name);
    if(creator){{
      svg.append('text').attr('x',x).attr('y',yStart-7)
        .attr('text-anchor','middle').attr('fill','#334155')
        .attr('font-size',9).attr('font-family',"'JetBrains Mono',monospace")
        .text('@'+creator);
    }}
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
      .attr('stroke',ec).attr('stroke-width',1).attr('stroke-dasharray','3,2').attr('opacity',.4);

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
      .attr('font-family',"'Vazirmatn',sans-serif").text(ev.smc_phase||'');

    const ttl=ev.title.length>24?ev.title.slice(0,24)+'…':ev.title;
    g.append('text').attr('x',cardX+CARD_W/2).attr('y',y+2)
      .attr('text-anchor','middle').attr('fill','#e2e8f0')
      .attr('font-size',12).attr('font-weight','600')
      .attr('font-family',"'Vazirmatn',sans-serif").text(ttl);

    if(ev.user_name){{
      g.append('text').attr('x',cardX+CARD_W/2).attr('y',y+16)
        .attr('text-anchor','middle').attr('fill','#475569')
        .attr('font-size',9).attr('font-family',"'JetBrains Mono',monospace")
        .text('@'+ev.user_name);
    }}

    g.append('text').attr('x',cardX+CARD_W/2).attr('y',y+29)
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
      div.innerHTML='<img src="data:'+mime+';base64,'+ev.image_b64+'" alt="'+(ev.image_name||'')+'">'+
        '<div class="img-label">'+(ev.image_name||'chart')+'</div>';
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



# ══════════════════════════════════════════════════════════════════
#  CHART PAGE  —  EODHD (EOD daily data)
# ══════════════════════════════════════════════════════════════════
elif st.session_state.page == "chart":
    import requests

    EODHD_KEY = "699ea3f46674c5.59837014"

    SYMBOL_MAP = {
        "XAU/USD (طلا)":   "XAUUSD.FOREX",
        "EUR/USD":          "EURUSD.FOREX",
        "GBP/USD":          "GBPUSD.FOREX",
        "USD/JPY":          "USDJPY.FOREX",
        "BTC/USD":          "BTC-USD.CC",
        "ETH/USD":          "ETH-USD.CC",
        "S&P 500":          "SPY.US",
        "NASDAQ":           "QQQ.US",
    }

    PERIOD_MAP = {
        "روزانه (1d)": "d",
        "هفتگی (1w)":  "w",
        "ماهانه (1m)": "m",
    }

    st.markdown("## 📈 چارت SMC — EODHD (داده روزانه)")
    st.caption("پلن رایگان EODHD فقط داده EOD (روزانه/هفتگی/ماهانه) دارد.")

    with st.sidebar:
        st.markdown("## ⚙️ تنظیمات چارت")

        sym_opts = list(SYMBOL_MAP.keys())
        symbol   = st.selectbox("نماد", sym_opts,
                                 index=sym_opts.index(st.session_state.get("td_symbol", sym_opts[0]))
                                 if st.session_state.get("td_symbol") in sym_opts else 0)

        period_opts = list(PERIOD_MAP.keys())
        period      = st.selectbox("دوره", period_opts, index=0)

        n_candles  = st.number_input("تعداد کندل", min_value=20, max_value=1000,
                                      value=int(st.session_state.get("td_n", 100)))
        pip_filter = st.number_input("فیلتر پیپ (pip)", min_value=1, max_value=5000,
                                      value=int(st.session_state.get("td_pip", 30)),
                                      help="برای XAU/USD روزانه، عدد بزرگتری مثل 200-500 مناسب‌تر است")

        fetch_btn = st.button("🔄 دریافت و رسم", use_container_width=True, type="primary")
        st.markdown("---")
        st.info("💡 برای داده intraday (5min/1h) نیاز به پلن پولی EODHD دارید.")

    candles_data = st.session_state.get("td_candles", None)

    if fetch_btn:
        eodhd_sym = SYMBOL_MAP.get(symbol, "XAUUSD.FOREX")
        eodhd_per = PERIOD_MAP.get(period, "d")

        with st.spinner(f"دریافت {n_candles} کندل برای {symbol}..."):
            try:
                url = (f"https://eodhd.com/api/eod/{eodhd_sym}"
                       f"?period={eodhd_per}&api_token={EODHD_KEY}&fmt=json"
                       f"&order=a")   # a = ascending (قدیم به جدید)
                resp = requests.get(url, timeout=20)

                if resp.status_code == 403:
                    st.error("❌ خطای 403: دسترسی محدود. این نماد یا endpoint در پلن شما نیست.")
                    candles_data = None
                elif resp.status_code != 200:
                    st.error(f"❌ خطای HTTP {resp.status_code}: {resp.text[:300]}")
                    candles_data = None
                else:
                    raw = resp.json()
                    if isinstance(raw, dict) and "message" in raw:
                        st.error(f"❌ خطای API: {raw['message']}")
                        candles_data = None
                    elif not isinstance(raw, list) or len(raw) == 0:
                        st.error(f"❌ داده‌ای دریافت نشد: {str(raw)[:300]}")
                        candles_data = None
                    else:
                        raw = raw[-n_candles:]
                        candles_data = [{
                            "datetime": r.get("date", ""),
                            "open":   float(r["open"]),
                            "high":   float(r["high"]),
                            "low":    float(r["low"]),
                            "close":  float(r["close"]),
                            "volume": float(r.get("volume", 0))
                        } for r in raw]

                        st.session_state.td_candles = candles_data
                        st.session_state.td_symbol  = symbol
                        st.session_state.td_period  = period
                        st.session_state.td_n       = n_candles
                        st.session_state.td_pip     = pip_filter
                        st.success(f"✅ {len(candles_data)} کندل دریافت شد | از {candles_data[0]['datetime']} تا {candles_data[-1]['datetime']}")

            except requests.exceptions.ConnectionError:
                st.error("❌ اتصال ممکن نیست — اینترنت یا VPN را چک کنید")
                candles_data = None
            except Exception as ex:
                st.error(f"❌ خطا: {ex}")
                candles_data = None

    if candles_data:
        sym_d   = st.session_state.get("td_symbol", symbol)
        per_d   = st.session_state.get("td_period", period)
        pip_d   = int(st.session_state.get("td_pip", pip_filter))
        cj      = json.dumps(candles_data, ensure_ascii=False)

        chart_html = """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600;700&family=Syne:wght@800&display=swap');
:root{--bg:#060a12;--bg2:#0a1020;--border:#1a2d4a;--text:#c8d8f0;--muted:#3a5070;
      --bull:#00d4aa;--bear:#ff4560;--gold:#f0b429}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;overflow:hidden;background:var(--bg);color:var(--text);
          font-family:'JetBrains Mono',monospace;display:flex;flex-direction:column}
#hdr{display:flex;align-items:center;justify-content:space-between;padding:7px 14px;
     background:var(--bg2);border-bottom:1px solid var(--border);flex-shrink:0}
.sym{font-family:'Syne',sans-serif;font-size:16px;font-weight:800;color:var(--gold)}
.meta{font-size:10px;color:var(--muted);display:flex;gap:12px}
.meta span{color:var(--text)}
#leg{display:flex;align-items:center;gap:12px;padding:4px 14px;flex-shrink:0;
     border-bottom:1px solid var(--border);flex-wrap:wrap}
.li{display:flex;align-items:center;gap:4px;font-size:9.5px;color:var(--muted)}
.rings{position:relative;width:20px;height:20px;display:flex;align-items:center;justify-content:center;flex-shrink:0}
.ri{width:7px;height:7px;border-radius:50%;border:2px solid;z-index:1}
.ro{position:absolute;width:13px;height:13px;border-radius:50%;border:1.5px solid;opacity:.55}
.ro2{position:absolute;width:18px;height:18px;border-radius:50%;border:1px solid;opacity:.28}
#wrap{flex:1;overflow-x:auto;overflow-y:hidden}
#wrap::-webkit-scrollbar{height:4px}
#wrap::-webkit-scrollbar-thumb{background:var(--border);border-radius:3px}
#tip{position:fixed;background:var(--bg2);border:1px solid var(--border);border-radius:8px;
     padding:9px 12px;font-size:10px;pointer-events:none;opacity:0;transition:opacity .1s;
     z-index:999;min-width:160px;box-shadow:0 8px 30px rgba(0,0,0,.7)}
.tt{font-size:11px;font-weight:700;margin-bottom:4px;color:var(--gold)}
.tr{display:flex;justify-content:space-between;gap:10px;margin-bottom:2px}
.tk{color:var(--muted)}
</style></head><body>
<div id="hdr">
  <div class="sym" id="sym-lbl"></div>
  <div class="meta" id="meta-lbl"></div>
</div>
<div id="leg">
  <div class="li"><div class="rings"><div class="ri" style="border-color:var(--bull)"></div></div><span style="color:var(--bull)">L</span>&nbsp;Low</div>
  <div class="li"><div class="rings"><div class="ri" style="border-color:var(--bear)"></div></div><span style="color:var(--bear)">H</span>&nbsp;High</div>
  <div class="li"><div class="rings"><div class="ro" style="border-color:var(--bull)"></div><div class="ri" style="border-color:var(--bull)"></div></div><span style="color:var(--bull)">HL</span>&nbsp;Higher Low</div>
  <div class="li"><div class="rings"><div class="ro" style="border-color:var(--bear)"></div><div class="ri" style="border-color:var(--bear)"></div></div><span style="color:var(--bear)">LH</span>&nbsp;Lower High</div>
  <div class="li"><div class="rings"><div class="ro2" style="border-color:var(--bull)"></div><div class="ro" style="border-color:var(--bull)"></div><div class="ri" style="border-color:var(--bull)"></div></div><span style="color:var(--bull)">LL</span>&nbsp;Lower Low</div>
  <div class="li"><div class="rings"><div class="ro2" style="border-color:var(--bear)"></div><div class="ro" style="border-color:var(--bear)"></div><div class="ri" style="border-color:var(--bear)"></div></div><span style="color:var(--bear)">HH</span>&nbsp;Higher High</div>
  <div style="margin-left:auto;font-size:9px;color:var(--muted)">🟢 خط لو &nbsp;|&nbsp; 🔴 خط های</div>
</div>
<div id="wrap"><svg id="svg"></svg></div>
<div id="tip"></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.8.5/d3.min.js"></script>
<script>
const C     = CANDLES_JSON_PH;
const SYM   = "SYM_PH";
const PER   = "PER_PH";
const PIP_D = PIP_PH;
const PIP   = (SYM.includes("EUR")||SYM.includes("GBP"))?0.0001
             :(SYM.includes("BTC")||SYM.includes("ETH"))?1:0.1;
const MIN_MOVE = PIP_D * PIP;

document.getElementById('sym-lbl').innerHTML =
  SYM+' <span style="font-size:11px;color:var(--muted);font-weight:400">▸ SMC · EODHD</span>';
document.getElementById('meta-lbl').innerHTML =
  '<div>دوره:<span>'+PER+'</span></div>'
  +'<div>کندل:<span>'+C.length+'</span></div>'
  +'<div>فیلتر:<span>'+PIP_D+' pip</span></div>'
  +'<div style="color:var(--bull)">● Bull</div>'
  +'<div style="color:var(--bear)">● Bear</div>';

function detectSwings(candles, minMove){
  const W=3, raw=[];
  for(let i=W;i<candles.length-W;i++){
    const c=candles[i]; let isH=true,isL=true;
    for(let j=i-W;j<=i+W;j++){
      if(j===i) continue;
      if(candles[j].high>=c.high) isH=false;
      if(candles[j].low <=c.low ) isL=false;
    }
    if(isH) raw.push({i,type:'H',price:c.high,candle:c});
    if(isL) raw.push({i,type:'L',price:c.low, candle:c});
  }
  raw.sort((a,b)=>a.i-b.i);
  let lH=null,lL=null; const filt=[];
  for(const s of raw){
    if(s.type==='H'){if(!lH||Math.abs(s.price-lH.price)>=minMove){filt.push(s);lH=s;}}
    else            {if(!lL||Math.abs(s.price-lL.price)>=minMove){filt.push(s);lL=s;}}
  }
  let pH=null,pL=null; const out=[];
  for(const s of filt){
    let lb=s.type;
    if(s.type==='H'){if(pH) lb=s.price>pH.price?'HH':'LH'; pH=s;}
    else            {if(pL) lb=s.price<pL.price?'LL':'HL';  pL=s;}
    out.push({...s,label:lb});
  }
  return out;
}
const SW=detectSwings(C,MIN_MOVE);

(function draw(){
  const wrap=document.getElementById('wrap');
  const H=wrap.clientHeight;
  const M={t:20,r:70,b:28,l:72};
  const CW=12,CG=4;
  const W=C.length*(CW+CG)+M.l+M.r+40;
  const svg=d3.select('#svg').attr('width',W).attr('height',H);
  svg.selectAll('*').remove();

  const defs=svg.append('defs');
  const gf=defs.append('filter').attr('id','glow');
  gf.append('feGaussianBlur').attr('stdDeviation','2.5').attr('result','b');
  const fm=gf.append('feMerge');
  fm.append('feMergeNode').attr('in','b');
  fm.append('feMergeNode').attr('in','SourceGraphic');

  const px=C.flatMap(c=>[c.high,c.low]);
  const yMin=d3.min(px)*0.9993, yMax=d3.max(px)*1.0007;
  const xSc=d3.scaleLinear().domain([0,C.length-1]).range([M.l,W-M.r]);
  const ySc=d3.scaleLinear().domain([yMin,yMax]).range([H-M.b,M.t]);

  // Grid
  ySc.ticks(8).forEach(t=>{
    svg.append('line').attr('x1',M.l).attr('y1',ySc(t))
      .attr('x2',W-M.r).attr('y2',ySc(t))
      .attr('stroke','#1a2d4a').attr('stroke-width',1);
  });

  // Y Axis
  const fmt=SYM.includes("EUR")||SYM.includes("GBP")?d=>d.toFixed(4)
            :SYM.includes("BTC")||SYM.includes("ETH")?d=>d3.format(',.0f')(d)
            :d=>d.toFixed(2);
  svg.append('g').attr('transform',`translate(${M.l},0)`)
    .call(d3.axisLeft(ySc).ticks(8).tickFormat(fmt))
    .call(g=>g.select('.domain').remove())
    .call(g=>g.selectAll('.tick line').remove())
    .call(g=>g.selectAll('.tick text')
      .attr('fill','#3a5070')
      .attr('font-family',"'JetBrains Mono',monospace")
      .attr('font-size',9));

  // X labels (تاریخ)
  const step=Math.max(1,Math.floor(C.length/10));
  C.forEach((c,i)=>{
    if(i%step!==0) return;
    svg.append('text').attr('x',xSc(i)).attr('y',H-6)
      .attr('text-anchor','middle').attr('fill','#2a3f5a')
      .attr('font-size',8).attr('font-family',"'JetBrains Mono',monospace")
      .text(c.datetime.slice(2,10)); // YY-MM-DD
  });

  // کندل‌ها
  C.forEach((c,i)=>{
    const x=xSc(i);
    const bull=c.close>=c.open;
    const col=bull?'#00d4aa':'#ff4560';
    svg.append('line').attr('x1',x).attr('y1',ySc(c.high))
      .attr('x2',x).attr('y2',ySc(c.low))
      .attr('stroke',col).attr('stroke-width',1.2);
    svg.append('rect')
      .attr('x',x-CW/2).attr('y',Math.min(ySc(c.open),ySc(c.close)))
      .attr('width',CW).attr('height',Math.max(1,Math.abs(ySc(c.close)-ySc(c.open))))
      .attr('fill',col).attr('opacity',.88).attr('rx',1.5);
  });

  // خطوط swing
  const highs=SW.filter(s=>['H','HH','LH'].includes(s.label));
  const lows =SW.filter(s=>['L','LL','HL'].includes(s.label));
  const drawLines=(pts,col)=>{
    for(let i=1;i<pts.length;i++){
      svg.append('line')
        .attr('x1',xSc(pts[i-1].i)).attr('y1',ySc(pts[i-1].price))
        .attr('x2',xSc(pts[i].i)  ).attr('y2',ySc(pts[i].price))
        .attr('stroke',col).attr('stroke-width',1.2)
        .attr('stroke-dasharray','5,3').attr('opacity',.6);
    }
  };
  drawLines(lows,'#00d4aa');
  drawLines(highs,'#ff4560');

  // نقاط swing
  const tip=d3.select('#tip');
  const NAMES={H:'High',L:'Low',HH:'Higher High',LL:'Lower Low',LH:'Lower High',HL:'Higher Low'};
  SW.forEach((s,idx)=>{
    const x=xSc(s.i), y=ySc(s.price);
    const isH=['H','HH','LH'].includes(s.label);
    const col=isH?'#ff4560':'#00d4aa';
    const dbl=['HH','LL'].includes(s.label);
    const sng=['H','L'].includes(s.label);
    const num=idx+1;
    const offY=isH?-22:22;
    const g=svg.append('g').style('cursor','pointer');

    if(dbl) g.append('circle').attr('cx',x).attr('cy',y).attr('r',14)
      .attr('fill','none').attr('stroke',col).attr('stroke-width',1.2)
      .attr('opacity',.28).attr('filter','url(#glow)');
    if(!sng) g.append('circle').attr('cx',x).attr('cy',y).attr('r',9)
      .attr('fill','none').attr('stroke',col).attr('stroke-width',1.5).attr('opacity',.6);
    g.append('circle').attr('cx',x).attr('cy',y).attr('r',5)
      .attr('fill',col).attr('filter','url(#glow)');
    g.append('text').attr('x',x+8).attr('y',y+offY)
      .attr('fill',col).attr('font-size',9).attr('font-weight','700')
      .attr('font-family',"'JetBrains Mono',monospace")
      .text(s.label+' #'+num);

    g.on('mousemove',evt=>{
      tip.style('opacity',1)
        .style('left',(evt.clientX+14)+'px')
        .style('top', (evt.clientY-10)+'px')
        .html('<div class="tt">'+s.label+' #'+num+'</div>'
          +'<div class="tr"><span class="tk">نوع</span><span style="color:'+col+'">'+(NAMES[s.label]||s.label)+'</span></div>'
          +'<div class="tr"><span class="tk">قیمت</span><span>'+s.price.toFixed(2)+'</span></div>'
          +'<div class="tr"><span class="tk">تاریخ</span><span>'+s.candle.datetime+'</span></div>'
          +'<div class="tr"><span class="tk">کندل #</span><span>'+(s.i+1)+'</span></div>'
          +'<div class="tr"><span class="tk">O</span><span>'+s.candle.open.toFixed(2)+'</span></div>'
          +'<div class="tr"><span class="tk">H</span><span>'+s.candle.high.toFixed(2)+'</span></div>'
          +'<div class="tr"><span class="tk">L</span><span>'+s.candle.low.toFixed(2)+'</span></div>'
          +'<div class="tr"><span class="tk">C</span><span>'+s.candle.close.toFixed(2)+'</span></div>');
    }).on('mouseleave',()=>tip.style('opacity',0));
  });

  wrap.scrollLeft=W;
})();

window.addEventListener('resize',()=>location.reload());
</script></body></html>"""

        chart_html = chart_html.replace("CANDLES_JSON_PH", cj)
        chart_html = chart_html.replace("SYM_PH",  sym_d)
        chart_html = chart_html.replace("PER_PH",  per_d)
        chart_html = chart_html.replace("PIP_PH",  str(pip_d))

        import streamlit.components.v1 as components
        components.html(chart_html, height=700, scrolling=False)

    else:
        st.info("👈 نماد و دوره را انتخاب کنید سپس **دریافت و رسم** را بزنید.")
