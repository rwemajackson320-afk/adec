import hashlib
import os
import secrets
import sqlite3
from datetime import datetime
import streamlit as st

st.set_page_config(page_title="CampusLedger — RWEMA JACKSON", layout="wide")

DB_PATH = "campusledger.db"
STAFF_ROLES = {"Directeur", "Prefet", "Animateur", "Animatrice"}

RWANDA_LOCATIONS = {
    "Gasabo": {
        "Kimironko": ["GS Kimironko I", "GS Kimironko II", "Lycee de Kigali Annex"],
        "Remera": ["GS Remera Protestant", "GS Kisimenti", "APADE"],
        "Kinyinya": ["GS Kagugu", "GS Kinyinya", "EFOTEC Kinyinya"],
    },
    "Kicukiro": {
        "Kagarama": ["GS Kagarama", "IPRC Kigali Technical School", "Ecole Belge"],
        "Gahanga": ["GS Gahanga I", "GS Murinja", "Nyanza TSS"],
        "Kanombe": ["GS Kanombe", "FAWE Girls School", "Lycee Notre Dame"],
    },
    "Nyarugenge": {
        "Nyamirambo": ["GS Camp Kigali", "College Saint Andre", "GS Mumena"],
        "Muhima": ["GS Muhima", "APACOPE", "Lycee de Kigali"],
        "Kigali": ["GS Kigali", "GS Rwezamenyo", "College Islamique"],
    },
    "Huye": {
        "Ngoma": ["GS Butare", "College du Christ-Roi", "GS Shyanda"],
        "Tumba": ["GS Tumba", "IPRC Huye School", "GS Matyazo"],
    },
    "Muhanga": {
        "Nyamabuye": ["College Saint Joseph Kabgayi", "GS Muhanga", "Ecole des Sciences Byimana"],
        "Shyogwe": ["GS Shyogwe", "GS Nyabisindu", "Lycee de Muhanga"],
    },
    "Rubavu": {
        "Gisenyi": ["College Inyemeramihigo", "GS Gisenyi", "Ecole des Sciences Gisenyi"],
        "Rubavu": ["GS Rubavu", "GS Nyamyumba", "GS Rugerero"],
    },
    "Musanze": {
        "Muhoza": ["College Alfajiri", "GS Muhoza", "Sonrise High School"],
        "Cyuve": ["GS Cyuve", "GS Rwebeya", "INEZ Technical School"],
    },
    "Rwamagana": {
        "Kigabiro": ["GS Rwamagana", "Lycee de Rwamagana", "GS Muhazi"],
        "Muhazi": ["GS Nyagasambu", "GS Gishari", "St Aloys Rwamagana"],
    },
}


def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def hash_password(password: str, salt: str | None = None) -> str:
    salt_val = salt or secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 100_000).hex()
    return f"{salt_val}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_val, digest = stored.split("$", 1)
    except ValueError:
        return False
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 100_000).hex() == digest


def send_sms(phone: str, message: str) -> str:
    provider_ready = os.getenv("SMS_PROVIDER_READY", "0") == "1"
    if provider_ready:
        return "SENT_SMS"
    return "QUEUED_SMS"


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            username TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL,
            email TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            district TEXT,
            sector TEXT,
            school_name TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS referral_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            role TEXT NOT NULL,
            school_name TEXT,
            is_used INTEGER NOT NULL DEFAULT 0,
            used_by_username TEXT,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS classes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_code TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            gender TEXT NOT NULL,
            class_name TEXT NOT NULL,
            parent_name TEXT NOT NULL,
            parent_phone TEXT NOT NULL,
            conduct_score INTEGER NOT NULL DEFAULT 40
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS deductions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            points_deducted INTEGER NOT NULL,
            remaining_score INTEGER NOT NULL,
            reason TEXT NOT NULL,
            staff_role TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (student_id) REFERENCES students(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS sms_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recipient_phone TEXT NOT NULL,
            message TEXT NOT NULL,
            status TEXT NOT NULL,
            category TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            target_scope TEXT NOT NULL,
            class_name TEXT,
            recipients_count INTEGER NOT NULL DEFAULT 0,
            created_by TEXT NOT NULL DEFAULT 'Directeur',
            created_at TEXT NOT NULL
        )
    """)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    if cur.execute("SELECT COUNT(*) as cnt FROM users WHERE role = 'Directeur'").fetchone()["cnt"] == 0:
        cur.execute("""
            INSERT OR IGNORE INTO users
            (full_name, username, phone, email, password_hash, role, district, sector, school_name, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, 'Directeur', ?, ?, ?, 1, ?)
        """, (
            "RWEMA JACKSON",
            "directeur",
            "+250788000000",
            "rwemajackson@campusledger.rw",
            hash_password("password123"),
            "Gasabo",
            "Kimironko",
            "GS Kimironko I",
            now_str,
        ))

    if cur.execute("SELECT COUNT(*) as cnt FROM referral_codes").fetchone()["cnt"] == 0:
        for code, role, school in [
            ("CL-PREFET-2026", "Prefet", "GS Kimironko I"),
            ("CL-ANIM-M-2026", "Animateur", "GS Kimironko I"),
            ("CL-ANIM-F-2026", "Animatrice", "GS Kimironko I"),
        ]:
            cur.execute("""
                INSERT OR IGNORE INTO referral_codes (code, role, school_name, is_used, created_at)
                VALUES (?, ?, ?, 0, ?)
            """, (code, role, school, now_str))

    if cur.execute("SELECT COUNT(*) as cnt FROM classes").fetchone()["cnt"] == 0:
        for cls in ["S1 A", "S2 B", "S3 C"]:
            cur.execute("INSERT OR IGNORE INTO classes (name) VALUES (?)", (cls,))

    if cur.execute("SELECT COUNT(*) as cnt FROM students").fetchone()["cnt"] == 0:
        for s in [
            ("CL-2026-001", "Uwimana Kevin", "M", "S1 A", "Mukamana Alice", "+250788111222", 40),
            ("CL-2026-002", "Niyonsenga Diane", "F", "S2 B", "Habimana Jean", "+250788333444", 35),
            ("CL-2026-003", "Mugisha Eric", "M", "S3 C", "Uwase Grace", "+250788555666", 40),
        ]:
            cur.execute("""
                INSERT OR IGNORE INTO students
                (student_code, full_name, gender, class_name, parent_name, parent_phone, conduct_score)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, s)

    conn.commit()
    conn.close()


init_db()

if "user" not in st.session_state:
    st.session_state.user = None

st.title("CampusLedger — RWEMA JACKSON (40/40)")

if not st.session_state.user:
    tab_login, tab_master, tab_staff = st.tabs([
        "Kwinjira / Login (Master & Staff)",
        "Kwiyandikisha kwa Master (Ikigo)",
        "Kwiyandikisha kw'Abakozi (Referral Code)",
    ])

    with tab_login:
        with st.form("login_form"):
            u_name = st.text_input("Username", placeholder="directeur")
            u_phone = st.text_input("Nimero ya Telefone", placeholder="+250788000000")
            u_email = st.text_input("Email", placeholder="rwemajackson@campusledger.rw")
            u_pass = st.text_input("Password", type="password", placeholder="password123")
            submitted = st.form_submit_button("Injira (Login)")
            if submitted:
                conn = get_db()
                row = conn.execute(
                    "SELECT * FROM users WHERE LOWER(username) = ?",
                    (u_name.strip().lower(),),
                ).fetchone()
                conn.close()
                if (
                    not row
                    or not verify_password(u_pass, row["password_hash"])
                    or row["phone"].strip() != u_phone.strip()
                    or row["email"].strip().lower() != u_email.strip().lower()
                ):
                    st.error("Amakuru yo kwinjira (username, telefone, email cyangwa password) si yo.")
                else:
                    st.session_state.user = dict(row)
                    st.rerun()

        st.info("Demo Master: **directeur** | **+250788000000** | **rwemajackson@campusledger.rw** | **password123**")

    with tab_master:
        with st.form("master_reg_form"):
            m_name = st.text_input("Amazina yombi", placeholder="RWEMA JACKSON")
            m_user = st.text_input("Username", placeholder="rwema_master")
            m_phone = st.text_input("Nimero ya Telefone", placeholder="+250788123456")
            m_email = st.text_input("Email", placeholder="rwema@school.rw")
            m_pass = st.text_input("Password", type="password")

            district = st.selectbox("Akarere", list(RWANDA_LOCATIONS.keys()))
            sectors = list(RWANDA_LOCATIONS[district].keys())
            sector = st.selectbox("Umurenge", sectors)
            schools = RWANDA_LOCATIONS[district][sector]
            school = st.selectbox("Ikigo", schools)

            m_sub = st.form_submit_button("Iyandikishe nka Master")
            if m_sub:
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
                conn = get_db()
                try:
                    conn.execute("""
                        INSERT INTO users
                        (full_name, username, phone, email, password_hash, role, district, sector, school_name, is_active, created_at)
                        VALUES (?, ?, ?, ?, ?, 'Directeur', ?, ?, ?, 1, ?)
                    """, (
                        m_name.strip(),
                        m_user.strip().lower(),
                        m_phone.strip(),
                        m_email.strip().lower(),
                        hash_password(m_pass),
                        district,
                        sector,
                        school,
                        now_str,
                    ))
                    conn.commit()
                    user_row = conn.execute(
                        "SELECT * FROM users WHERE LOWER(username) = ?",
                        (m_user.strip().lower(),),
                    ).fetchone()
                    st.session_state.user = dict(user_row)
                    conn.close()
                    st.rerun()
                except sqlite3.IntegrityError:
                    conn.close()
                    st.error("Ubu username busanzwe bufashwe.")

    with tab_staff:
        with st.form("staff_reg_form"):
            s_name = st.text_input("Amazina yombi", placeholder="Mukiza Jean")
            s_user = st.text_input("Username", placeholder="prefet_jean")
            s_phone = st.text_input("Nimero ya Telefone", placeholder="+250788654321")
            s_email = st.text_input("Email", placeholder="prefet@school.rw")
            s_pass = st.text_input("Password", type="password")
            s_code = st.text_input("Referral Code (ivuye kwa Master)", placeholder="CL-PREFET-2026")
            s_sub = st.form_submit_button("Iyandikishe nk'Umukozi")
            if s_sub:
                code_clean = s_code.strip().upper()
                conn = get_db()
                ref = conn.execute("SELECT * FROM referral_codes WHERE code = ?", (code_clean,)).fetchone()
                if not ref:
                    conn.close()
                    st.error("Referral code ntabwo izwi.")
                elif ref["is_used"]:
                    conn.close()
                    st.error("Iyi referral code yaramaze gukoreshwa.")
                else:
                    try:
                        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
                        conn.execute("""
                            INSERT INTO users
                            (full_name, username, phone, email, password_hash, role, school_name, is_active, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                        """, (
                            s_name.strip(),
                            s_user.strip().lower(),
                            s_phone.strip(),
                            s_email.strip().lower(),
                            hash_password(s_pass),
                            ref["role"],
                            ref["school_name"],
                            now_str,
                        ))
                        conn.execute(
                            "UPDATE referral_codes SET is_used = 1, used_by_username = ? WHERE id = ?",
                            (s_user.strip().lower(), ref["id"]),
                        )
                        conn.commit()
                        user_row = conn.execute(
                            "SELECT * FROM users WHERE LOWER(username) = ?",
                            (s_user.strip().lower(),),
                        ).fetchone()
                        st.session_state.user = dict(user_row)
                        conn.close()
                        st.rerun()
                    except sqlite3.IntegrityError:
                        conn.close()
                        st.error("Ubu username busanzwe bufashwe.")

        st.caption("Demo codes: **CL-PREFET-2026**, **CL-ANIM-M-2026**, **CL-ANIM-F-2026**")

else:
    user = st.session_state.user
    col_info, col_out = st.columns([5, 1])
    with col_info:
        school_txt = f" — {user['school_name']}" if user.get("school_name") else ""
        st.success(f"Mwinjiye nka: **{user['full_name']}** ({user['role']}){school_txt}")
    with col_out:
        if st.button("Logout"):
            st.session_state.user = None
            st.rerun()

    conn = get_db()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Abanyeshuri", conn.execute("SELECT COUNT(*) as c FROM students").fetchone()["c"])
    c2.metric("Amaklasi", conn.execute("SELECT COUNT(*) as c FROM classes").fetchone()["c"])
    c3.metric("Amanota Yakuweho", conn.execute("SELECT COUNT(*) as c FROM deductions").fetchone()["c"])
    c4.metric("SMS Zoherejwe", conn.execute("SELECT COUNT(*) as c FROM sms_logs").fetchone()["c"])

    classes_rows = conn.execute("SELECT name FROM classes ORDER BY name").fetchall()
    class_names = [r["name"] for r in classes_rows]

    students_rows = conn.execute("SELECT * FROM students ORDER BY id DESC").fetchall()
    students_list = [dict(r) for r in students_rows]

    st.subheader("Urutonde rw'Abanyeshuri n'Amanota ya Conduite (40/40)")
    filter_cls = st.selectbox("Shungura ku klase", ["ALL"] + class_names)
    search_txt = st.text_input("Shakisha izina cyangwa kode")

    filtered = []
    for s in students_list:
        if filter_cls != "ALL" and s["class_name"] != filter_cls:
            continue
        if search_txt.strip():
            q = search_txt.strip().lower()
            if q not in s["full_name"].lower() and q not in s["student_code"].lower():
                continue
        filtered.append(s)

    st.dataframe(filtered, use_container_width=True)

    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("Kuramo Amanota ya Conduite (40/40)")
        if students_list:
            with st.form("deduct_form"):
                stu_options = {f"{s['full_name']} — {s['class_name']} ({s['conduct_score']}/40)": s["id"] for s in students_list}
                selected_label = st.selectbox("Umunyeshuri", list(stu_options.keys()))
                pts = st.number_input("Amanota akurwaho", min_value=1, max_value=40, value=5)
                reason = st.text_input("Impamvu (itegetswe)", placeholder="Urugero: Yakererewe ku ishuri")
                if st.form_submit_button("Bika Igihano & Yohereze SMS"):
                    if not reason.strip():
                        st.error("Andika impamvu y'igihano.")
                    else:
                        sid = stu_options[selected_label]
                        stu = conn.execute("SELECT * FROM students WHERE id = ?", (sid,)).fetchone()
                        cur_score = stu["conduct_score"]
                        new_score = max(0, min(40, cur_score - int(pts)))
                        actual_ded = cur_score - new_score
                        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

                        conn.execute("UPDATE students SET conduct_score = ? WHERE id = ?", (new_score, sid))
                        conn.execute("""
                            INSERT INTO deductions
                            (student_id, points_deducted, remaining_score, reason, staff_role, created_at)
                            VALUES (?, ?, ?, ?, ?, ?)
                        """, (sid, actual_ded, new_score, reason.strip(), user["role"], now_str))

                        sms_msg = (
                            f"CampusLedger: {stu['full_name']} ({stu['class_name']}) yakuweho amanota {actual_ded}. "
                            f"Asigaranye {new_score}/40. Impamvu: {reason.strip()}."
                        )
                        sms_st = send_sms(stu["parent_phone"], sms_msg)
                        conn.execute("""
                            INSERT INTO sms_logs (recipient_phone, message, status, category, created_at)
                            VALUES (?, ?, ?, 'DISCIPLINE', ?)
                        """, (stu["parent_phone"], sms_msg, sms_st, now_str))
                        conn.commit()
                        st.success(f"Yakuweho amanota {actual_ded}. Asigaranye {new_score}/40 ({sms_st}).")
                        st.rerun()

    with col_right:
        if user["role"] in {"Prefet", "Directeur"}:
            st.subheader("Amaklasi n'Abanyeshuri (Prefet)")
            with st.form("add_class_form"):
                new_cls = st.text_input("Klase nshya", placeholder="S4 MCB")
                if st.form_submit_button("Ongeraho Klase"):
                    if new_cls.strip():
                        try:
                            conn.execute("INSERT INTO classes (name) VALUES (?)", (new_cls.strip().upper(),))
                            conn.commit()
                            st.success("Klase yongeweho.")
                            st.rerun()
                        except sqlite3.IntegrityError:
                            st.error("Iri klase risanzwe rihari.")

            with st.form("add_student_form"):
                st_code = st.text_input("Kode y'umunyeshuri", placeholder="CL-2026-004")
                st_name = st.text_input("Amazina y'umunyeshuri", placeholder="Irakoze Patrick")
                st_gen = st.selectbox("Igitsina", ["M", "F"])
                st_cls = st.selectbox("Klase", class_names if class_names else ["S1 A"])
                p_name = st.text_input("Izina ry'umubyeyi", placeholder="Kamanzi Paul")
                p_phone = st.text_input("Telefone y'umubyeyi (SMS)", placeholder="+250788777888")
                if st.form_submit_button("Andika Umunyeshuri (40/40)"):
                    try:
                        conn.execute("""
                            INSERT INTO students
                            (student_code, full_name, gender, class_name, parent_name, parent_phone, conduct_score)
                            VALUES (?, ?, ?, ?, ?, ?, 40)
                        """, (
                            st_code.strip(),
                            st_name.strip(),
                            st_gen,
                            st_cls,
                            p_name.strip(),
                            p_phone.strip(),
                        ))
                        conn.commit()
                        st.success("Umunyeshuri yanditswe afite 40/40.")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error("Kode y'umunyeshuri isanzwe ikoreshwa.")

    if user["role"] == "Directeur":
        st.divider()
        d1, d2 = st.columns(2)

        with d1:
            st.subheader("Referral Codes z'Abakozi (Directeur)")
            with st.form("ref_form"):
                r_role = st.selectbox("Urwego", ["Prefet", "Animateur", "Animatrice"])
                r_custom = st.text_input("Code wihitiyemo (optional)", placeholder="CL-PREFET-2027")
                if st.form_submit_button("Kora Referral Code"):
                    code_val = r_custom.strip().upper() if r_custom.strip() else f"CL-{r_role[:4].upper()}-{secrets.token_hex(2).upper()}"
                    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
                    try:
                        conn.execute("""
                            INSERT INTO referral_codes (code, role, school_name, is_used, created_at)
                            VALUES (?, ?, ?, 0, ?)
                        """, (code_val, r_role, user.get("school_name") or "Ikigo", now_str))
                        conn.commit()
                        st.success(f"Code {code_val} yakozwe.")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error("Iyo code isanzwe ihari.")

            refs = [dict(r) for r in conn.execute("SELECT * FROM referral_codes ORDER BY id DESC").fetchall()]
            st.dataframe(refs, use_container_width=True)

        with d2:
            st.subheader("Amatangazo y'Ishuri (SMS)")
            with st.form("ann_form"):
                a_title = st.text_input("Umutwe w'itangazo", placeholder="Inama y'ababyeyi")
                a_scope = st.selectbox("Abo rigenewe", ["ALL_PARENTS", "CLASS"])
                a_cls = st.selectbox("Klase", class_names if class_names else ["S1 A"])
                a_body = st.text_area("Ubutumwa bw'itangazo")
                if st.form_submit_button("Ohereza Itangazo kuri SMS"):
                    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
                    if a_scope == "CLASS":
                        phones = [
                            r["parent_phone"]
                            for r in conn.execute(
                                "SELECT DISTINCT parent_phone FROM students WHERE class_name = ? AND parent_phone != ''",
                                (a_cls,),
                            ).fetchall()
                        ]
                        target_c = a_cls
                    else:
                        phones = [
                            r["parent_phone"]
                            for r in conn.execute(
                                "SELECT DISTINCT parent_phone FROM students WHERE parent_phone != ''"
                            ).fetchall()
                        ]
                        target_c = None

                    sms_txt = f"CampusLedger ({a_title.strip()}): {a_body.strip()}"
                    for ph in phones:
                        st_sms = send_sms(ph, sms_txt)
                        conn.execute("""
                            INSERT INTO sms_logs (recipient_phone, message, status, category, created_at)
                            VALUES (?, ?, ?, 'ANNOUNCEMENT', ?)
                        """, (ph, sms_txt, st_sms, now_str))

                    conn.execute("""
                        INSERT INTO announcements
                        (title, body, target_scope, class_name, recipients_count, created_by, created_at)
                        VALUES (?, ?, ?, ?, ?, 'Directeur', ?)
                    """, (a_title.strip(), a_body.strip(), a_scope, target_c, len(phones), now_str))
                    conn.commit()
                    st.success(f"Itangazo ryoherejwe ku mirongo {len(phones)}.")
                    st.rerun()

    st.divider()
    st.subheader("SMS Logs / Outbox")
    logs = [dict(r) for r in conn.execute("SELECT * FROM sms_logs ORDER BY id DESC LIMIT 30").fetchall()]
    st.dataframe(logs, use_container_width=True)
    conn.close()