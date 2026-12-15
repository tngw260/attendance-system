"""
ระบบตารางสอน (ฝ่ายวิชาการ)

โครงข้อมูล
  tt_terms     ภาคเรียน เช่น '1/2569' + ค่าคาบเวลา/ผู้ลงนาม (config JSON)
  tt_teachers  ครูผู้สอน (ผูกกับบัญชีผู้ใช้ได้ → ครูเปิดดูตารางตัวเอง)
  tt_lessons   ภาระงานสอน 1 รายการ = วิชา/กิจกรรม + ครู + ชั้น (+ สาย/กลุ่ม) + คาบต่อสัปดาห์
  tt_slots     ช่องในตาราง (วัน 1-5, คาบ 1-7) ที่วางรายการนั้นไว้
  tt_absences  ครูไม่มา (ลา / ไปราชการ / ย้ายออก) ช่วงวันที่ + คาบ (ว่าง = ทั้งวัน)
               ครูฝากสอนเองได้ (created_by = ผู้บันทึก) เฉพาะของตัวเอง สาเหตุ ลาป่วย / ลากิจ / ไปราชการ
  tt_subs      การจัดครูสอนแทน รายวัน-คาบ-รายการ (เก็บรหัสวิชา/ชั้นไว้ด้วย ประวัติไม่หายเมื่อแก้ตาราง)
               status pending = ครูกดรับสอนแทนเอง รอผู้จัดสอนแทนอนุมัติ · approved = จัด/อนุมัติแล้ว
               kind swap = แลกคาบ (แบบฟอร์มหน้า 2): ครูที่ไม่มา (absent_id) ขอให้ครู B (sub_id) สอนคาบนี้ แล้วไปสอนคาบ
               swap_date/swap_period/swap_lesson_id ของ B คืน · status offer = รอ B ยืนยัน → pending → approved
               ไม่นับเป็นสถิติสอนแทน (ได้คืนแล้ว)
  tt_editors   ผู้ช่วยจัดตาราง (เช่น ฝ่ายวิชาการ) — ไม่ต้องเป็นแอดมินทั้งระบบ
  tt_sub_editors ผู้จัดสอนแทน — บันทึกครูไม่มาแทนคนอื่น จัด/อนุมัติครูสอนแทน แต่แก้ตารางสอนไม่ได้
  tt_signatures ภาพลายเซ็นผู้ลงนามท้ายตาราง (หัวหน้าวิชาการ / รอง ผอ. / ผอ.) เก็บในฐานข้อมูล ไม่อยู่ใน public/
               ครูที่ล็อกอินเปิดได้เฉพาะเมื่อเทอมนั้นเผยแพร่และเปิด "ใส่ลายเซ็น" (config.sign_show) ของคนนั้น

สิทธิ์: แอดมิน + ผู้ช่วยจัดตาราง แก้ตาราง/สอนแทน/เผยแพร่ได้ · ลบภาคเรียน นำเข้า ผูกบัญชี ตั้งผู้ช่วย = แอดมินเท่านั้น
       ผู้จัดสอนแทน = เฉพาะงานสอนแทน (can_manage_subs) · ครูทุกคนดูได้ ฝากสอนของตัวเอง และกดรับสอนแทนได้
"""
import datetime
import json
import os
import re

SEED_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'seed')

SCHEMA = """
CREATE TABLE IF NOT EXISTS tt_terms (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    config      TEXT,
    published   INTEGER DEFAULT 0,
    note        TEXT,
    created_at  TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS tt_teachers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    constraints TEXT,
    sort_order  INTEGER DEFAULT 0,
    active      INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS tt_subjects (
    code        TEXT PRIMARY KEY,
    name        TEXT,
    area        TEXT
);
CREATE TABLE IF NOT EXISTS tt_lessons (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    term_id     INTEGER NOT NULL REFERENCES tt_terms(id) ON DELETE CASCADE,
    code        TEXT DEFAULT '',
    title       TEXT DEFAULT '',
    kind        TEXT DEFAULT 'subject',
    classes     TEXT NOT NULL DEFAULT '[]',
    track       TEXT DEFAULT '',
    teacher_ids TEXT NOT NULL DEFAULT '[]',
    per_week    INTEGER NOT NULL DEFAULT 1,
    options     TEXT,
    note        TEXT
);
CREATE TABLE IF NOT EXISTS tt_slots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    lesson_id   INTEGER NOT NULL REFERENCES tt_lessons(id) ON DELETE CASCADE,
    day         INTEGER NOT NULL,
    period      INTEGER NOT NULL,
    locked      INTEGER DEFAULT 0,
    UNIQUE(lesson_id, day, period)
);
CREATE INDEX IF NOT EXISTS idx_ttlesson_term ON tt_lessons(term_id);
CREATE INDEX IF NOT EXISTS idx_ttslot_lesson ON tt_slots(lesson_id);
CREATE TABLE IF NOT EXISTS tt_absences (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    teacher_id  INTEGER NOT NULL REFERENCES tt_teachers(id) ON DELETE CASCADE,
    date_from   TEXT NOT NULL,
    date_to     TEXT NOT NULL,
    periods     TEXT,
    reason      TEXT DEFAULT '',
    note        TEXT DEFAULT '',
    created_at  TEXT DEFAULT (datetime('now','localtime')),
    created_by  INTEGER
);
CREATE TABLE IF NOT EXISTS tt_subs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    date        TEXT NOT NULL,
    period      INTEGER NOT NULL,
    lesson_id   INTEGER NOT NULL,
    absent_id   INTEGER NOT NULL,
    sub_id      INTEGER,
    subject     TEXT DEFAULT '',
    class_label TEXT DEFAULT '',
    note        TEXT DEFAULT '',
    updated_at  TEXT DEFAULT (datetime('now','localtime')),
    status      TEXT DEFAULT 'approved',
    approved_by TEXT DEFAULT '',
    requested_at TEXT,
    kind        TEXT DEFAULT 'sub',
    swap_date   TEXT,
    swap_period INTEGER,
    swap_lesson_id INTEGER,
    swap_subject TEXT DEFAULT '',
    swap_class_label TEXT DEFAULT '',
    UNIQUE(date, period, lesson_id)
);
CREATE TABLE IF NOT EXISTS tt_editors (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    added_at    TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS tt_sub_editors (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    added_at    TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS tt_signatures (
    role        TEXT PRIMARY KEY,
    mime        TEXT NOT NULL,
    data        BLOB NOT NULL,
    updated_at  TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_ttabs_to ON tt_absences(date_to);
CREATE INDEX IF NOT EXISTS idx_ttsub_date ON tt_subs(date);
"""

DATE_RE = re.compile(r'\d{4}-\d{2}-\d{2}$')
SELF_REASONS = ('ลาป่วย', 'ลากิจ', 'ไปราชการ')        # สาเหตุที่ครูเลือกได้เมื่อฝากสอนเอง
SELF_MAX_DAYS = 31                                   # ครูฝากสอนเองได้ครั้งละไม่เกิน 31 วัน
SIGN_ROLES = ('academic', 'deputy', 'director')      # ท้ายตาราง ซ้าย → ขวา
SIGN_MAX = 1024 * 1024                               # ภาพลายเซ็นไม่เกิน 1 MB
SIGN_ADJ_X, SIGN_ADJ_Y = 100, 40                     # เลื่อนลายเซ็นได้ ซ้าย-ขวา ±100pt ขึ้น-ลง ±40pt (ขนาด 50–200%)
OPEN_END = '9999-12-31'          # ไม่มา "ยังไม่มีกำหนด" (เช่น ย้ายออก รอครูใหม่)


def squeeze(s, n):
    return re.sub(r'\s+', ' ', str(s or '')).strip()[:n]


def term_dates(name, settings):
    """ช่วงวันที่ของภาคเรียน "1/2569" จากหน้าตั้งค่า (sem1_start … sem2_end รูปแบบ MM-DD เหมือน semester_range ใน app.py)
    → ('2026-05-16', '2026-10-15') · ชื่อไม่ตรงรูปแบบ = ('', '')"""
    m = re.fullmatch(r'([12])/(25\d\d)', name or '')
    if not m:
        return '', ''
    sem, year = int(m.group(1)), int(m.group(2)) - 543
    try:
        sm, sd = map(int, (settings.get(f'sem{sem}_start') or ('05-16' if sem == 1 else '11-01')).split('-'))
        em, ed = map(int, (settings.get(f'sem{sem}_end') or ('10-15' if sem == 1 else '03-31')).split('-'))
        start = datetime.date(year, sm, sd)
        end = datetime.date(year if em >= sm else year + 1, em, ed)     # เทอม 2 ข้ามปี
    except (ValueError, TypeError):
        return '', ''
    return start.isoformat(), end.isoformat()


def term_for_date(con, date, settings):
    """ภาคเรียนที่ใช้สอนในวันนั้น (เผยแพร่แล้วก่อน) — None = ปิดภาคเรียน"""
    for r in con.execute('SELECT * FROM tt_terms ORDER BY published DESC, id DESC').fetchall():
        f, t = term_dates(r['name'], settings)
        if f and f <= date <= t:
            return r
    return None


def tt_day(con, date):
    """วันของตารางสอนที่ใช้ในวันที่นี้ 1=จันทร์ … 5=ศุกร์ (6–7 = เสาร์-อาทิตย์ ไม่มีเรียน)
    วันสอนชดเชย (holidays.type='makeup') ใช้ตารางของวันที่ตั้งไว้ใน holidays.weekday เช่น เสาร์ 28 พ.ย. 69 ใช้ตารางวันจันทร์"""
    r = con.execute("SELECT weekday FROM holidays WHERE date=? AND type='makeup'", (date,)).fetchone()
    return r['weekday'] if r and r['weekday'] else datetime.date.fromisoformat(date).isoweekday()


def makeup_days(con):
    """วันสอนชดเชยทั้งหมด [{date, weekday, name}] — ส่งให้หน้าเว็บใช้คู่กับ ttDayOf() ใน tt-subs.js"""
    return [dict(r) for r in con.execute(
        "SELECT date, weekday, name FROM holidays WHERE type='makeup' AND weekday BETWEEN 1 AND 5 ORDER BY date")]


def next_school_day(date, con=None):
    """วันเรียนถัดไป (ข้ามเสาร์-อาทิตย์ · ถ้าส่ง con มา วันสอนชดเชยนับเป็นวันเรียน)"""
    d = datetime.date.fromisoformat(date) + datetime.timedelta(days=1)
    while (tt_day(con, d.isoformat()) if con is not None else d.isoweekday()) > 5:
        d += datetime.timedelta(days=1)
    return d.isoformat()


def day_summary(con, date, settings):
    """ครูไม่มา + คาบที่ต้องมีครูแทน + ผลการจัด ของวันหนึ่ง — ใช้ในหน้าแรก (แอดมิน) และหน้า ผอ.
    กติกาเดียวกับ needsOn() ใน public/js/tt-subs.js (ข้ามวันหยุด / ไม่มีนักเรียน / มีครูร่วมสอนอยู่)"""
    names = {r['id']: r['name'] for r in con.execute('SELECT id, name FROM tt_teachers')}
    absences = [dict(teacher_id=r['teacher_id'], name=names.get(r['teacher_id'], ''), reason=r['reason'],
                     periods=jl(r['periods'], []), note=r['note'], date_from=r['date_from'], date_to=r['date_to'])
                for r in con.execute('SELECT * FROM tt_absences WHERE date_from<=? AND date_to>=? ORDER BY id', (date, date))]
    hol = con.execute('SELECT name, type FROM holidays WHERE date=?', (date,)).fetchone()
    term = term_for_date(con, date, settings)
    out = dict(date=date, term=dict(id=term['id'], name=term['name']) if term else None,
               holiday=dict(hol) if hol else None, absences=absences, needs=[])
    wd = tt_day(con, date)
    if not term or wd > 5 or (hol and hol['type'] == 'holiday') or not absences:
        return out
    cfg = jl(term['config'], {})
    times = {p['no']: p for p in cfg.get('periods', [])}
    one_room = all(c.endswith('/1') for c in cfg.get('classes', []))
    subs = {(s['period'], s['lesson_id']): s for s in con.execute('SELECT * FROM tt_subs WHERE date=?', (date,))}
    # คาบที่ครูอีกคนมาสอนคืนจากการแลกคาบ (เช่น ครู B ไม่มาวันนั้น แต่ครู A สอนคาบนี้คืนให้อยู่แล้ว)
    backs = {(r['swap_period'], r['swap_lesson_id']): r for r in con.execute(
        "SELECT * FROM tt_subs WHERE kind='swap' AND swap_date=? AND status<>'offer'", (date,))}

    def away(tid, p):
        return any(a['teacher_id'] == tid and (not a['periods'] or p in a['periods']) for a in absences)

    for l in con.execute("""SELECT l.*, s.period FROM tt_lessons l JOIN tt_slots s ON s.lesson_id=l.id
                            WHERE l.term_id=? AND s.day=? ORDER BY s.period, l.id""",
                         (term['id'], wd)).fetchall():
        tids, classes, p = jl(l['teacher_ids'], []), jl(l['classes'], []), l['period']
        gone = [t for t in tids if away(t, p)]
        if not gone or not classes or len(gone) < len(tids):
            continue
        s = subs.get((p, l['id']))
        bk = backs.get((p, l['id'])) if not s else None
        pending = bool(s and s['status'] in ('pending', 'offer')) or bool(bk and bk['status'] == 'pending')
        who = s['sub_id'] if s else bk['absent_id'] if bk else None
        out['needs'].append(dict(
            period=p, time=f"{times[p]['start']}-{times[p]['end']}" if p in times else '', lesson_id=l['id'],
            subject=l['code'] or l['title'],
            class_label=(s['class_label'] if s and s['class_label'] else
                         ', '.join('ม.' + (c.split('/')[0] if one_room else c) for c in classes)),
            absent=[names.get(t, '') for t in gone], absent_ids=gone, decided=bool(s or bk) and not pending,
            status='' if not (s or bk) else 'pending' if pending else 'approved',     # '' = ยังไม่มีใครรับ (ครูกดรับได้)
            swap=bool(s and s['kind'] == 'swap') or bool(bk),
            sub=names.get(who, '') if who else '', note=s['note'] if s else 'แลกคาบ (สอนคืน)' if bk else ''))
    return out

# ชื่อกลุ่มสาระจากอักษรนำรหัสวิชา
AREAS = {
    'ท': 'ภาษาไทย', 'ค': 'คณิตศาสตร์', 'ว': 'วิทยาศาสตร์และเทคโนโลยี',
    'ส': 'สังคมศึกษาฯ', 'พ': 'สุขศึกษาและพลศึกษา', 'ศ': 'ศิลปะ',
    'ง': 'การงานอาชีพ', 'อ': 'ภาษาอังกฤษ', 'จ': 'ภาษาจีน', 'I': 'IS',
}
PREFIXES = ('นางสาว', 'นาง', 'นาย', 'ว่าที่ร้อยตรีหญิง', 'ว่าที่ร้อยตรี', 'ว่าที่ ร.ต.', 'ครู')


def kru(n):
    """ "ครู" + ชื่อ — ยกเว้นชื่อที่มีตำแหน่งนำหน้าแล้ว เช่น รองภัคกัญญา (รอง ผอ.) ไม่เป็น ครูรองภัคกัญญา"""
    n = '' if n is None else str(n)
    return n if re.match(r'\s*(รอง|ผอ\.|ผู้อำนวยการ)', n) else 'ครู' + n


def bare_name(n):
    """ตัดคำนำหน้าและช่องว่างซ้ำ เพื่อจับคู่ชื่อครูกับบัญชีผู้ใช้"""
    n = re.sub(r'\s+', ' ', (n or '')).strip()
    changed = True
    while changed:
        changed = False
        for p in PREFIXES:
            if n.startswith(p):
                n = n[len(p):].strip()
                changed = True
    return n


def jl(s, default):
    try:
        return json.loads(s) if s else default
    except (TypeError, ValueError):
        return default


def term_payload(con, term_id):
    term = con.execute('SELECT * FROM tt_terms WHERE id=?', (term_id,)).fetchone()
    if not term:
        return None
    lessons = []
    for l in con.execute('SELECT * FROM tt_lessons WHERE term_id=? ORDER BY id', (term_id,)).fetchall():
        d = dict(l)
        d['classes'] = jl(d['classes'], [])
        d['teacher_ids'] = jl(d['teacher_ids'], [])
        d['options'] = jl(d['options'], {})
        d['slots'] = [[s['day'], s['period'], s['locked']] for s in con.execute(
            'SELECT day, period, locked FROM tt_slots WHERE lesson_id=? ORDER BY day, period', (l['id'],))]
        lessons.append(d)
    used = {tid for l in lessons for tid in l['teacher_ids']}
    teachers = [dict(t, constraints=jl(t['constraints'], {})) for t in con.execute(
        'SELECT * FROM tt_teachers ORDER BY sort_order, id').fetchall() if t['id'] in used or t['active']]
    subjects = {s['code']: dict(s) for s in con.execute('SELECT * FROM tt_subjects').fetchall()}
    return dict(term=dict(term, config=jl(term['config'], {})), lessons=lessons,
                teachers=teachers, subjects=subjects, makeup=makeup_days(con))


def infer_options(slots, lunch_after=4):
    """เดาเงื่อนไขจากตารางที่วางไว้: มีคาบติดกันในวันเดียว (ไม่ข้ามพักกลางวัน) → วิชานี้เรียนเป็นคาบคู่"""
    by_day = {}
    for d, p in slots:
        by_day.setdefault(d, []).append(p)
    for ps in by_day.values():
        ps = sorted(ps)
        if any(b - a == 1 and a != lunch_after for a, b in zip(ps, ps[1:])):
            return {'double': True}
    return {}


def clean_lesson(b):
    """ตรวจ/จัดรูปข้อมูลภาระงานสอนจากฟอร์ม → dict พร้อมบันทึก (ผิดรูป → ValueError ข้อความภาษาไทย)"""
    code = re.sub(r'\s+', '', str(b.get('code') or ''))
    title = re.sub(r'\s+', ' ', str(b.get('title') or '')).strip()
    if not code and not title:
        raise ValueError('ใส่รหัสวิชา หรือชื่อกิจกรรม')
    classes = [str(c) for c in (b.get('classes') or []) if re.fullmatch(r'\d{1,2}/\d{1,2}', str(c))]
    teacher_ids = [int(t) for t in (b.get('teacher_ids') or []) if str(t).isdigit()]
    if not teacher_ids and not classes:
        raise ValueError('เลือกครูผู้สอน หรือชั้นเรียนอย่างน้อย 1 อย่าง')
    try:
        per_week = int(b.get('per_week') or 1)
    except (TypeError, ValueError):
        raise ValueError('จำนวนคาบต่อสัปดาห์ต้องเป็นตัวเลข')
    if not 0 <= per_week <= 35:
        raise ValueError('จำนวนคาบต่อสัปดาห์ต้องอยู่ระหว่าง 0-35')
    opts = b.get('options') or {}
    options = {}
    if opts.get('double'):
        options['double'] = True
    if opts.get('allow_same_day'):
        options['allow_same_day'] = True
    avoid = sorted({int(p) for p in (opts.get('avoid') or []) if str(p).isdigit()})
    if avoid:
        options['avoid'] = avoid
    track = ','.join(t.strip() for t in str(b.get('track') or '').split(',') if t.strip())
    kind = 'activity' if b.get('kind') == 'activity' else 'subject'
    return dict(code=code, title=title if not code else (title or ''), kind=kind, classes=classes,
                track=track, teacher_ids=teacher_ids, per_week=per_week, options=options,
                note=str(b.get('note') or '').strip())


def lesson_dict(con, lid):
    l = con.execute('SELECT * FROM tt_lessons WHERE id=?', (lid,)).fetchone()
    if not l:
        return None
    d = dict(l)
    d['classes'] = jl(d['classes'], [])
    d['teacher_ids'] = jl(d['teacher_ids'], [])
    d['options'] = jl(d['options'], {})
    d['slots'] = [[s['day'], s['period'], s['locked']] for s in con.execute(
        'SELECT day, period, locked FROM tt_slots WHERE lesson_id=? ORDER BY day, period', (lid,))]
    return d


def init(app, get_db, login_required, admin_required, current_user, get_settings):
    from functools import wraps
    from flask import jsonify, request

    with get_db() as con:
        con.executescript(SCHEMA)
        have = {r['name'] for r in con.execute('PRAGMA table_info(tt_subs)')}
        for col, ddl in (('status', "TEXT DEFAULT 'approved'"), ('approved_by', "TEXT DEFAULT ''"), ('requested_at', 'TEXT'),
                         ('kind', "TEXT DEFAULT 'sub'"), ('swap_date', 'TEXT'), ('swap_period', 'INTEGER'),
                         ('swap_lesson_id', 'INTEGER'), ('swap_subject', "TEXT DEFAULT ''"), ('swap_class_label', "TEXT DEFAULT ''")):
            if col not in have:                  # ฐานข้อมูลเดิมก่อนมีระบบครูกดรับสอนแทน → ที่จัดไว้แล้วถือว่าอนุมัติ
                con.execute(f'ALTER TABLE tt_subs ADD COLUMN {col} {ddl}')
        if 'created_by' not in {r['name'] for r in con.execute('PRAGMA table_info(tt_absences)')}:
            con.execute('ALTER TABLE tt_absences ADD COLUMN created_by INTEGER')
        # ครั้งเดียว: รายการที่ยังไม่มีเงื่อนไข → เดาคาบคู่จากตารางที่วางไว้
        for l in con.execute('SELECT id, term_id FROM tt_lessons WHERE options IS NULL').fetchall():
            slots = [(s['day'], s['period']) for s in con.execute(
                'SELECT day, period FROM tt_slots WHERE lesson_id=?', (l['id'],))]
            cfg = jl((con.execute('SELECT config FROM tt_terms WHERE id=?', (l['term_id'],)).fetchone() or {'config': None})['config'], {})
            con.execute('UPDATE tt_lessons SET options=? WHERE id=?',
                        (json.dumps(infer_options(slots, cfg.get('lunch_after', 4))), l['id']))

    def can_edit_tt(u):
        """แอดมิน หรือผู้ช่วยจัดตาราง (tt_editors)"""
        if not u:
            return False
        if u['role'] == 'admin':
            return True
        with get_db() as con:
            return bool(con.execute('SELECT 1 FROM tt_editors WHERE user_id=?', (u['id'],)).fetchone())

    def tt_edit_required(f):
        @wraps(f)
        def wrapper(*a, **kw):
            u = current_user()
            if not u:
                return jsonify(error='unauthorized'), 401
            if not can_edit_tt(u):
                return jsonify(error='forbidden', message='ต้องเป็นแอดมินหรือผู้ช่วยจัดตาราง'), 403
            return f(*a, **kw)
        return wrapper

    def can_manage_subs(u):
        """งานสอนแทน (บันทึกครูไม่มาให้ใครก็ได้ · จัด/อนุมัติครูแทน): แอดมิน ผู้ช่วยจัดตาราง หรือผู้จัดสอนแทน (tt_sub_editors)"""
        if can_edit_tt(u):
            return True
        with get_db() as con:
            return bool(con.execute('SELECT 1 FROM tt_sub_editors WHERE user_id=?', (u['id'],)).fetchone())

    def tt_subs_required(f):
        @wraps(f)
        def wrapper(*a, **kw):
            u = current_user()
            if not u:
                return jsonify(error='unauthorized'), 401
            if not can_manage_subs(u):
                return jsonify(error='forbidden', message='ต้องเป็นผู้จัดสอนแทน (แอดมินตั้งได้)'), 403
            return f(*a, **kw)
        return wrapper

    def link_users(con):
        """ผูกครูในตารางกับบัญชีผู้ใช้ที่ชื่อตรงกัน (ทำเฉพาะคนที่ยังไม่ได้ผูก)"""
        users = con.execute('SELECT id, full_name FROM users').fetchall()
        by_name = {bare_name(u['full_name']): u['id'] for u in users}
        for t in con.execute('SELECT id, name FROM tt_teachers WHERE user_id IS NULL').fetchall():
            uid = by_name.get(bare_name(t['name']))
            if uid:
                con.execute('UPDATE tt_teachers SET user_id=? WHERE id=?', (uid, t['id']))

    # ── อ่าน ──────────────────────────────────────────────
    @app.get('/api/tt/terms')
    @login_required
    def tt_terms():
        with get_db() as con:
            rows = con.execute("""SELECT t.*, (SELECT COUNT(*) FROM tt_lessons l WHERE l.term_id=t.id) AS lesson_count
                                  FROM tt_terms t ORDER BY t.id DESC""").fetchall()
        u = current_user()
        s = get_settings()
        out = [dict(r, config=None, **dict(zip(('start_date', 'end_date'), term_dates(r['name'], s)))) for r in rows]
        if not can_edit_tt(u):                   # ร่างเห็นเฉพาะแอดมิน/ผู้ช่วยจัดตาราง
            out = [r for r in out if r['published']]
        seeds = []
        if u and u['role'] == 'admin' and os.path.isdir(SEED_DIR):
            have = {r['name'] for r in rows}
            for fn in sorted(os.listdir(SEED_DIR)):
                if fn.startswith('timetable-') and fn.endswith('.json'):
                    name = fn[len('timetable-'):-5].replace('-', '/')
                    if name not in have:
                        seeds.append(dict(file=fn, name=name))
        return jsonify(terms=out, seeds=seeds)

    @app.get('/api/tt/terms/<int:term_id>')
    @login_required
    def tt_term(term_id):
        u = current_user()
        with get_db() as con:
            data = term_payload(con, term_id)
            if not data:
                return jsonify(error='not found'), 404
            if not data['term']['published'] and not can_edit_tt(u):
                return jsonify(error='ตารางนี้ยังไม่เผยแพร่'), 403
            me = con.execute('SELECT id FROM tt_teachers WHERE user_id=?', (u['id'],)).fetchone()
        data['me'] = me['id'] if me else None
        data['can_edit'] = can_edit_tt(u)
        data['can_subs'] = can_manage_subs(u)              # จัด/อนุมัติสอนแทน (รวมผู้จัดสอนแทนที่แก้ตารางไม่ได้)
        data['is_admin'] = u['role'] == 'admin'           # ลบภาคเรียน / ผูกบัญชี / ตั้งผู้ช่วย
        s = get_settings()
        data['term']['start_date'], data['term']['end_date'] = term_dates(data['term']['name'], s)
        data['school'] = dict(name=s.get('school_name', ''), director=s.get('director_name', ''),
                              director_title=s.get('director_title', ''), logo=s.get('school_logo', ''))
        with get_db() as con:                             # มีภาพลายเซ็นของใครบ้าง (เวลาแก้ล่าสุด ใช้เป็นเลขเวอร์ชันของภาพ)
            data['signatures'] = {r['role']: r['updated_at'] for r in con.execute('SELECT role, updated_at FROM tt_signatures')}
        return jsonify(data)

    # ── ลายเซ็นผู้ลงนามท้ายตาราง ─────────────────────────
    @app.get('/api/tt/signatures/<role>')
    @login_required
    def tt_signature_get(role):
        """ภาพลายเซ็น · ?t=<term_id> — ครูทั่วไปเปิดได้เฉพาะเทอมที่เผยแพร่และเปิดใส่ลายเซ็นของคนนั้นไว้"""
        if role not in SIGN_ROLES:
            return jsonify(error='not found'), 404
        with get_db() as con:
            if not can_edit_tt(current_user()):
                term = con.execute('SELECT published, config FROM tt_terms WHERE id=?', (request.args.get('t', type=int),)).fetchone()
                if not term or not term['published'] or not (jl(term['config'], {}).get('sign_show') or {}).get(role):
                    return jsonify(error='not found'), 404
            row = con.execute('SELECT mime, data FROM tt_signatures WHERE role=?', (role,)).fetchone()
        if not row:
            return jsonify(error='not found'), 404
        resp = app.response_class(bytes(row['data']), mimetype=row['mime'])      # /api/ ไม่เก็บแคช (after_request ใน app.py)
        resp.headers['X-Content-Type-Options'] = 'nosniff'
        return resp

    @app.put('/api/tt/signatures/<role>')
    @tt_edit_required
    def tt_signature_put(role):
        """{image: 'data:image/png;base64,...'} (PNG/JPEG ไม่เกิน 1 MB)"""
        import base64
        import binascii
        if role not in SIGN_ROLES:
            return jsonify(success=False, message='ไม่รู้จักผู้ลงนาม'), 404
        m = re.fullmatch(r'data:image/(png|jpeg);base64,([A-Za-z0-9+/=\s]+)', str((request.get_json(silent=True) or {}).get('image') or ''))
        try:
            raw = base64.b64decode(m.group(2), validate=False) if m else b''
        except (binascii.Error, ValueError):
            raw = b''
        mime = 'image/png' if raw.startswith(b'\x89PNG\r\n\x1a\n') else 'image/jpeg' if raw.startswith(b'\xff\xd8\xff') else ''
        if not mime:
            return jsonify(success=False, message='ไฟล์ต้องเป็นภาพ PNG หรือ JPG'), 400
        if len(raw) > SIGN_MAX:
            return jsonify(success=False, message='ภาพใหญ่เกิน 1 MB'), 400
        with get_db() as con:
            con.execute("""INSERT OR REPLACE INTO tt_signatures (role, mime, data, updated_at)
                           VALUES (?,?,?,datetime('now','localtime'))""", (role, mime, raw))
            ver = con.execute('SELECT updated_at FROM tt_signatures WHERE role=?', (role,)).fetchone()['updated_at']
        return jsonify(success=True, version=ver)

    @app.delete('/api/tt/signatures/<role>')
    @tt_edit_required
    def tt_signature_delete(role):
        if role not in SIGN_ROLES:
            return jsonify(success=False, message='ไม่รู้จักผู้ลงนาม'), 404
        with get_db() as con:
            con.execute('DELETE FROM tt_signatures WHERE role=?', (role,))
        return jsonify(success=True)

    # ── นำเข้าตารางตั้งต้น (อ่านจาก PDF เดิมไว้แล้วในโฟลเดอร์ seed/) ─────────
    @app.post('/api/tt/import-seed')
    @admin_required
    def tt_import_seed():
        fn = os.path.basename((request.get_json() or {}).get('file', ''))
        path = os.path.join(SEED_DIR, fn)
        if not fn.startswith('timetable-') or not os.path.isfile(path):
            return jsonify(success=False, message='ไม่พบไฟล์'), 404
        with open(path, encoding='utf-8') as f:
            seed = json.load(f)
        with get_db() as con:
            if con.execute('SELECT 1 FROM tt_terms WHERE name=?', (seed['term'],)).fetchone():
                return jsonify(success=False, message=f"มีภาคเรียน {seed['term']} อยู่แล้ว"), 409
            cur = con.execute('INSERT INTO tt_terms (name, config, published, note) VALUES (?,?,?,?)',
                              (seed['term'], json.dumps(seed['config'], ensure_ascii=False), 1, seed.get('source', '')))
            term_id = cur.lastrowid
            tid = {}
            for i, name in enumerate(seed['teachers']):
                row = con.execute('SELECT id FROM tt_teachers WHERE name=?', (name,)).fetchone()
                if row:
                    tid[name] = row['id']
                else:
                    tid[name] = con.execute('INSERT INTO tt_teachers (name, sort_order) VALUES (?,?)',
                                            (name, i + 1)).lastrowid
            for l in seed['lessons']:
                code = l.get('code', '')
                if code and not con.execute('SELECT 1 FROM tt_subjects WHERE code=?', (code,)).fetchone():
                    con.execute('INSERT INTO tt_subjects (code, name, area) VALUES (?,?,?)',
                                (code, '', AREAS.get(code[0], '')))
                opts = infer_options(l['slots'], seed['config'].get('lunch_after', 4))
                lid = con.execute("""INSERT INTO tt_lessons (term_id, code, title, kind, classes, track, teacher_ids, per_week, options)
                                     VALUES (?,?,?,?,?,?,?,?,?)""",
                                  (term_id, code, l.get('title', ''), l.get('kind', 'subject'),
                                   json.dumps(l['classes']), l.get('track', ''),
                                   json.dumps([tid[t] for t in l['teachers']]), len(l['slots']),
                                   json.dumps(opts))).lastrowid
                for d, p in l['slots']:
                    con.execute('INSERT OR IGNORE INTO tt_slots (lesson_id, day, period) VALUES (?,?,?)', (lid, d, p))
            link_users(con)
        return jsonify(success=True, term_id=term_id,
                       message=f"นำเข้าตารางภาคเรียน {seed['term']} แล้ว ({len(seed['lessons'])} รายการ)")

    # ── ครูดูตารางตัวเอง ─────────────────────────────────
    @app.get('/api/tt/my')
    @login_required
    def tt_my():
        u = current_user()
        with get_db() as con:
            link_users(con)
            me = con.execute('SELECT * FROM tt_teachers WHERE user_id=?', (u['id'],)).fetchone()
            term = con.execute('SELECT id FROM tt_terms WHERE published=1 ORDER BY id DESC LIMIT 1').fetchone()
        return jsonify(teacher=dict(me) if me else None, term_id=term['id'] if term else None)

    # ── ผูกครูกับบัญชีผู้ใช้ (แอดมิน) ─────────────────────
    @app.post('/api/tt/teachers/<int:teacher_id>/link')
    @admin_required
    def tt_link_teacher(teacher_id):
        uid = (request.get_json() or {}).get('user_id')
        with get_db() as con:
            if uid:
                con.execute('UPDATE tt_teachers SET user_id=NULL WHERE user_id=?', (uid,))
            con.execute('UPDATE tt_teachers SET user_id=? WHERE id=?', (uid or None, teacher_id))
        return jsonify(success=True)

    @app.get('/api/tt/editors')
    @admin_required
    def tt_editors_get():
        """รายชื่อบัญชีทั้งหมด + ใครเป็นผู้ช่วยจัดตาราง / ผู้จัดสอนแทน + บัญชีผูกกับชื่อครูในตารางหรือยัง"""
        with get_db() as con:
            ids = [r['user_id'] for r in con.execute('SELECT user_id FROM tt_editors')]
            subs = [r['user_id'] for r in con.execute('SELECT user_id FROM tt_sub_editors')]
            linked = {r['user_id']: r['name'] for r in con.execute('SELECT user_id, name FROM tt_teachers WHERE user_id IS NOT NULL')}
            users = [dict(r, teacher=linked.get(r['id'], '')) for r in
                     con.execute('SELECT id, full_name, username, role FROM users ORDER BY role, full_name')]
        return jsonify(editors=ids, sub_editors=subs, users=users)

    @app.put('/api/tt/editors')
    @admin_required
    def tt_editors_put():
        """{user_ids: [..], sub_ids?: [..]} = ผู้ช่วยจัดตาราง / ผู้จัดสอนแทนทั้งหมด (แทนที่รายชื่อเดิม · ไม่ส่ง sub_ids = ไม่แตะ)"""
        b = request.get_json(silent=True) or {}
        try:
            ids = sorted({int(x) for x in (b.get('user_ids') or [])})
            sub_ids = sorted({int(x) for x in (b.get('sub_ids') or [])}) if 'sub_ids' in b else None
        except (TypeError, ValueError):
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        with get_db() as con:
            ok = lambda i: con.execute("SELECT 1 FROM users WHERE id=? AND role<>'admin'", (i,)).fetchone()   # noqa: E731
            ids = [i for i in ids if ok(i)]
            con.execute('DELETE FROM tt_editors')
            con.executemany('INSERT INTO tt_editors (user_id) VALUES (?)', [(i,) for i in ids])
            if sub_ids is not None:                      # ผู้ช่วยจัดตารางจัดสอนแทนได้อยู่แล้ว ไม่ต้องซ้ำ
                sub_ids = [i for i in sub_ids if ok(i) and i not in ids]
                con.execute('DELETE FROM tt_sub_editors')
                con.executemany('INSERT INTO tt_sub_editors (user_id) VALUES (?)', [(i,) for i in sub_ids])
            else:
                con.execute('DELETE FROM tt_sub_editors WHERE user_id IN (SELECT user_id FROM tt_editors)')
                sub_ids = [r['user_id'] for r in con.execute('SELECT user_id FROM tt_sub_editors')]
        return jsonify(success=True, editors=ids, sub_editors=sub_ids)

    @app.get('/api/tt/users')
    @admin_required
    def tt_users():
        with get_db() as con:
            rows = con.execute('SELECT id, full_name, role FROM users ORDER BY full_name').fetchall()
        return jsonify([dict(r) for r in rows])

    # ═════════════ ขั้นที่ 2: จัดตาราง / แก้ไข (แอดมิน) ═════════════
    def term_of_lesson(con, lid):
        row = con.execute("""SELECT t.* FROM tt_terms t JOIN tt_lessons l ON l.term_id=t.id WHERE l.id=?""",
                          (lid,)).fetchone()
        return (dict(row, config=jl(row['config'], {})) if row else None)

    @app.post('/api/tt/slots')
    @tt_edit_required
    def tt_slots_update():
        """วาง/ย้าย/เอาออก/ล็อก ช่องของรายการเดียว: {lesson_id, remove:[[d,p]], add:[[d,p]], lock:[[d,p,0|1]]}
        ตรวจทุกช่องก่อนเขียน — ย้ายไปช่องที่ผิดต้องไม่ทำให้ช่องเดิมหาย"""
        b = request.get_json(silent=True) or {}
        try:
            lid = int(b.get('lesson_id') or 0)
            remove = [(int(d), int(p)) for d, p in (b.get('remove') or [])]
            add = [(int(d), int(p)) for d, p in (b.get('add') or [])]
            lock = [(int(d), int(p), 1 if lk else 0) for d, p, lk in (b.get('lock') or [])]
        except (TypeError, ValueError):
            return jsonify(success=False, message='ข้อมูลช่องไม่ถูกต้อง'), 400
        with get_db() as con:
            term = term_of_lesson(con, lid)
            if not term:
                return jsonify(success=False, message='ไม่พบรายการ'), 404
            nd = len(term['config'].get('days') or [1, 2, 3, 4, 5])
            np_ = len(term['config'].get('periods') or [1] * 7)
            if any(not (1 <= d <= nd and 1 <= p <= np_) for d, p in add):
                return jsonify(success=False, message='ช่องไม่ถูกต้อง'), 400
            staff_p = {x['no'] for x in term['config'].get('periods') or [] if x.get('teacher_only')}
            bad = sorted({p for _, p in add if p in staff_p})
            if bad and jl(con.execute('SELECT classes FROM tt_lessons WHERE id=?', (lid,)).fetchone()['classes'], []):
                return jsonify(success=False, message=f'คาบ {bad[0]} เป็นคาบของครูหลังเลิกเรียน — วางวิชาของนักเรียนไม่ได้'), 400
            for d, p in remove:
                con.execute('DELETE FROM tt_slots WHERE lesson_id=? AND day=? AND period=?', (lid, d, p))
            for d, p in add:
                con.execute('INSERT OR IGNORE INTO tt_slots (lesson_id, day, period) VALUES (?,?,?)', (lid, d, p))
            for d, p, lk in lock:
                con.execute('UPDATE tt_slots SET locked=? WHERE lesson_id=? AND day=? AND period=?', (lk, lid, d, p))
            return jsonify(success=True, lesson=lesson_dict(con, lid))

    def known_teachers(con, ids):
        """ตัดรหัสครูที่ไม่มีในระบบทิ้ง (กันรายการผูกกับครูที่ไม่มีอยู่จริง)"""
        return [t for t in ids if con.execute('SELECT 1 FROM tt_teachers WHERE id=?', (t,)).fetchone()]

    @app.post('/api/tt/lessons')
    @tt_edit_required
    def tt_lesson_create():
        b = request.get_json() or {}
        try:
            v = clean_lesson(b)
            term_id = int(b.get('term_id') or 0)
        except ValueError as e:
            return jsonify(success=False, message=str(e)), 400
        with get_db() as con:
            if not con.execute('SELECT 1 FROM tt_terms WHERE id=?', (term_id,)).fetchone():
                return jsonify(success=False, message='ไม่พบภาคเรียน'), 404
            v['teacher_ids'] = known_teachers(con, v['teacher_ids'])
            if not v['teacher_ids'] and not v['classes']:
                return jsonify(success=False, message='เลือกครูผู้สอน หรือชั้นเรียนอย่างน้อย 1 อย่าง'), 400
            lid = con.execute("""INSERT INTO tt_lessons (term_id, code, title, kind, classes, track, teacher_ids, per_week, options, note)
                                 VALUES (?,?,?,?,?,?,?,?,?,?)""",
                              (term_id, v['code'], v['title'], v['kind'], json.dumps(v['classes']), v['track'],
                               json.dumps(v['teacher_ids']), v['per_week'], json.dumps(v['options']), v['note'])).lastrowid
            save_subject_name(con, v['code'], b.get('subject_name'))
            return jsonify(success=True, lesson=lesson_dict(con, lid))

    @app.put('/api/tt/lessons/<int:lid>')
    @tt_edit_required
    def tt_lesson_update(lid):
        b = request.get_json() or {}
        try:
            v = clean_lesson(b)
        except ValueError as e:
            return jsonify(success=False, message=str(e)), 400
        with get_db() as con:
            if not con.execute('SELECT 1 FROM tt_lessons WHERE id=?', (lid,)).fetchone():
                return jsonify(success=False, message='ไม่พบรายการ'), 404
            v['teacher_ids'] = known_teachers(con, v['teacher_ids'])
            if not v['teacher_ids'] and not v['classes']:
                return jsonify(success=False, message='เลือกครูผู้สอน หรือชั้นเรียนอย่างน้อย 1 อย่าง'), 400
            con.execute("""UPDATE tt_lessons SET code=?, title=?, kind=?, classes=?, track=?, teacher_ids=?,
                           per_week=?, options=?, note=? WHERE id=?""",
                        (v['code'], v['title'], v['kind'], json.dumps(v['classes']), v['track'],
                         json.dumps(v['teacher_ids']), v['per_week'], json.dumps(v['options']), v['note'], lid))
            save_subject_name(con, v['code'], b.get('subject_name'))
            return jsonify(success=True, lesson=lesson_dict(con, lid))

    @app.delete('/api/tt/lessons/<int:lid>')
    @tt_edit_required
    def tt_lesson_delete(lid):
        with get_db() as con:
            con.execute('DELETE FROM tt_slots WHERE lesson_id=?', (lid,))
            con.execute('DELETE FROM tt_lessons WHERE id=?', (lid,))
        return jsonify(success=True)

    def save_subject_name(con, code, name):
        if not code or name is None:
            return
        name = re.sub(r'\s+', ' ', str(name)).strip()
        if con.execute('SELECT 1 FROM tt_subjects WHERE code=?', (code,)).fetchone():
            con.execute('UPDATE tt_subjects SET name=? WHERE code=?', (name, code))
        else:
            con.execute('INSERT INTO tt_subjects (code, name, area) VALUES (?,?,?)',
                        (code, name, AREAS.get(code[0], '')))

    @app.post('/api/tt/teachers')
    @tt_edit_required
    def tt_teacher_create():
        name = bare_name((request.get_json() or {}).get('name', ''))
        if not name:
            return jsonify(success=False, message='ใส่ชื่อครู'), 400
        with get_db() as con:
            old = con.execute('SELECT * FROM tt_teachers WHERE name=?', (name,)).fetchone()
            if old and not old['active']:        # เคยย้ายออก/ปิดไว้ → เปิดใช้คนเดิม
                con.execute('UPDATE tt_teachers SET active=1 WHERE id=?', (old['id'],))
                t = con.execute('SELECT * FROM tt_teachers WHERE id=?', (old['id'],)).fetchone()
                return jsonify(success=True, teacher=dict(t, constraints=jl(t['constraints'], {})))
            if old:
                return jsonify(success=False, message='มีชื่อนี้แล้ว'), 409
            n = con.execute('SELECT COALESCE(MAX(sort_order),0)+1 AS n FROM tt_teachers').fetchone()['n']
            tid = con.execute('INSERT INTO tt_teachers (name, sort_order) VALUES (?,?)', (name, n)).lastrowid
            link_users(con)
            t = con.execute('SELECT * FROM tt_teachers WHERE id=?', (tid,)).fetchone()
        return jsonify(success=True, teacher=dict(t, constraints={}))

    @app.put('/api/tt/teachers/<int:tid>')
    @tt_edit_required
    def tt_teacher_update(tid):
        """แก้ชื่อ / เงื่อนไข {unavailable:[[d,p]], max_per_day:n, note, no_double, max_run, free_pair} / ผูกบัญชีผู้ใช้"""
        b = request.get_json(silent=True) or {}
        cons = None
        if 'constraints' in b:                   # ตรวจก่อนเขียนอะไรลงฐานข้อมูล
            c = b.get('constraints') or {}
            cons = {}
            try:
                un = sorted({(int(d), int(p)) for d, p in (c.get('unavailable') or [])
                             if str(d).isdigit() and str(p).isdigit()})
            except (TypeError, ValueError):
                return jsonify(success=False, message='ข้อมูลคาบไม่ว่างไม่ถูกต้อง'), 400
            if un:
                cons['unavailable'] = [list(x) for x in un]
            if str(c.get('max_per_day') or '').isdigit() and int(c['max_per_day']) > 0:
                cons['max_per_day'] = int(c['max_per_day'])
            note = re.sub(r'\s+', ' ', str(c.get('note') or '')).strip()[:100]
            if note:
                cons['note'] = note              # เหตุผลที่ไม่ว่าง เช่น ไปธนาคาร — แสดงในคำเตือน
            if c.get('no_double'):
                cons['no_double'] = True         # ไม่สอนคาบคู่ — วิชาของครูคนนี้วางทีละคาบ
            if c.get('free_pair'):
                cons['free_pair'] = True         # อยากมีคาบว่างติดกัน 2 คาบทุกวัน
            if str(c.get('max_run') or '').isdigit() and 2 <= int(c['max_run']) <= 7:
                cons['max_run'] = int(c['max_run'])   # สอนติดกันไม่เกิน N คาบ (เหนือกว่ากฎของครูทุกคน)
        with get_db() as con:
            t = con.execute('SELECT * FROM tt_teachers WHERE id=?', (tid,)).fetchone()
            if not t:
                return jsonify(success=False, message='ไม่พบครู'), 404
            if 'name' in b:
                name = bare_name(b['name'])
                if not name:
                    return jsonify(success=False, message='ใส่ชื่อครู'), 400
                if con.execute('SELECT 1 FROM tt_teachers WHERE name=? AND id<>?', (name, tid)).fetchone():
                    return jsonify(success=False, message='มีชื่อนี้แล้ว'), 409
                con.execute('UPDATE tt_teachers SET name=? WHERE id=?', (name, tid))
            if cons is not None:
                if (ns := jl(t['constraints'], {}).get('no_sub')):
                    cons['no_sub'] = ns          # ตั้งจากแท็บสอนแทน (ฟอร์มนี้ไม่มีช่องนี้) → คงค่าเดิม
                con.execute('UPDATE tt_teachers SET constraints=? WHERE id=?', (json.dumps(cons, ensure_ascii=False), tid))
            if 'user_id' in b and current_user()['role'] == 'admin':      # ผูกบัญชีผู้ใช้ = แอดมินเท่านั้น
                uid = b.get('user_id') or None
                if uid:
                    con.execute('UPDATE tt_teachers SET user_id=NULL WHERE user_id=?', (uid,))
                con.execute('UPDATE tt_teachers SET user_id=? WHERE id=?', (uid, tid))
            if 'active' in b and current_user()['role'] == 'admin':
                con.execute('UPDATE tt_teachers SET active=? WHERE id=?', (1 if b['active'] else 0, tid))
            t = con.execute('SELECT * FROM tt_teachers WHERE id=?', (tid,)).fetchone()
        return jsonify(success=True, teacher=dict(t, constraints=jl(t['constraints'], {})))

    @app.post('/api/tt/terms/<int:term_id>/transfer-teacher')
    @tt_edit_required
    def tt_transfer_teacher(term_id):
        """ครูย้ายออก / เปลี่ยนผู้สอน: โอนทุกวิชา+กิจกรรมของครูคนหนึ่ง "เฉพาะภาคเรียนนี้" ให้ครูอีกคน
        {from_id, to_id | new_name, deactivate} — ภาคเรียนอื่นไม่แตะ ตารางเทอมเก่ายังเป็นชื่อครูเดิม
        ครูที่ยังไม่มา ใช้ชื่อชั่วคราว เช่น "ใหม่ (แทนกันต์กวี)" → มาถึงแล้วแก้ชื่อ + ผูกบัญชีที่ "เงื่อนไขครู" """
        b = request.get_json() or {}
        try:
            src, dst = int(b.get('from_id') or 0), int(b.get('to_id') or 0)
        except (TypeError, ValueError):
            return jsonify(success=False, message='ข้อมูลครูไม่ถูกต้อง'), 400
        with get_db() as con:
            if not con.execute('SELECT 1 FROM tt_terms WHERE id=?', (term_id,)).fetchone():
                return jsonify(success=False, message='ไม่พบภาคเรียน'), 404
            s = con.execute('SELECT * FROM tt_teachers WHERE id=?', (src,)).fetchone()
            if not s:
                return jsonify(success=False, message='ไม่พบครู'), 404
            if dst:
                if dst == src or not con.execute('SELECT 1 FROM tt_teachers WHERE id=?', (dst,)).fetchone():
                    return jsonify(success=False, message='เลือกครูที่รับโอนไม่ถูกต้อง'), 400
                con.execute('UPDATE tt_teachers SET active=1 WHERE id=?', (dst,))
            else:
                name = bare_name(b.get('new_name', ''))
                if not name:
                    return jsonify(success=False, message='ใส่ชื่อครูใหม่'), 400
                if con.execute('SELECT 1 FROM tt_teachers WHERE name=?', (name,)).fetchone():
                    return jsonify(success=False, message=f'มีครูชื่อ "{name}" แล้ว — เลือกจากรายชื่อแทน'), 409
                dst = con.execute('INSERT INTO tt_teachers (name, sort_order) VALUES (?,?)',   # ลำดับเดียวกับครูเดิม
                                  (name, s['sort_order'])).lastrowid
            moved = 0
            for l in con.execute('SELECT id, teacher_ids FROM tt_lessons WHERE term_id=?', (term_id,)).fetchall():
                ids = jl(l['teacher_ids'], [])
                if src in ids:
                    new = []
                    for t in ids:
                        t = dst if t == src else t
                        if t not in new:
                            new.append(t)
                    con.execute('UPDATE tt_lessons SET teacher_ids=? WHERE id=?', (json.dumps(new), l['id']))
                    moved += 1
            if b.get('deactivate'):
                con.execute('UPDATE tt_teachers SET active=0 WHERE id=?', (src,))
        return jsonify(success=True, moved=moved, to_id=dst)

    @app.put('/api/tt/terms/<int:term_id>')
    @tt_edit_required
    def tt_term_update(term_id):
        """แก้ค่าภาคเรียน: ชื่อ, เผยแพร่, config (คาบเวลา / สายการเรียนของแต่ละห้อง / ผู้ลงนาม / max_run กฎสอนติดกัน / class_busy คาบที่นักเรียนห้ามว่าง
        / sign_show ใส่ลายเซ็นของใครในตารางที่พิมพ์ / sign_adj ตำแหน่ง-ขนาดลายเซ็นรายคน)"""
        b = request.get_json() or {}
        signers = sign_show = sign_adj = None
        if isinstance(b.get('config'), dict) and 'signers' in b['config']:     # [หัวหน้าวิชาการ, รอง ผอ.] (ผอ. มาจากหน้าตั้งค่า)
            raw = b['config']['signers']
            if not isinstance(raw, list) or len(raw) > 2 or not all(isinstance(x, dict) for x in raw):
                return jsonify(success=False, message='ผู้ลงนามไม่ถูกต้อง'), 400
            signers = [dict(name=squeeze(x.get('name'), 80), title=squeeze(x.get('title'), 120),
                            **({'hide': True} if x.get('hide') else {})) for x in raw]
        if isinstance(b.get('config'), dict) and 'sign_show' in b['config']:
            raw = b['config']['sign_show']
            if not isinstance(raw, dict):
                return jsonify(success=False, message='ค่าใส่ลายเซ็นไม่ถูกต้อง'), 400
            sign_show = {r: True for r in SIGN_ROLES if raw.get(r)}
        if isinstance(b.get('config'), dict) and 'sign_adj' in b['config']:    # {role: {x: เลื่อนขวา pt, y: เลื่อนลง pt, s: ขนาด %}}
            raw = b['config']['sign_adj']
            if not isinstance(raw, dict):
                return jsonify(success=False, message='ตำแหน่งลายเซ็นไม่ถูกต้อง'), 400
            sign_adj = {}
            for r in SIGN_ROLES:
                a = raw.get(r)
                if not isinstance(a, dict):
                    continue
                try:
                    x, y, sc = (round(float(a.get(k, d)), 1) for k, d in (('x', 0), ('y', 0), ('s', 100)))
                except (TypeError, ValueError):
                    return jsonify(success=False, message='ตำแหน่งลายเซ็นไม่ถูกต้อง'), 400
                x, y, sc = max(-SIGN_ADJ_X, min(SIGN_ADJ_X, x)), max(-SIGN_ADJ_Y, min(SIGN_ADJ_Y, y)), max(50, min(200, sc))
                if x or y or sc != 100:
                    sign_adj[r] = {'x': x, 'y': y, 's': sc}
        max_run = None
        if isinstance(b.get('config'), dict) and 'max_run' in b['config']:      # ครูสอนติดกันไม่เกิน N คาบ (0 = ไม่จำกัด)
            try:
                max_run = int(b['config']['max_run'] or 0)
            except (TypeError, ValueError):
                max_run = -1
            if not (max_run == 0 or 2 <= max_run <= 7):
                return jsonify(success=False, message='สอนติดกันไม่เกิน 2-7 คาบ (0 = ไม่จำกัด)'), 400
        class_busy = None
        if isinstance(b.get('config'), dict) and 'class_busy' in b['config']:   # คาบที่นักเรียนห้ามว่าง เช่น [1]
            try:
                class_busy = sorted({int(p) for p in (b['config']['class_busy'] or [])})
            except (TypeError, ValueError):
                class_busy = [0]
            if any(not 1 <= p <= 12 for p in class_busy):
                return jsonify(success=False, message='คาบที่นักเรียนห้ามว่างไม่ถูกต้อง'), 400
        with get_db() as con:
            row = con.execute('SELECT * FROM tt_terms WHERE id=?', (term_id,)).fetchone()
            if not row:
                return jsonify(success=False, message='ไม่พบภาคเรียน'), 404
            if 'name' in b:
                name = str(b['name']).strip()
                if not re.fullmatch(r'[12]/25\d\d', name):
                    return jsonify(success=False, message='ชื่อภาคเรียนต้องเป็นรูปแบบ 1/2569 หรือ 2/2569'), 400
                if con.execute('SELECT 1 FROM tt_terms WHERE name=? AND id<>?', (name, term_id)).fetchone():
                    return jsonify(success=False, message='มีภาคเรียนนี้แล้ว'), 409
                con.execute('UPDATE tt_terms SET name=? WHERE id=?', (name, term_id))
            if 'published' in b:
                con.execute('UPDATE tt_terms SET published=? WHERE id=?', (1 if b['published'] else 0, term_id))
            if 'config' in b and isinstance(b['config'], dict):
                cfg = jl(row['config'], {})
                for k in ('periods', 'pre', 'lunch', 'lunch_after', 'classes', 'tracks', 'days'):
                    if k in b['config']:
                        cfg[k] = b['config'][k]
                if signers is not None:
                    cfg['signers'] = signers
                if sign_show is not None:
                    if sign_show:
                        cfg['sign_show'] = sign_show
                    else:
                        cfg.pop('sign_show', None)
                if sign_adj is not None:
                    if sign_adj:
                        cfg['sign_adj'] = sign_adj
                    else:
                        cfg.pop('sign_adj', None)
                if max_run is not None:
                    if max_run:
                        cfg['max_run'] = max_run
                    else:
                        cfg.pop('max_run', None)
                if class_busy is not None:
                    regular = len([p for p in cfg.get('periods') or [] if not p.get('teacher_only')]) or 7
                    class_busy = [p for p in class_busy if p <= regular]          # คาบของครูหลังเลิกเรียนไม่นับ
                    if class_busy:
                        cfg['class_busy'] = class_busy
                    else:
                        cfg.pop('class_busy', None)
                con.execute('UPDATE tt_terms SET config=? WHERE id=?', (json.dumps(cfg, ensure_ascii=False), term_id))
        return jsonify(success=True)

    @app.post('/api/tt/terms/<int:term_id>/class-tracks')
    @tt_edit_required
    def tt_class_tracks(term_id):
        """ตั้งสายการเรียนของห้อง + สายของแต่ละวิชาในห้องนั้น "ครั้งเดียว" (หน้าต่างสายการเรียนแบบตารางติ๊ก)
        {cls: '4/1', tracks: ['SMTP', 'BEP'], lessons: {lesson_id: ['SMTP', ...]}} — รายการวิชาว่าง = เรียนทั้งห้อง
        เปลี่ยนชื่อสาย = ฝั่งหน้าเว็บส่งชื่อใหม่มาให้ทุกวิชาที่ใช้ชื่อเดิม"""
        b = request.get_json(silent=True) or {}
        cls = str(b.get('cls') or '')
        if not re.fullmatch(r'\d{1,2}/\d{1,2}', cls):
            return jsonify(success=False, message='ห้องไม่ถูกต้อง'), 400

        def clean(n):
            return re.sub(r'\s+', ' ', str(n or '').replace(',', ' ')).strip()[:30]

        tracks = []
        for n in (b.get('tracks') or []):
            n = clean(n)
            if n and n not in tracks:
                tracks.append(n)
        if len(tracks) > 12:
            return jsonify(success=False, message='สายการเรียนมากเกินไป (ไม่เกิน 12 สาย)'), 400
        try:
            lessons = {int(k): list(dict.fromkeys(clean(x) for x in (v or []) if clean(x)))
                       for k, v in (b.get('lessons') or {}).items()}
            # สายย่อย → สายแม่ (เช่น ม.5 "กลุ่ม 2" อยู่ใน "BEP") ใช้ตรวจชน: สายย่อยชนกับสายแม่ แต่ไม่ชนสายอื่น
            parents = {clean(k): clean(v) for k, v in (b.get('parents') or {}).items() if clean(k) and clean(v)}
        except (TypeError, ValueError, AttributeError):
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        for k, v in parents.items():
            if k not in tracks or v not in tracks or k == v:
                return jsonify(success=False, message=f'สาย "{k}" อยู่ในสายที่ไม่มีในห้องนี้'), 400
            seen, x = {k}, v                                  # กันวน (ก อยู่ใน ข และ ข อยู่ใน ก)
            while x in parents:
                if x in seen:
                    return jsonify(success=False, message='ตั้งสายย่อยวนกันอยู่ — ตรวจช่อง "อยู่ในสาย"'), 400
                seen.add(x); x = parents[x]
        with get_db() as con:
            row = con.execute('SELECT * FROM tt_terms WHERE id=?', (term_id,)).fetchone()
            if not row:
                return jsonify(success=False, message='ไม่พบภาคเรียน'), 404
            own = {r['id'] for r in con.execute('SELECT id, classes FROM tt_lessons WHERE term_id=?', (term_id,))
                   if cls in jl(r['classes'], [])}
            if any(lid not in own for lid in lessons):
                return jsonify(success=False, message='มีรายการที่ไม่ได้อยู่ในห้องนี้'), 400
            cfg = jl(row['config'], {})
            tr = dict(cfg.get('tracks') or {})
            if tracks:
                tr[cls] = tracks
            else:
                tr.pop(cls, None)
            cfg['tracks'] = tr
            tp = dict(cfg.get('track_parents') or {})
            if parents:
                tp[cls] = parents
            else:
                tp.pop(cls, None)
            cfg['track_parents'] = tp
            con.execute('UPDATE tt_terms SET config=? WHERE id=?', (json.dumps(cfg, ensure_ascii=False), term_id))
            for lid, names in lessons.items():
                con.execute('UPDATE tt_lessons SET track=? WHERE id=?', (','.join(names), lid))
            out = [lesson_dict(con, lid) for lid in lessons]
        return jsonify(success=True, tracks=tracks, parents=parents, lessons=out)

    @app.post('/api/tt/lessons/<int:lid>/split-teachers')
    @tt_edit_required
    def tt_split_teachers(lid):
        """วิชาเดียวที่มีครูหลายคน แต่นักเรียน "แยกกลุ่ม" ไปเรียนกับครูแต่ละคน (เช่น เลือกเสรี ม.3)
        → แยกเป็นรายการละครู สาย "กลุ่ม 1, 2, …" ช่องในตาราง/ล็อกเหมือนเดิม
        ผล: ตรวจชนถูก และครูคนไหนไม่มา ระบบจัดครูแทนให้เฉพาะกลุ่มนั้น"""
        with get_db() as con:
            L = lesson_dict(con, lid)
            if not L:
                return jsonify(success=False, message='ไม่พบรายการ'), 404
            if len(L['teacher_ids']) < 2:
                return jsonify(success=False, message='รายการนี้มีครูคนเดียวอยู่แล้ว'), 400
            if L['track']:
                return jsonify(success=False, message='รายการนี้ตั้งสายไว้แล้ว — แยกกลุ่มได้เฉพาะรายการที่เรียนทั้งห้อง'), 400
            term = con.execute('SELECT * FROM tt_terms WHERE id=?', (L['term_id'],)).fetchone()
            cfg = jl(term['config'], {})
            tr = dict(cfg.get('tracks') or {})
            used = {t for c in L['classes'] for t in tr.get(c, [])}
            names, k = [], 1
            while len(names) < len(L['teacher_ids']):          # ชื่อกลุ่มที่ห้องยังไม่ใช้
                if f'กลุ่ม {k}' not in used:
                    names.append(f'กลุ่ม {k}')
                k += 1
            ids = []
            for i, (tid, name) in enumerate(zip(L['teacher_ids'], names)):
                if i == 0:
                    con.execute('UPDATE tt_lessons SET teacher_ids=?, track=? WHERE id=?', (json.dumps([tid]), name, lid))
                    ids.append(lid)
                    continue
                nid = con.execute("""INSERT INTO tt_lessons (term_id, code, title, kind, classes, track, teacher_ids, per_week, options, note)
                                     VALUES (?,?,?,?,?,?,?,?,?,?)""",
                                  (L['term_id'], L['code'], L['title'], L['kind'], json.dumps(L['classes']), name,
                                   json.dumps([tid]), L['per_week'], json.dumps(L['options'] or {}), L.get('note') or '')).lastrowid
                for d, p, lk in L['slots']:
                    con.execute('INSERT INTO tt_slots (lesson_id, day, period, locked) VALUES (?,?,?,?)', (nid, d, p, lk))
                ids.append(nid)
            for c in L['classes']:
                tr[c] = list(tr.get(c, [])) + [n for n in names if n not in tr.get(c, [])]
            cfg['tracks'] = tr
            con.execute('UPDATE tt_terms SET config=? WHERE id=?', (json.dumps(cfg, ensure_ascii=False), L['term_id']))
            out = [lesson_dict(con, i) for i in ids]
        return jsonify(success=True, lessons=out, tracks={c: tr[c] for c in L['classes']})

    @app.post('/api/tt/terms/<int:term_id>/staff-periods')
    @tt_edit_required
    def tt_staff_periods(term_id):
        """คาบของครูหลังเลิกเรียน (เช่น PLC คาบ 8-9) — ต่อท้ายคาบเรียน ติดธง teacher_only
        ขึ้นเฉพาะตารางครู · ตารางนักเรียน/จัดอัตโนมัติ/สอนแทน ไม่ใช้คาบเหล่านี้
        {title: 'PLC', count: 2, minutes: 50, days: [1..5], teacher_ids: [...]} · count 0 = เอาออก"""
        b = request.get_json(silent=True) or {}
        title = re.sub(r'\s+', ' ', str(b.get('title') or 'PLC')).strip()[:40] or 'PLC'
        try:
            count, minutes = int(b.get('count', 1)), int(b.get('minutes', 40))
            days = sorted({int(d) for d in (b.get('days') or [])})
            tids = list(dict.fromkeys(int(t) for t in (b.get('teacher_ids') or [])))
        except (TypeError, ValueError):
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        if not (0 <= count <= 3 and 20 <= minutes <= 120):
            return jsonify(success=False, message='จำนวนคาบ 0-3 คาบ ความยาว 20-120 นาที'), 400
        with get_db() as con:
            row = con.execute('SELECT * FROM tt_terms WHERE id=?', (term_id,)).fetchone()
            if not row:
                return jsonify(success=False, message='ไม่พบภาคเรียน'), 404
            cfg = jl(row['config'], {})
            nd = len(cfg.get('days') or [1, 2, 3, 4, 5])
            if count and (not days or any(not 1 <= d <= nd for d in days)):
                return jsonify(success=False, message='เลือกวันอย่างน้อย 1 วัน'), 400
            known = {r['id'] for r in con.execute('SELECT id FROM tt_teachers')}
            if count and (not tids or any(t not in known for t in tids)):
                return jsonify(success=False, message='เลือกครูอย่างน้อย 1 คน'), 400
            regular = [p for p in cfg.get('periods') or [] if not p.get('teacher_only')]
            if not regular:
                return jsonify(success=False, message='ภาคเรียนนี้ยังไม่มีคาบเรียน'), 400
            h, m = (int(x) for x in re.split(r'[.:]', regular[-1]['end']))
            extra = []
            for i in range(count):                            # ต่อจากคาบสุดท้ายของนักเรียน
                s = h * 60 + m + i * minutes
                extra.append(dict(no=len(regular) + i + 1, start=f'{s // 60:02d}.{s % 60:02d}',
                                  end=f'{(s + minutes) // 60:02d}.{(s + minutes) % 60:02d}', teacher_only=True))
            ids = [r['id'] for r in con.execute('SELECT id FROM tt_lessons WHERE term_id=?', (term_id,))]
            q = ','.join('?' * len(ids))
            if ids:                                           # ช่องที่เกินจำนวนคาบใหม่ → เอาออก
                con.execute(f'DELETE FROM tt_slots WHERE lesson_id IN ({q}) AND period>?', (*ids, len(regular) + count))
            staff = [r for r in con.execute('SELECT * FROM tt_lessons WHERE term_id=?', (term_id,))
                     if jl(r['options'], {}).get('staff')]
            if not count:
                for r in staff:
                    con.execute('DELETE FROM tt_lessons WHERE id=?', (r['id'],))
                cfg.pop('staff_label', None)
            else:
                per_week = len(days) * count
                if staff:
                    lid = staff[0]['id']
                    con.execute('UPDATE tt_lessons SET title=?, teacher_ids=?, per_week=? WHERE id=?',
                                (title, json.dumps(tids), per_week, lid))
                    for r in staff[1:]:
                        con.execute('DELETE FROM tt_lessons WHERE id=?', (r['id'],))
                else:
                    lid = con.execute("""INSERT INTO tt_lessons (term_id, code, title, kind, classes, track, teacher_ids, per_week, options, note)
                                         VALUES (?, '', ?, 'activity', '[]', '', ?, ?, ?, '')""",
                                      (term_id, title, json.dumps(tids), per_week, json.dumps({'staff': True}))).lastrowid
                con.execute('DELETE FROM tt_slots WHERE lesson_id=?', (lid,))
                for d in days:
                    for p in extra:
                        con.execute('INSERT INTO tt_slots (lesson_id, day, period, locked) VALUES (?,?,?,1)', (lid, d, p['no']))
                cfg['staff_label'] = title
            cfg['periods'] = regular + extra
            con.execute('UPDATE tt_terms SET config=? WHERE id=?', (json.dumps(cfg, ensure_ascii=False), term_id))
        return jsonify(success=True, periods=cfg['periods'],
                       message=f'ตั้ง{title} คาบ {extra[0]["no"]}-{extra[-1]["no"]} แล้ว' if extra else 'เอาคาบหลังเลิกเรียนออกแล้ว')

    @app.delete('/api/tt/terms/<int:term_id>')
    @admin_required
    def tt_term_delete(term_id):
        with get_db() as con:
            con.execute('DELETE FROM tt_slots WHERE lesson_id IN (SELECT id FROM tt_lessons WHERE term_id=?)', (term_id,))
            con.execute('DELETE FROM tt_lessons WHERE term_id=?', (term_id,))
            con.execute('DELETE FROM tt_terms WHERE id=?', (term_id,))
        return jsonify(success=True)

    # ── ตั้งสายการเรียนจากโครงสร้างหลักสูตร (seed/curriculum-*.json) ──────────
    def load_curriculum():
        files = sorted(f for f in os.listdir(SEED_DIR) if f.startswith('curriculum-') and f.endswith('.json')) \
            if os.path.isdir(SEED_DIR) else []
        if not files:
            return None
        with open(os.path.join(SEED_DIR, files[-1]), encoding='utf-8') as f:
            return json.load(f)

    @app.post('/api/tt/terms/<int:term_id>/apply-tracks')
    @tt_edit_required
    def tt_apply_tracks(term_id):
        """วิชาที่มีเฉพาะบางแผนการเรียน → ใส่ชื่อแผนให้ (วิชาที่ทุกแผนเรียน = ทั้งห้อง)
        ไม่แตะรายการที่ตั้งกลุ่มไว้แล้ว เช่น 'กลุ่ม 1' และรายการที่เรียนรวมหลายชั้น"""
        cur = load_curriculum()
        if not cur:
            return jsonify(success=False, message='ไม่พบไฟล์โครงสร้างหลักสูตร'), 404
        with get_db() as con:
            row = con.execute('SELECT * FROM tt_terms WHERE id=?', (term_id,)).fetchone()
            if not row:
                return jsonify(success=False, message='ไม่พบภาคเรียน'), 404
            cfg = jl(row['config'], {})
            tracks_cfg = dict(cfg.get('tracks') or {})
            members = {}      # ชั้น → {แผน: {รหัสทั้งเทอม 1 และ 2}}
            names = {}
            for g, info in cur.get('grades', {}).items():
                for t in info.get('tracks', []):
                    codes = set()
                    for s in t.get('term1', []):
                        codes.add(s['code']); names.setdefault(s['code'], s.get('name'))
                        if s.get('next'):
                            codes.add(s['next']); names.setdefault(s['next'], s.get('next_name'))
                    for s in t.get('term2_only', []):
                        codes.add(s['code']); names.setdefault(s['code'], s.get('name'))
                    members.setdefault(g, {})[t['abbr']] = codes
            for cls in cfg.get('classes', []):
                g = cls.split('/')[0]
                if len(members.get(g, {})) > 1 and not tracks_cfg.get(cls):   # ห้องที่ตั้งสายไว้แล้ว (เช่น ม.4 มีแค่ 3 สาย) ไม่ทับ
                    tracks_cfg[cls] = list(members[g].keys())
            assigned, unknown = 0, []
            for l in con.execute('SELECT * FROM tt_lessons WHERE term_id=?', (term_id,)).fetchall():
                classes = jl(l['classes'], [])
                if not l['code'] or len(classes) != 1 or (l['track'] or '').strip():
                    continue
                trs = members.get(classes[0].split('/')[0], {})
                if len(trs) < 2:
                    continue
                conf = [a for a in (tracks_cfg.get(classes[0]) or trs) if a in trs]      # สายตามหลักสูตรที่ห้องนี้เปิดจริง
                found = [abbr for abbr, codes in trs.items() if l['code'] in codes]
                inside = [a for a in found if a in conf]
                if not found:
                    unknown.append(f"{l['code']} (ม.{classes[0].split('/')[0]})")
                elif inside and len(inside) < len(conf):
                    con.execute('UPDATE tt_lessons SET track=? WHERE id=?', (','.join(inside), l['id']))
                    assigned += 1
            cfg['tracks'] = tracks_cfg
            con.execute('UPDATE tt_terms SET config=? WHERE id=?', (json.dumps(cfg, ensure_ascii=False), term_id))
            # เติมชื่อวิชาที่ยังว่างจากเอกสารหลักสูตร
            for code, name in names.items():
                if not name:
                    continue
                r = con.execute('SELECT name FROM tt_subjects WHERE code=?', (code,)).fetchone()
                if r is None:
                    con.execute('INSERT INTO tt_subjects (code, name, area) VALUES (?,?,?)', (code, name, AREAS.get(code[0], '')))
                elif not (r['name'] or '').strip():
                    con.execute('UPDATE tt_subjects SET name=? WHERE code=?', (name, code))
        return jsonify(success=True, assigned=assigned, unknown=sorted(set(unknown)),
                       message=f'ตั้งสายการเรียนให้ {assigned} รายการ' + (f' · ไม่พบในโครงสร้างหลักสูตร {len(set(unknown))} รหัส' if unknown else ''))

    # ── นำเข้ารายวิชาจาก "แบบสำรวจภาระงานสอน" (Excel ของหัวหน้ากลุ่มสาระ ชีตละสาระ) ──
    # แทนรายวิชาเดิมของภาคเรียน · กิจกรรมคงเดิม · วิชาที่ตรงกับของเดิมคงช่องในตาราง
    THAI_DUP = re.compile(r'([\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]{1,3})\1+')   # สระ/วรรณยุกต์พิมพ์ซ้ำ เช่น คณิิต, เปี่ี่ยม

    def tidy(s):
        return THAI_DUP.sub(r'\1', re.sub(r'\s+', ' ', str(s if s is not None else '')).strip())

    def read_load_xlsx(f):
        """→ แถวจากทุกชีต: หาแถวหัวตารางจากคำว่า "รหัส" + "ชั้น" แล้วอ่านคอลัมน์ตามชื่อหัว (ไม่ยึดตำแหน่ง)"""
        import openpyxl
        wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
        out = []
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            head = next((i for i, r in enumerate(rows[:20])
                         if any('รหัส' in tidy(c) for c in r) and any(tidy(c).startswith('ชั้น') for c in r)), None)
            if head is None:
                continue
            cells = [tidy(c) for c in rows[head]]

            def col(*keys):
                return next((j for j, c in enumerate(cells) if any(k in c for k in keys)), None)
            ci = dict(code=col('รหัส'), name=col('รายวิชา', 'ชื่อวิชา'), cls=col('ชั้น'), credit=col('หน่วยกิต'),
                      pw=col('คาบ'), teacher=col('ครู'), note=col('หมายเหตุ'))
            for n, r in enumerate(rows[head + 1:], start=head + 2):
                def get(k):
                    j = ci[k]
                    return r[j] if j is not None and j < len(r) else None
                code, name = re.sub(r'\s+', '', str(get('code') or '')), tidy(get('name'))
                if not code and not name:
                    continue
                cls = tidy(get('cls'))
                m = re.search(r'(\d)\s*[-–]\s*(\d)', cls)
                grades = list(range(int(m.group(1)), int(m.group(2)) + 1)) if m else sorted({int(x) for x in re.findall(r'[1-6]', cls)})
                try:
                    pw = round(float(get('pw')))
                except (TypeError, ValueError):
                    try:
                        pw = round(float(get('credit')) * 2)
                    except (TypeError, ValueError):
                        pw = 0
                out.append(dict(sheet=ws.title, row=n, code=code, name=name, grades=grades, pw=pw,
                                teacher=tidy(get('teacher')), note=tidy(get('note'))))
        wb.close()
        return out

    def fix_code(code, g):
        """รหัสพื้นฐาน/เพิ่มเติมบอกชั้นในหลักที่ 2-3 (ส32102 = ม.5) — ถ้าไม่ตรงชั้นที่สอน แก้ให้ตรง (หลักที่ 3 = 0 วิชาเลือกหลายชั้น ไม่แตะ)"""
        m = re.fullmatch(r'([ก-ฮ]|I)([23])([1-3])(\d{3})', code or '')
        if not m:
            return code
        want = ('2', str(g)) if g <= 3 else ('3', str(g - 3))
        return code if (m.group(2), m.group(3)) == want else f'{m.group(1)}{want[0]}{want[1]}{m.group(4)}'

    def double_from_note(note):
        """หมายเหตุบอกรูปแบบคาบ: "2 คาบคู่" / "1 คาบเดี่ยว, 2 คาบคู่" → คาบคู่ · มีแต่ "คาบเดี่ยว" → ไม่คู่ · ไม่บอก → None (คงเดิม)"""
        if 'คาบคู่' in note:
            return True
        return False if 'คาบเดี่ยว' in note else None

    def plan_load_import(con, term_id, rows, mode='replace'):
        """เทียบแถวจาก Excel กับรายวิชาเดิม → แผน (เพิ่ม/แก้/ลบ/ข้าม) + คำเตือน · ยังไม่เขียนอะไร
        mode = replace (แทนรายวิชาเดิมทั้งหมด) | update (อัปเดตเฉพาะวิชาในไฟล์ ไม่ลบวิชาอื่น — ไฟล์ของกลุ่มสาระเดียว)"""
        term = term_payload(con, term_id)
        cfg = term['term']['config']
        classes_of = lambda g: [c for c in cfg.get('classes', []) if c.split('/')[0] == str(g)]
        teachers = term['teachers']
        tname = {t['id']: t['name'] for t in teachers}
        plan = dict(add=[], update=[], remove=[], skip=[], fixes=[], warnings=[], notrack=[])

        def find_teacher(raw):
            b = THAI_DUP.sub(r'\1', bare_name(raw))
            if not b:
                return None
            for t in sorted(teachers, key=lambda t: -t['active']):
                if THAI_DUP.sub(r'\1', bare_name(t['name'])) == b:
                    return t['id']
            first = [t for t in teachers if bare_name(t['name']).split(' ')[0] == b.split(' ')[0]]
            return first[0]['id'] if len(first) == 1 else None

        # 1) แถว → รายการ (ข้ามนอกตาราง · รวมแถว "เรียนรวม ม.1-3" เป็นรายการเดียว)
        items, used = [], set()
        for i, r in enumerate(rows):
            if i in used:
                continue
            label = f"{r['code']} {r['name']} ม.{','.join(map(str, r['grades']))}".strip()
            if 'นอกตาราง' in r['note']:
                plan['skip'].append(label); continue
            if not r['grades'] or r['pw'] <= 0:
                plan['warnings'].append(f"ข้าม {label} (ชีต {r['sheet']} แถว {r['row']}): ไม่มีชั้นหรือจำนวนคาบ"); continue
            m = re.search(r'เรียนรวม\s*ม\.?\s*(\d)\s*[-–]\s*(\d)', r['note'])
            if m:
                lo, hi = int(m.group(1)), int(m.group(2))
                base = re.sub(r'[\s\d]+$', '', r['name'])
                grp = [i] + [j for j in range(i + 1, len(rows)) if rows[j]['sheet'] == r['sheet'] and j not in used
                             and re.sub(r'[\s\d]+$', '', rows[j]['name']) == base and all(lo <= g <= hi for g in rows[j]['grades'])
                             and 'นอกตาราง' not in rows[j]['note']]
                used.update(grp)
                rs = [rows[j] for j in grp]
                codes = []
                for x in rs:
                    fc = fix_code(x['code'], x['grades'][0]) if x['code'] and len(x['grades']) == 1 else x['code']
                    if fc != x['code']:
                        plan['fixes'].append(f"{x['code']} {x['name']} ม.{x['grades'][0]} → {fc}")
                    if fc:
                        codes.append(fc)
                items.append(dict(code='', title=base, classes=[c for g in range(lo, hi + 1) for c in classes_of(g)],
                                  pw=max(x['pw'] for x in rs), teacher=next((x['teacher'] for x in rs if x['teacher']), ''),
                                  note=f"เรียนรวม ม.{lo}-{hi} ({', '.join(codes)})", name=base, raw=r))
                continue
            code = r['code']
            if code and len(r['grades']) == 1:
                fc = fix_code(code, r['grades'][0])
                if fc != code:
                    plan['fixes'].append(f"{code} {r['name']} ม.{r['grades'][0]} → {fc}")
                    code = fc
            cls = [c for g in r['grades'] for c in classes_of(g)]
            if not cls:
                plan['warnings'].append(f"ข้าม {label}: ภาคเรียนนี้ไม่มีชั้นนี้"); continue
            items.append(dict(code=code, title='' if code else r['name'], classes=cls, pw=r['pw'], teacher=r['teacher'],
                              note=r['note'], name=r['name'], raw=r, double=double_from_note(r['note'])))

        # 2) ครู + กลุ่ม (วิชาเดียวกัน ชั้นเดียวกัน หลายครู = นักเรียนแยกกลุ่มเรียนพร้อมกัน)
        key = lambda code, title, classes: (code or '#' + title, tuple(sorted(classes)))
        groups = {}
        for it in items:
            it['tid'] = find_teacher(it['teacher']) if it['teacher'] else None
            if it['teacher'] and not it['tid']:
                plan['warnings'].append(f"ไม่พบครู \"{it['teacher']}\" ในระบบ ({it['code'] or it['title']}) — ใช้ครูเดิม/ยังไม่กำหนดครู")
            groups.setdefault(key(it['code'], it['title'], it['classes']), []).append(it)

        # 3) จับคู่กับรายวิชาเดิม (คีย์เดียวกัน · ครูเดียวกันก่อน)
        old = [l for l in term['lessons'] if l['kind'] == 'subject']
        pool = {}
        for l in old:
            pool.setdefault(key(l['code'], l['title'], l['classes']), []).append(l)
        cur = load_curriculum() or {'grades': {}}
        members = {g: {t['abbr']: {s['code'] for s in t.get('term1', [])} | {s['next'] for s in t.get('term1', []) if s.get('next')}
                       | {s['code'] for s in t.get('term2_only', [])} for t in info.get('tracks', [])}
                   for g, info in cur['grades'].items()}
        ctracks = {c: list(v) for c, v in (cfg.get('tracks') or {}).items()}
        for k, its in groups.items():
            cands = list(pool.get(k, []))
            for gi, it in enumerate(its):
                o = next((l for l in cands if it['tid'] and it['tid'] in l['teacher_ids']), cands[0] if cands else None)
                if o:
                    cands.remove(o)
                tids = [it['tid']] if it['tid'] else (list(o['teacher_ids']) if o else [])
                if len(its) > 1 and o and len(o['teacher_ids']) > 1 and not it['tid']:
                    tids = []
                track = o['track'] if o else ''
                if len(its) > 1 and not track:                     # กลุ่มแยกเรียน → สาย "กลุ่ม n" ของห้อง
                    taken = {t for c in it['classes'] for t in ctracks.get(c, [])} | {x.get('track') for x in its}
                    n = 1
                    while f'กลุ่ม {n}' in taken:
                        n += 1
                    track = f'กลุ่ม {n}'
                    for c in it['classes']:
                        ctracks.setdefault(c, []).append(track)
                elif not o and it['code'] and len(it['classes']) == 1 and 'ทั้งห้อง' not in it['note']:
                    g = it['classes'][0].split('/')[0]
                    trs = members.get(g, {})
                    conf = [a for a in ctracks.get(it['classes'][0], []) if a in trs]      # สายที่ห้องเปิดจริง (เช่น ม.4 ไม่มี SPP)
                    inside = [a for a, codes in trs.items() if it['code'] in codes and a in conf]
                    if 0 < len(inside) < len(conf):
                        track = ','.join(inside)
                it['track'] = track
                note = it['note'] if it['note'] or not o else (o['note'] if o['note'] != 'ยังไม่กำหนดครู' else '')
                if not tids:
                    note = (note + ' · ' if note else '') + 'ยังไม่กำหนดครู'
                lab = f"{it['code'] or it['title']} {it['name'] if it['code'] else ''} {', '.join('ม.' + c.split('/')[0] for c in it['classes'])}".replace('  ', ' ')
                new = dict(code=it['code'], title=it['title'], classes=it['classes'], track=track, teacher_ids=tids,
                           per_week=it['pw'], note=note, name=it['name'], label=lab, double=it.get('double'),
                           teachers=', '.join(tname.get(t, '?').split(' ')[0] for t in tids) or '-')
                if not tids:
                    plan['warnings'].append(f'{lab}: ยังไม่มีครูผู้สอน (จัดอัตโนมัติจะข้ามวิชานี้)')
                elif any(not next((t for t in teachers if t['id'] == x), {}).get('active', 1) for x in tids):
                    plan['warnings'].append(f"{lab}: {kru(new['teachers'])} ย้ายออกแล้ว — ใช้ปุ่ม \"โอนวิชา\" ในเงื่อนไขครู")
                if not o and not track and it['code'][3:4] in ('0', '2') and any(ctracks.get(c) for c in it['classes']):
                    plan['notrack'].append(lab)                    # วิชาเลือก/เพิ่มเติมในห้องที่แยกสาย — ยังเรียนทั้งห้อง
                if o:
                    ch = []
                    if o['per_week'] != new['per_week']:
                        ch.append(f"คาบ {o['per_week']}→{new['per_week']}")
                    if sorted(o['teacher_ids']) != sorted(tids):
                        ch.append(f"ครู {', '.join(tname.get(t, '?').split(' ')[0] for t in o['teacher_ids']) or '-'}→{new['teachers']}")
                    if (o['track'] or '') != track:
                        ch.append(f"สาย → {track or 'ทั้งห้อง'}")
                    if new['double'] is not None and new['double'] != bool((o['options'] or {}).get('double')):
                        ch.append('→ คาบคู่' if new['double'] else '→ คาบเดี่ยว')
                    new.update(id=o['id'], changes=ch, slots=len(o['slots']))
                    plan['update'].append(new)
                else:
                    plan['add'].append(new)
            for l in (cands if mode == 'replace' else []):
                plan['remove'].append(dict(id=l['id'], label=f"{l['code'] or l['title']} {', '.join('ม.' + c.split('/')[0] for c in l['classes'])}",
                                           teachers=', '.join(tname.get(t, '?').split(' ')[0] for t in l['teacher_ids']) or '-', slots=len(l['slots'])))
            pool.pop(k, None)
        for ls in (pool.values() if mode == 'replace' else []):   # รายวิชาเดิมที่ไม่มีในไฟล์
            for l in ls:
                plan['remove'].append(dict(id=l['id'], label=f"{l['code'] or l['title']} {', '.join('ม.' + c.split('/')[0] for c in l['classes'])}",
                                           teachers=', '.join(tname.get(t, '?').split(' ')[0] for t in l['teacher_ids']) or '-', slots=len(l['slots'])))
        plan['tracks'] = {c: v for c, v in ctracks.items() if v != (cfg.get('tracks') or {}).get(c)}
        plan['file_areas'] = sorted({r['code'][0] for r in rows if r['code']})                 # กลุ่มสาระที่มีในไฟล์ (อักษรนำรหัส)
        plan['term_areas'] = sorted({l['code'][0] for l in old if l['code']})
        plan['mode'] = mode
        return plan

    @app.post('/api/tt/terms/<int:term_id>/import-load')
    @tt_edit_required
    def tt_import_load(term_id):
        """อัปโหลดแบบสำรวจภาระงานสอน (.xlsx) → apply=0 ดูแผน / apply=1 นำเข้าแทนรายวิชาเดิม"""
        f = request.files.get('file')
        if not f or not f.filename.lower().endswith('.xlsx'):
            return jsonify(success=False, message='เลือกไฟล์ Excel (.xlsx)'), 400
        try:
            rows = read_load_xlsx(f)
        except Exception as e:
            return jsonify(success=False, message=f'เปิดไฟล์ไม่ได้: {e}'), 400
        if not rows:
            return jsonify(success=False, message='ไม่พบตารางรายวิชาในไฟล์ (ต้องมีหัวคอลัมน์ รหัสวิชา / ชั้น / คาบ / ครูผู้สอน)'), 400
        with get_db() as con:
            if not con.execute('SELECT 1 FROM tt_terms WHERE id=?', (term_id,)).fetchone():
                return jsonify(success=False, message='ไม่พบภาคเรียน'), 404
            mode = 'update' if request.form.get('mode') == 'update' else 'replace'
            plan = plan_load_import(con, term_id, rows, mode)
            if request.form.get('apply') != '1':
                return jsonify(success=True, plan=plan, rows=len(rows))
            for x in plan['remove']:
                con.execute('DELETE FROM tt_slots WHERE lesson_id=?', (x['id'],))
                con.execute('DELETE FROM tt_lessons WHERE id=?', (x['id'],))
            for x in plan['update'] + plan['add']:
                if x['code']:
                    save_subject_name(con, x['code'], x['name'])
                vals = (x['code'], x['title'], json.dumps(x['classes']), x['track'], json.dumps(x['teacher_ids']), x['per_week'], x['note'])
                if x.get('id'):
                    opts = jl(con.execute('SELECT options FROM tt_lessons WHERE id=?', (x['id'],)).fetchone()['options'], {}) or {}
                    if x.get('double') is True:                    # หมายเหตุ "คาบคู่" / "คาบเดี่ยว" → ตั้งตาม · ไม่บอก → คงเดิม
                        opts['double'] = True
                    elif x.get('double') is False:
                        opts.pop('double', None)
                    con.execute('UPDATE tt_lessons SET code=?, title=?, classes=?, track=?, teacher_ids=?, per_week=?, note=?, options=? WHERE id=?',
                                (*vals, json.dumps(opts, ensure_ascii=False), x['id']))
                    extra = con.execute('SELECT id FROM tt_slots WHERE lesson_id=? ORDER BY locked, day DESC, period DESC', (x['id'],)).fetchall()
                    for s in extra[:max(0, len(extra) - x['per_week'])]:     # คาบลด → ตัดช่องส่วนเกิน (ไม่ล็อกก่อน)
                        con.execute('DELETE FROM tt_slots WHERE id=?', (s['id'],))
                else:
                    con.execute("""INSERT INTO tt_lessons (term_id, code, title, kind, classes, track, teacher_ids, per_week, note, options)
                                   VALUES (?,?,?,'subject',?,?,?,?,?,?)""", (term_id, *vals, json.dumps({'double': True} if x.get('double') else {})))
            if plan['tracks']:
                row = con.execute('SELECT config FROM tt_terms WHERE id=?', (term_id,)).fetchone()
                cfg = jl(row['config'], {})
                cfg['tracks'] = dict(cfg.get('tracks') or {}, **plan['tracks'])
                con.execute('UPDATE tt_terms SET config=? WHERE id=?', (json.dumps(cfg, ensure_ascii=False), term_id))
        return jsonify(success=True, plan=plan,
                       message=f"นำเข้าแล้ว: เพิ่ม {len(plan['add'])} · แก้ {len(plan['update'])} · ลบ {len(plan['remove'])} รายวิชา")

    # ═════════════ ขั้นที่ 3: ร่างภาคเรียนถัดไป + บันทึกผลจัดอัตโนมัติ ═════════════
    def next_code(code):
        """รหัสภาคเรียนถัดไปตามธรรมเนียม: เลขท้ายคี่ +1 (ท21101→ท21102, พ30209→พ30210)"""
        m = re.fullmatch(r'([ก-ฮI])(\d{5})', code or '')
        if not m or int(m.group(2)) % 2 == 0:
            return None
        return f'{m.group(1)}{int(m.group(2)) + 1:05d}'

    def base_name(n):
        return re.sub(r'[\s\d()]+$', '', re.sub(r'\s+', '', n or ''))[:6]

    @app.post('/api/tt/terms/<int:term_id>/draft-next')
    @tt_edit_required
    def tt_draft_next(term_id):
        """สร้างภาคเรียนถัดไปจากภาคเรียนนี้: วิชาเลื่อนรหัสตามโครงสร้างหลักสูตร ครู/ชั้น/สาย/เงื่อนไขเดิม
        กิจกรรมทั้งโรงเรียน (ชุมนุม ลูกเสือ บำเพ็ญฯ ประชุม) คงช่องเดิม + ล็อก / อย่างอื่นรอจัด"""
        b = request.get_json() or {}
        name = str(b.get('name') or '').strip()
        if not re.fullmatch(r'[12]/25\d\d', name):
            return jsonify(success=False, message='ชื่อภาคเรียนต้องเป็นรูปแบบ 2/2569'), 400
        cur = load_curriculum() or {'grades': {}}
        with get_db() as con:
            src = term_payload(con, term_id)
            if not src:
                return jsonify(success=False, message='ไม่พบภาคเรียนต้นทาง'), 404
            if con.execute('SELECT 1 FROM tt_terms WHERE name=?', (name,)).fetchone():
                return jsonify(success=False, message=f'มีภาคเรียน {name} อยู่แล้ว (ลบก่อนถ้าจะร่างใหม่)'), 409

            def grade_maps(g):
                t1, t2 = {}, {}
                for t in cur['grades'].get(str(g), {}).get('tracks', []):
                    for s in t.get('term1', []):
                        t1.setdefault(s['code'], s)
                        if s.get('next'):
                            t2.setdefault(s['next'], dict(code=s['next'], name=s.get('next_name'), hours=s.get('next_hours')))
                    for s in t.get('term2_only', []):
                        t2.setdefault(s['code'], s)
                return t1, t2

            teacher_name = {t['id']: t['name'] for t in src['teachers']}
            rep = dict(check_code=[], changed=[], no_teacher=[], ended=[], uncovered={}, merged=[])
            out = {}          # key → lesson ใหม่ (รวมรายการซ้ำ)
            for l in src['lessons']:
                if (l['options'] or {}).get('supervise'):          # ครูดูแลซ่อมเสริมผูกกับตารางเทอมนั้น — ไม่ยกไป
                    continue
                classes, g = l['classes'], (int(l['classes'][0].split('/')[0]) if l['classes'] else None)
                who = ', '.join(teacher_name.get(t, '') for t in l['teacher_ids'])
                cls_txt = ', '.join('ม.' + c.split('/')[0] for c in classes)
                if l['kind'] != 'subject' or not l['code']:
                    fixed = bool(re.search(r'ชุมนุม|ลูกเสือ|บำเพ็ญ|ประชุม', l['title'] or '')) or bool((l['options'] or {}).get('staff'))
                    key = ('act', l['id'])
                    out[key] = dict(src=l, code=l['code'], title=l['title'], kind=l['kind'], classes=classes,
                                    track=l['track'], teacher_ids=l['teacher_ids'], per_week=l['per_week'],
                                    options=l['options'], slots=[s[:2] for s in l['slots']] if fixed else [])
                    continue
                t1, t2 = grade_maps(g) if g else ({}, {})
                code, e1 = l['code'], None
                basic = bool(re.fullmatch(r'[ก-ฮ]\d{2}1\d{2}', code))
                e1 = t1.get(code)
                nc, how = None, ''
                p1 = next_code(code)
                if not basic and e1 and e1.get('next'):
                    nc, how = e1['next'], 'row'
                elif p1 and p1 in t2:
                    nc, how = p1, 'plus'
                elif e1:
                    rep['ended'].append(f"{code} {e1.get('name') or ''} {cls_txt} ({who})".strip())
                    continue
                else:
                    nc, how = (p1 or code), 'guess'
                info = t2.get(nc, {})
                new_name = info.get('name') or ''
                teacher_ids = list(l['teacher_ids'])
                if nc[0] != code[0]:              # เปลี่ยนกลุ่มสาระ (เช่น ว→ง) = คนละวิชา ไม่ส่งต่อครู
                    teacher_ids = []
                    rep['no_teacher'].append(f"{nc} {new_name} {cls_txt} (แทน {code} ของ{who})")
                elif how == 'row' and e1 and base_name(e1.get('name')) and base_name(new_name) \
                        and base_name(e1.get('name')) != base_name(new_name):
                    rep['changed'].append(f"{code} {e1.get('name')} → {nc} {new_name} {cls_txt} ครูเดิม: {who}")
                if how == 'guess':
                    rep['check_code'].append(f"{code} → {nc} {cls_txt} ({who}) — ไม่พบในโครงสร้างหลักสูตร")
                pw = l['per_week']
                h1, h2 = (e1 or {}).get('hours'), info.get('hours')
                if h1 and h2 and h2 in (20, 40, 60, 80, 100, 120) and round(h1 / 20) == pw:
                    pw = int(h2 // 20)
                key = (nc, tuple(classes), l['track'] or '', tuple(sorted(teacher_ids)) if teacher_ids else ('none', l['id']))
                if key in out:
                    out[key]['per_week'] += pw
                    rep['merged'].append(f"{nc} {cls_txt} ({who}) รวมเป็น {out[key]['per_week']} คาบ")
                else:
                    out[key] = dict(src=l, code=nc, title='', kind='subject', classes=classes, track=l['track'],
                                    teacher_ids=teacher_ids, per_week=pw, options=l['options'], slots=[], name=new_name)
            # วิชาในหลักสูตรภาคเรียนถัดไปที่ยังไม่มีในร่าง (ไม่นับ หน้าที่พลเมือง/สุจริตศึกษา/ศาสนา ที่สอนรวมในกิจกรรม)
            made = {(v['classes'][0].split('/')[0] if v['classes'] else '', v['code']) for v in out.values() if v['code']}
            for g in sorted(cur['grades']):
                _, t2 = grade_maps(g)
                miss = []
                for c, e in t2.items():
                    if (g, c) in made or re.match(r'(หน้าที่พลเมือง|สุจริตศึกษา|ศาสนา)', e.get('name') or ''):
                        continue
                    tr = [t['abbr'] for t in cur['grades'][g]['tracks']
                          if any(s.get('next') == c or s['code'] == c for s in t.get('term1', []) + t.get('term2_only', []))]
                    miss.append(dict(code=c, name=e.get('name') or '', hours=e.get('hours'), grade=int(g),
                                     tracks=tr if len(tr) < len(cur['grades'][g]['tracks']) else []))
                if miss:
                    rep['uncovered'][g] = miss

            cfg = dict(src['term']['config'])
            new_id = con.execute('INSERT INTO tt_terms (name, config, published, note) VALUES (?,?,?,?)',
                                 (name, json.dumps(cfg, ensure_ascii=False), 0,
                                  json.dumps(dict(draft_from=src['term']['name'], report=rep), ensure_ascii=False))).lastrowid
            for v in out.values():
                if v['code']:
                    save_subject_name(con, v['code'], v.get('name') or None) if v.get('name') else None
                    if not con.execute('SELECT 1 FROM tt_subjects WHERE code=?', (v['code'],)).fetchone():
                        con.execute('INSERT INTO tt_subjects (code, name, area) VALUES (?,?,?)', (v['code'], '', AREAS.get(v['code'][0], '')))
                note = 'ยังไม่กำหนดครู' if (v['kind'] == 'subject' and not v['teacher_ids']) else ''
                lid = con.execute("""INSERT INTO tt_lessons (term_id, code, title, kind, classes, track, teacher_ids, per_week, options, note)
                                     VALUES (?,?,?,?,?,?,?,?,?,?)""",
                                  (new_id, v['code'], v['title'], v['kind'], json.dumps(v['classes']), v['track'],
                                   json.dumps(v['teacher_ids']), v['per_week'], json.dumps(v['options'] or {}), note)).lastrowid
                for d, p in v['slots']:
                    con.execute('INSERT OR IGNORE INTO tt_slots (lesson_id, day, period, locked) VALUES (?,?,?,1)', (lid, d, p))
        n_sub = sum(1 for v in out.values() if v['kind'] == 'subject')
        return jsonify(success=True, term_id=new_id, report=rep,
                       message=f'สร้างร่างภาคเรียน {name} แล้ว: รายวิชา {n_sub} รายการ + กิจกรรม {len(out) - n_sub} รายการ')

    @app.post('/api/tt/terms/<int:term_id>/slots-bulk')
    @tt_edit_required
    def tt_slots_bulk(term_id):
        """บันทึกผลจัดอัตโนมัติ: {lessons: {lesson_id: [[d,p],...]}} แทนที่ช่องที่ไม่ได้ล็อกของรายการนั้น"""
        data = (request.get_json(silent=True) or {}).get('lessons') or {}
        try:
            data = {int(lid): [(int(d), int(p)) for d, p in slots] for lid, slots in data.items()}
        except (TypeError, ValueError, AttributeError):
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        with get_db() as con:
            ids = {r['id'] for r in con.execute('SELECT id FROM tt_lessons WHERE term_id=?', (term_id,))}
            n = 0
            for lid, slots in data.items():
                if lid not in ids:
                    continue
                con.execute('DELETE FROM tt_slots WHERE lesson_id=? AND locked=0', (lid,))
                for d, p in slots:
                    if 1 <= d <= 7 and 1 <= p <= 12:
                        con.execute('INSERT OR IGNORE INTO tt_slots (lesson_id, day, period) VALUES (?,?,?)', (lid, d, p))
                        n += 1
        return jsonify(success=True, placed=n)

    @app.post('/api/tt/terms/<int:term_id>/supervision')
    @tt_edit_required
    def tt_supervision(term_id):
        """ครูดูแลคาบซ่อมเสริม (คาบว่างของนักเรียน) {items: [{cls, track, d, p, teacher_id}]}
        แทนชุดเดิมทั้งหมด: ลบรายการ options.supervise ของภาคเรียน แล้วสร้างใหม่ (รายการละ ห้อง+สาย+ครู · ช่องล็อก)"""
        items = (request.get_json(silent=True) or {}).get('items') or []
        with get_db() as con:
            row = con.execute('SELECT config FROM tt_terms WHERE id=?', (term_id,)).fetchone()
            if not row:
                return jsonify(success=False, message='ไม่พบภาคเรียน'), 404
            cfg = jl(row['config'], {})
            nd = len(cfg.get('days') or [1] * 5)
            npr = len([x for x in cfg.get('periods') or [] if not x.get('teacher_only')]) or 7
            known = {r['id'] for r in con.execute('SELECT id FROM tt_teachers')}
            groups = {}
            try:
                for it in items:
                    cls, tr = str(it.get('cls') or ''), re.sub(r'\s+', '', str(it.get('track') or ''))[:60]
                    d, p, tid = int(it['d']), int(it['p']), int(it['teacher_id'])
                    if cls not in cfg.get('classes', []) or not (1 <= d <= nd and 1 <= p <= npr) or tid not in known:
                        raise ValueError
                    groups.setdefault((cls, tr, tid), set()).add((d, p))
            except (TypeError, ValueError, KeyError):
                return jsonify(success=False, message='ข้อมูลครูดูแลไม่ถูกต้อง'), 400
            old = [r['id'] for r in con.execute('SELECT id, options FROM tt_lessons WHERE term_id=?', (term_id,)) if jl(r['options'], {}).get('supervise')]
            for lid in old:
                con.execute('DELETE FROM tt_slots WHERE lesson_id=?', (lid,))
                con.execute('DELETE FROM tt_lessons WHERE id=?', (lid,))
            n = 0
            for (cls, tr, tid), slots in groups.items():
                lid = con.execute("""INSERT INTO tt_lessons (term_id, code, title, kind, classes, track, teacher_ids, per_week, options, note)
                                     VALUES (?, '', 'ซ่อมเสริม', 'activity', ?, ?, ?, ?, ?, '')""",
                                  (term_id, json.dumps([cls]), tr, json.dumps([tid]), len(slots), json.dumps({'supervise': True}))).lastrowid
                for d, p in sorted(slots):
                    con.execute('INSERT INTO tt_slots (lesson_id, day, period, locked) VALUES (?,?,?,1)', (lid, d, p))
                    n += 1
        return jsonify(success=True, slots=n, message=f'จัดครูดูแลซ่อมเสริมแล้ว {n} คาบ' if n else 'ล้างครูดูแลซ่อมเสริมแล้ว')

    @app.post('/api/tt/terms/<int:term_id>/lesson-options')
    @tt_edit_required
    def tt_lesson_options(term_id):
        """ตั้งคาบคู่หลายรายการพร้อมกัน {lessons: {lesson_id: {double: true|false}}} (เช่น แลปวิทยาศาสตร์)"""
        data = (request.get_json(silent=True) or {}).get('lessons')
        try:
            data = {int(k): bool((v or {}).get('double')) for k, v in (data or {}).items()}
        except (TypeError, ValueError, AttributeError):
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        with get_db() as con:
            own = {r['id']: jl(r['options'], {}) for r in con.execute('SELECT id, options FROM tt_lessons WHERE term_id=?', (term_id,))}
            if any(lid not in own for lid in data):
                return jsonify(success=False, message='มีรายการที่ไม่ได้อยู่ในภาคเรียนนี้'), 400
            for lid, dbl in data.items():
                o = dict(own[lid] or {})
                if dbl:
                    o['double'] = True
                else:
                    o.pop('double', None)
                con.execute('UPDATE tt_lessons SET options=? WHERE id=?', (json.dumps(o, ensure_ascii=False), lid))
        return jsonify(success=True, updated=len(data))

    @app.post('/api/tt/terms/<int:term_id>/set-slots')
    @tt_edit_required
    def tt_set_slots(term_id):
        """แทนที่ช่องทั้งหมดของรายการที่ส่งมา {lessons: {lesson_id: [[d,p,locked],...]}} — ล้างตาราง / ย้อนกลับ (ธุรกรรมเดียว)"""
        data = (request.get_json(silent=True) or {}).get('lessons')
        try:
            data = {int(k): [(int(x[0]), int(x[1]), 1 if len(x) > 2 and x[2] else 0) for x in v] for k, v in (data or {}).items()}
        except (TypeError, ValueError, AttributeError, IndexError):
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        with get_db() as con:
            row = con.execute('SELECT config FROM tt_terms WHERE id=?', (term_id,)).fetchone()
            if not row:
                return jsonify(success=False, message='ไม่พบภาคเรียน'), 404
            cfg = jl(row['config'], {})
            nd, np_ = len(cfg.get('days') or [1] * 5), len(cfg.get('periods') or [1] * 7)
            staff = {x['no'] for x in cfg.get('periods') or [] if x.get('teacher_only')}
            own = {r['id']: jl(r['classes'], []) for r in con.execute('SELECT id, classes FROM tt_lessons WHERE term_id=?', (term_id,))}
            if any(lid not in own for lid in data):
                return jsonify(success=False, message='มีรายการที่ไม่ได้อยู่ในภาคเรียนนี้'), 400
            if any(not (1 <= d <= nd and 1 <= p <= np_) or (own[lid] and p in staff) for lid, v in data.items() for d, p, _ in v):
                return jsonify(success=False, message='ช่องไม่ถูกต้อง'), 400
            n = 0
            for lid, v in data.items():
                con.execute('DELETE FROM tt_slots WHERE lesson_id=?', (lid,))
                for d, p, lk in v:
                    n += con.execute('INSERT OR IGNORE INTO tt_slots (lesson_id, day, period, locked) VALUES (?,?,?,?)', (lid, d, p, lk)).rowcount
        return jsonify(success=True, placed=n)

    # ── สอนแทน ─────────────────────────────────────────────
    # คาบที่ต้องหาครูแทน คำนวณในเบราว์เซอร์จาก "ครูไม่มา" + ตารางที่เผยแพร่ · เซิร์ฟเวอร์เก็บแค่บันทึกไม่มา + ผลการจัด
    def absence_dict(r, u=None, editor=False):
        """editable = ผู้ใช้คนนี้แก้/ลบได้ (ผู้มีสิทธิ์จัดตาราง หรือครูที่ฝากสอนเองและยังไม่ผ่านไป)"""
        return dict(r, periods=jl(r['periods'], []),
                    editable=editor or bool(u and r['created_by'] == u['id'] and r['date_to'] >= datetime.date.today().isoformat()))

    def self_absence_error(con, u, a, old=None):
        """ครูทั่วไปฝากสอนของตัวเอง → None = ผ่าน หรือข้อความผิดพลาด (old = บันทึกเดิมเมื่อแก้/ลบ)
        ตอบ 400 ไม่ใช่ 403 — apiFetch แสดง 403 เป็น "สิทธิ์ไม่เพียงพอ" ครูจะไม่เห็นเหตุผล"""
        me = con.execute('SELECT id FROM tt_teachers WHERE user_id=?', (u['id'],)).fetchone()
        if not me:
            return 'บัญชีนี้ยังไม่ได้ผูกกับชื่อครูในตารางสอน (แจ้งแอดมิน)'
        today = datetime.date.today().isoformat()
        if old is not None and (old['created_by'] != u['id'] or old['teacher_id'] != me['id'] or old['date_to'] < today):
            return 'แก้ได้เฉพาะรายการฝากสอนที่คุณบันทึกเองและยังไม่ผ่านไป'
        if a is None:
            return None
        if a['teacher_id'] != me['id']:
            return 'ฝากสอนได้เฉพาะของตัวเอง'
        if a['reason'] not in SELF_REASONS:
            return 'สาเหตุต้องเป็น ' + ' / '.join(SELF_REASONS)
        if a['date_from'] < today:
            return 'ฝากสอนย้อนหลังไม่ได้ (แจ้งผู้จัดตาราง)'
        if a['date_to'] == OPEN_END or (datetime.date.fromisoformat(a['date_to'])
                                         - datetime.date.fromisoformat(a['date_from'])).days >= SELF_MAX_DAYS:
            return f'ฝากสอนได้ครั้งละไม่เกิน {SELF_MAX_DAYS} วัน'
        return None

    def clean_absence(b):
        """→ (ค่า, None) หรือ (None, ข้อความผิดพลาด)"""
        try:
            tid = int(b.get('teacher_id') or 0)
        except (TypeError, ValueError):
            tid = 0
        f, t = str(b.get('date_from') or ''), str(b.get('date_to') or '') or OPEN_END
        if not tid:
            return None, 'เลือกครู'
        if not DATE_RE.match(f) or not DATE_RE.match(t) or f > t:
            return None, 'ช่วงวันที่ไม่ถูกต้อง'
        periods = sorted({int(p) for p in (b.get('periods') or []) if str(p).isdigit() and 1 <= int(p) <= 12})
        return dict(teacher_id=tid, date_from=f, date_to=t, periods=json.dumps(periods),
                    reason=squeeze(b.get('reason'), 40), note=squeeze(b.get('note'), 200)), None

    def drop_orphan_subs(con, tid, f, t):
        """หลังแก้/ลบบันทึกไม่มา: ลบการจัดครูแทนของครูคนนี้ในช่วงนั้นที่ไม่มีบันทึกไม่มารองรับแล้ว"""
        spans = [(r['date_from'], r['date_to'], jl(r['periods'], [])) for r in con.execute(
            'SELECT * FROM tt_absences WHERE teacher_id=? AND date_from<=? AND date_to>=?', (tid, t, f))]
        n = 0
        for s in con.execute('SELECT id, date, period FROM tt_subs WHERE absent_id=? AND date BETWEEN ? AND ?',
                             (tid, f, t)).fetchall():
            if not any(a <= s['date'] <= b and (not ps or s['period'] in ps) for a, b, ps in spans):
                con.execute('DELETE FROM tt_subs WHERE id=?', (s['id'],))
                n += 1
        return n

    def drop_duties_of(con, a):
        """ครูที่ไม่มา ไปสอนแทนห้องอื่นไม่ได้ → ลบคาบที่ครูคนนี้รับสอนแทนไว้ (รออนุมัติ/อนุมัติแล้ว) ในช่วงที่ไม่มา
        + การแลกคาบที่ครูคนนี้ต้องไปสอนคืนในช่วงที่ไม่มา (แลกไม่ได้แล้ว คาบเดิมกลับมาว่าง)"""
        ps = set(jl(a['periods'], []))
        rows = con.execute('SELECT id, period FROM tt_subs WHERE sub_id=? AND date BETWEEN ? AND ?',
                           (a['teacher_id'], a['date_from'], a['date_to'])).fetchall()
        rows += con.execute("""SELECT id, swap_period AS period FROM tt_subs WHERE kind='swap' AND absent_id=?
                               AND swap_date BETWEEN ? AND ?""", (a['teacher_id'], a['date_from'], a['date_to'])).fetchall()
        gone = {r['id'] for r in rows if not ps or r['period'] in ps}
        for i in gone:
            con.execute('DELETE FROM tt_subs WHERE id=?', (i,))
        return len(gone)

    def no_sub_of(con, tid):
        """ครูที่ไม่รับสอนแทน (เช่น มีงานนอก) → เหตุผล หรือ '' · ยังฝากสอนของตัวเอง/ขอแลกคาบของตัวเองได้ตามปกติ"""
        r = con.execute('SELECT constraints FROM tt_teachers WHERE id=?', (tid,)).fetchone()
        return str(jl(r['constraints'], {}).get('no_sub') or '') if r else ''

    @app.put('/api/tt/teachers/no-sub')
    @tt_subs_required
    def tt_teachers_no_sub():
        """ตั้งครูที่ไม่รับสอนแทน {items: [{id, reason}]} — ครูที่ไม่อยู่ในรายการ = รับสอนแทนได้ตามปกติ
        เก็บใน constraints.no_sub (เหตุผล ว่าง = "งานนอก") · คาบที่จัด/กดรับไว้ก่อนแล้วไม่ลบ (ผู้จัดสอนแทนเปลี่ยนเอง)"""
        try:
            want = {int(i['id']): squeeze(i.get('reason'), 40) or 'งานนอก' for i in ((request.get_json() or {}).get('items') or [])}
        except (TypeError, ValueError, KeyError, AttributeError):
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        with get_db() as con:
            rows = con.execute('SELECT id, constraints FROM tt_teachers').fetchall()
            if set(want) - {r['id'] for r in rows}:
                return jsonify(success=False, message='ไม่พบครู'), 404
            out = {}
            for r in rows:
                c = jl(r['constraints'], {})
                if c.get('no_sub', '') != want.get(r['id'], ''):
                    if r['id'] in want:
                        c['no_sub'] = want[r['id']]
                    else:
                        c.pop('no_sub', None)
                    con.execute('UPDATE tt_teachers SET constraints=? WHERE id=?', (json.dumps(c, ensure_ascii=False), r['id']))
                if c.get('no_sub'):
                    out[r['id']] = c['no_sub']
        return jsonify(success=True, no_sub=out)

    @app.get('/api/tt/subs')
    @login_required
    def tt_subs_list():
        """ช่วงวันที่ from..to: ครูที่ไม่มา (ที่ทับช่วงนี้) + การจัดครูแทน + วันหยุด — ครูทุกคนดูได้"""
        f, t = request.args.get('from', ''), request.args.get('to', '')
        if not (DATE_RE.match(f) and DATE_RE.match(t)) or f > t:
            return jsonify(success=False, message='ช่วงวันที่ไม่ถูกต้อง'), 400
        u = current_user()
        editor = can_manage_subs(u)
        with get_db() as con:
            absences = [absence_dict(r, u, editor) for r in con.execute(
                'SELECT * FROM tt_absences WHERE date_from<=? AND date_to>=? ORDER BY date_from, id', (t, f))]
            subs = [dict(r) for r in con.execute("""SELECT * FROM tt_subs WHERE date BETWEEN ? AND ?
                                                     OR (kind='swap' AND swap_date BETWEEN ? AND ?) ORDER BY date, period""", (f, t, f, t))]
            holidays = [dict(r) for r in con.execute(
                'SELECT date, name, type, weekday FROM holidays WHERE date BETWEEN ? AND ? ORDER BY date', (f, t))]
            # ชื่อครูทุกคน — ครูที่ย้ายออกแล้วไม่อยู่ในตารางเทอมนี้ แต่ยังมีบันทึกไม่มา/สอนแทนเก่า
            names = {r['id']: r['name'] for r in con.execute('SELECT id, name FROM tt_teachers')}
        return jsonify(absences=absences, subs=subs, holidays=holidays, teacher_names=names)

    @app.get('/api/tt/today')
    @login_required
    def tt_today():
        """หน้าแรก: คาบสอนแทนของฉัน (วันนี้ + วันเรียนถัดไป · รวมที่รออนุมัติ) + จำนวนคาบที่ยังไม่มีครูรับ (ชวนกดรับ)
        แอดมินได้สรุปการจัดครูแทนของวันนี้ด้วย · ?date= วันที่ตามเครื่องผู้ใช้ (ไม่ส่ง = วันนี้ของเซิร์ฟเวอร์)"""
        u = current_user()
        d = request.args.get('date', '')
        if not DATE_RE.match(d):
            d = datetime.date.today().isoformat()
        s = get_settings()
        with get_db() as con:
            nxt = next_school_day(d, con)
            me = con.execute('SELECT id FROM tt_teachers WHERE user_id=?', (u['id'],)).fetchone()
            mine, swap_offers = [], []
            if me:
                names = {r['id']: r['name'] for r in con.execute('SELECT id, name FROM tt_teachers')}
                def slot_time(day, p):
                    term = term_for_date(con, day, s)
                    t = {x['no']: x for x in jl(term['config'], {}).get('periods', [])}.get(p) if term else None
                    return f"{t['start']}-{t['end']}" if t else ''
                for r in con.execute('SELECT * FROM tt_subs WHERE sub_id=? AND date IN (?,?) ORDER BY date, period',
                                     (me['id'], d, nxt)).fetchall():
                    mine.append(dict(date=r['date'], period=r['period'], time=slot_time(r['date'], r['period']),
                                     class_label=r['class_label'], subject=r['subject'], note=r['note'],
                                     absent=names.get(r['absent_id'], ''), status=r['status'], kind=r['kind'] or 'sub'))
                # แลกคาบ: วันที่ฉันต้องไปสอนคาบของครูคู่แลกคืน (หลังครูคู่แลกยืนยันแล้ว)
                for r in con.execute("""SELECT * FROM tt_subs WHERE kind='swap' AND absent_id=? AND status<>'offer'
                                        AND swap_date IN (?,?)""", (me['id'], d, nxt)).fetchall():
                    mine.append(dict(date=r['swap_date'], period=r['swap_period'], time=slot_time(r['swap_date'], r['swap_period']),
                                     class_label=r['swap_class_label'], subject=r['swap_subject'], note='สอนคืน (แลกคาบ)',
                                     absent=names.get(r['sub_id'], ''), status=r['status'], kind='payback'))
                mine.sort(key=lambda x: (x['date'], x['period']))
                swap_offers = [dict(date=r['date'], period=r['period'], subject=r['subject'], class_label=r['class_label'],
                                    absent=names.get(r['absent_id'], '')) for r in con.execute(
                    "SELECT * FROM tt_subs WHERE kind='swap' AND status='offer' AND sub_id=? AND date>=? ORDER BY date, period",
                    (me['id'], d))]
            summary = day_summary(con, d, s) if can_manage_subs(u) else None
            open_needs = []
            if me and not no_sub_of(con, me['id']):
                for day in (d, nxt):
                    sm = summary if summary and day == d else day_summary(con, day, s)
                    if sm['term'] and published(con, sm['term']['id']):
                        open_needs += [day for n in sm['needs'] if not n['status']]
        return jsonify(date=d, next=nxt, mine=mine, summary=summary, swap_offers=swap_offers,
                       open_today=open_needs.count(d), open_next=open_needs.count(nxt))

    @app.post('/api/tt/absences')
    @login_required
    def tt_absence_create():
        """บันทึกครูไม่มา — ผู้จัดสอนแทนบันทึกให้ใครก็ได้ · ครูทั่วไป "ฝากสอน" ของตัวเอง (self_absence_error)"""
        a, err = clean_absence(request.get_json() or {})
        if err:
            return jsonify(success=False, message=err), 400
        u = current_user()
        editor = can_manage_subs(u)
        with get_db() as con:
            if not editor and (err := self_absence_error(con, u, a)):
                return jsonify(success=False, message=err), 400
            if not con.execute('SELECT 1 FROM tt_teachers WHERE id=?', (a['teacher_id'],)).fetchone():
                return jsonify(success=False, message='ไม่พบครู'), 404
            aid = con.execute("""INSERT INTO tt_absences (teacher_id, date_from, date_to, periods, reason, note, created_by)
                                 VALUES (:teacher_id, :date_from, :date_to, :periods, :reason, :note, :by)""",
                              dict(a, by=u['id'])).lastrowid
            removed = drop_duties_of(con, a)
            r = con.execute('SELECT * FROM tt_absences WHERE id=?', (aid,)).fetchone()
        return jsonify(success=True, absence=absence_dict(r, u, editor), removed_subs=removed)

    @app.put('/api/tt/absences/<int:aid>')
    @login_required
    def tt_absence_update(aid):
        a, err = clean_absence(request.get_json() or {})
        if err:
            return jsonify(success=False, message=err), 400
        u = current_user()
        editor = can_manage_subs(u)
        with get_db() as con:
            old = con.execute('SELECT * FROM tt_absences WHERE id=?', (aid,)).fetchone()
            if not old:
                return jsonify(success=False, message='ไม่พบบันทึก'), 404
            if not editor and (err := self_absence_error(con, u, a, old)):
                return jsonify(success=False, message=err), 400
            if not con.execute('SELECT 1 FROM tt_teachers WHERE id=?', (a['teacher_id'],)).fetchone():
                return jsonify(success=False, message='ไม่พบครู'), 404
            con.execute("""UPDATE tt_absences SET teacher_id=:teacher_id, date_from=:date_from, date_to=:date_to,
                           periods=:periods, reason=:reason, note=:note WHERE id=:id""", dict(a, id=aid))
            removed = drop_orphan_subs(con, old['teacher_id'], old['date_from'], old['date_to']) + drop_duties_of(con, a)
            r = con.execute('SELECT * FROM tt_absences WHERE id=?', (aid,)).fetchone()
        return jsonify(success=True, absence=absence_dict(r, u, editor), removed_subs=removed)

    @app.delete('/api/tt/absences/<int:aid>')
    @login_required
    def tt_absence_delete(aid):
        u = current_user()
        with get_db() as con:
            old = con.execute('SELECT * FROM tt_absences WHERE id=?', (aid,)).fetchone()
            if not old:
                return jsonify(success=False, message='ไม่พบบันทึก'), 404
            if not can_manage_subs(u) and (err := self_absence_error(con, u, None, old)):
                return jsonify(success=False, message=err), 400
            con.execute('DELETE FROM tt_absences WHERE id=?', (aid,))
            removed = drop_orphan_subs(con, old['teacher_id'], old['date_from'], old['date_to'])
        return jsonify(success=True, removed_subs=removed)

    @app.post('/api/tt/subs')
    @tt_subs_required
    def tt_subs_save():
        """บันทึกการจัดครูแทนของ 1 วัน
        {date, items: [{period, lesson_id, absent_id, sub_id | null, subject, class_label, note}], clear: [{period, lesson_id}]}
        sub_id ว่าง = ตัดสินใจไม่ใช้ครูแทน (note เช่น มอบงาน / รวมห้อง) · ครูคนเดียวสอนแทน 2 ห้องคาบเดียวกันไม่ได้"""
        b = request.get_json() or {}
        d = str(b.get('date') or '')
        if not DATE_RE.match(d):
            return jsonify(success=False, message='วันที่ไม่ถูกต้อง'), 400
        try:
            clear = {(int(c['period']), int(c['lesson_id'])) for c in (b.get('clear') or [])}
            items = [dict(period=int(i['period']), lesson_id=int(i['lesson_id']), absent_id=int(i['absent_id']),
                          sub_id=int(i.get('sub_id') or 0) or None, subject=squeeze(i.get('subject'), 30),
                          class_label=squeeze(i.get('class_label'), 40), note=squeeze(i.get('note'), 100))
                     for i in (b.get('items') or [])]
        except (TypeError, ValueError, KeyError):
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        with get_db() as con:
            # ตรวจก่อนเขียน (return กลางคันใน with = commit ครึ่ง ๆ)
            old = {(r['period'], r['lesson_id']): r['sub_id'] for r in con.execute(
                'SELECT period, lesson_id, sub_id FROM tt_subs WHERE date=?', (d,))}
            for i in items:
                if i['sub_id'] and i['sub_id'] != old.get((i['period'], i['lesson_id'])) and (ns := no_sub_of(con, i['sub_id'])):
                    name = con.execute('SELECT name FROM tt_teachers WHERE id=?', (i['sub_id'],)).fetchone()['name']
                    return jsonify(success=False, message=f'{kru(name.split(" ")[0])}ไม่รับสอนแทน ({ns})'), 409
            final = dict(old)
            for k in clear:
                final.pop(k, None)
            for i in items:
                final[(i['period'], i['lesson_id'])] = i['sub_id']
            seen = set()
            for (p, _), sid in final.items():
                if sid and (p, sid) in seen:
                    name = (con.execute('SELECT name FROM tt_teachers WHERE id=?', (sid,)).fetchone() or {'name': ''})['name']
                    return jsonify(success=False, message=f'{kru(name.split(" ")[0])} ถูกจัดสอนแทน 2 ห้องในคาบ {p}'), 409
                seen.add((p, sid))
            for p, lid in clear:
                con.execute('DELETE FROM tt_subs WHERE date=? AND period=? AND lesson_id=?', (d, p, lid))
            by = current_user()['full_name']             # ผู้จัดสอนแทนเลือกเอง = อนุมัติทันที (รวมกรณีเลือกครูที่กดรับไว้)
            for i in items:
                con.execute("""INSERT INTO tt_subs (date, period, lesson_id, absent_id, sub_id, subject, class_label, note, updated_at,
                                                    status, approved_by)
                               VALUES (:date, :period, :lesson_id, :absent_id, :sub_id, :subject, :class_label, :note, datetime('now','localtime'),
                                       'approved', :by)
                               ON CONFLICT(date, period, lesson_id) DO UPDATE SET absent_id=excluded.absent_id,
                                 subject=excluded.subject, class_label=excluded.class_label,
                                 note=excluded.note, updated_at=excluded.updated_at, status='approved',
                                 approved_by=excluded.approved_by,
                                 kind=CASE WHEN tt_subs.sub_id IS excluded.sub_id THEN tt_subs.kind ELSE 'sub' END,
                                 swap_date=CASE WHEN tt_subs.sub_id IS excluded.sub_id THEN tt_subs.swap_date END,
                                 swap_period=CASE WHEN tt_subs.sub_id IS excluded.sub_id THEN tt_subs.swap_period END,
                                 swap_lesson_id=CASE WHEN tt_subs.sub_id IS excluded.sub_id THEN tt_subs.swap_lesson_id END,
                                 sub_id=excluded.sub_id""", dict(i, date=d, by=by))
            subs = [dict(r) for r in con.execute('SELECT * FROM tt_subs WHERE date=? ORDER BY period', (d,))]
        return jsonify(success=True, subs=subs)

    # ── ครูกดรับสอนแทนเอง → รออนุมัติ ──────────────────────
    def published(con, term_id):
        r = con.execute('SELECT published FROM tt_terms WHERE id=?', (term_id,)).fetchone()
        return bool(r and r['published'])

    def sub_target(b):
        """{date, period, lesson_id} → (date, period, lesson_id) หรือ None"""
        try:
            d, p, lid = str(b.get('date') or ''), int(b.get('period')), int(b.get('lesson_id'))
        except (TypeError, ValueError):
            return None
        return (d, p, lid) if DATE_RE.match(d) else None

    def teacher_busy(con, tid, d, p, skip_id=None):
        """ครู tid ไม่ว่างวันที่ d คาบ p → เหตุผล หรือ None (มีสอน / ไม่มา / สอนแทนห้องอื่น / สอนคืนจากการแลกคาบ)"""
        term = term_for_date(con, d, get_settings())
        wd = tt_day(con, d)
        if term:
            for r in con.execute("""SELECT l.code, l.title, l.teacher_ids FROM tt_lessons l JOIN tt_slots s ON s.lesson_id=l.id
                                    WHERE l.term_id=? AND s.day=? AND s.period=?""", (term['id'], wd, p)):
                if tid in jl(r['teacher_ids'], []):
                    return f"มีสอน {r['code'] or r['title']}"
        for a in con.execute('SELECT periods FROM tt_absences WHERE teacher_id=? AND date_from<=? AND date_to>=?', (tid, d, d)):
            ps = jl(a['periods'], [])
            if not ps or p in ps:
                return 'มีบันทึกไม่มา'
        if con.execute('SELECT 1 FROM tt_subs WHERE date=? AND period=? AND sub_id=? AND id IS NOT ?', (d, p, tid, skip_id)).fetchone():
            return 'สอนแทนห้องอื่นแล้ว'
        if con.execute("SELECT 1 FROM tt_subs WHERE kind='swap' AND swap_date=? AND swap_period=? AND absent_id=? AND id IS NOT ?",
                       (d, p, tid, skip_id)).fetchone():
            return 'สอนคืนจากการแลกคาบ'
        return None

    def day_subs(con, d):
        return [dict(r) for r in con.execute('SELECT * FROM tt_subs WHERE date=? ORDER BY period', (d,))]

    @app.post('/api/tt/subs/volunteer')
    @login_required
    def tt_sub_volunteer():
        """ครูกดรับสอนแทน 1 คาบ {date, period, lesson_id, subject?, class_label?} — คนแรกที่กดได้ (รออนุมัติ)
        ตรวจ: คาบนั้นยังต้องการครูแทนและยังไม่มีใครรับ · ครูว่าง (ไม่มีสอน/ไม่ได้ลา/ไม่ได้รับห้องอื่นคาบเดียวกัน)"""
        b = request.get_json() or {}
        tg = sub_target(b)
        if not tg:
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        d, p, lid = tg
        if d < datetime.date.today().isoformat():
            return jsonify(success=False, message='วันนี้ผ่านไปแล้ว รับสอนแทนย้อนหลังไม่ได้'), 400
        u = current_user()
        with get_db() as con:
            me = con.execute('SELECT id FROM tt_teachers WHERE user_id=?', (u['id'],)).fetchone()
            if not me:
                return jsonify(success=False, message='บัญชีนี้ยังไม่ได้ผูกกับชื่อครูในตารางสอน (แจ้งแอดมิน)'), 400
            me = me['id']
            if (ns := no_sub_of(con, me)):
                return jsonify(success=False, message=f'คุณอยู่ในรายชื่อครูไม่รับสอนแทน ({ns}) — แจ้งผู้จัดสอนแทนถ้าจะรับ'), 409
            sm = day_summary(con, d, get_settings())
            need = next((n for n in sm['needs'] if n['period'] == p and n['lesson_id'] == lid), None)
            if not need or not published(con, sm['term']['id']):
                return jsonify(success=False, message='คาบนี้ไม่ต้องมีครูสอนแทนแล้ว'), 404
            if need['status']:
                who = f"{kru(need['sub'].split(' ')[0])}" if need['sub'] else 'ผู้จัดตาราง (ไม่ใช้ครูแทน)'
                return jsonify(success=False, message=f'คาบนี้มีผู้รับแล้ว: {who}', subs=day_subs(con, d)), 409
            if me in need['absent_ids']:
                return jsonify(success=False, message='คุณมีบันทึกไม่มาในคาบนี้'), 409
            busy = teacher_busy(con, me, d, p)
            if busy:
                msg = {'มีบันทึกไม่มา': 'คุณมีบันทึกไม่มาในคาบนี้', 'สอนแทนห้องอื่นแล้ว': 'คุณรับสอนแทนห้องอื่นในคาบนี้แล้ว'}
                return jsonify(success=False, message=msg.get(busy) or f'คุณ{busy}ในคาบนี้'), 409
            cur = con.execute("""INSERT INTO tt_subs (date, period, lesson_id, absent_id, sub_id, subject, class_label, note,
                                                      status, requested_at, updated_at)
                                  VALUES (?,?,?,?,?,?,?,'','pending',datetime('now','localtime'),datetime('now','localtime'))
                                  ON CONFLICT(date, period, lesson_id) DO NOTHING""",
                              (d, p, lid, min(need['absent_ids']), me, squeeze(b.get('subject'), 30) or need['subject'],
                               squeeze(b.get('class_label'), 40) or need['class_label']))
            if not cur.rowcount:                         # มีคนกดก่อนเสี้ยววินาที
                return jsonify(success=False, message='คาบนี้มีผู้รับแล้ว', subs=day_subs(con, d)), 409
            subs = day_subs(con, d)
        return jsonify(success=True, subs=subs)

    @app.post('/api/tt/subs/withdraw')
    @login_required
    def tt_sub_withdraw():
        """ครูยกเลิกการกดรับของตัวเอง (เฉพาะที่ยังรออนุมัติ) · ครูที่ขอแลกคาบยกเลิกคำขอแลกของตัวเองได้ก่อนอนุมัติ"""
        tg = sub_target(request.get_json() or {})
        if not tg:
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        with get_db() as con:
            me = con.execute('SELECT id FROM tt_teachers WHERE user_id=?', (current_user()['id'],)).fetchone()
            mid = me['id'] if me else -1
            n = con.execute("""DELETE FROM tt_subs WHERE date=? AND period=? AND lesson_id=?
                               AND ((sub_id=? AND status='pending') OR (kind='swap' AND absent_id=? AND status IN ('offer', 'pending')))""",
                            (*tg, mid, mid)).rowcount
            subs = day_subs(con, tg[0])
        if not n:
            return jsonify(success=False, message='ไม่พบคำขอที่ยกเลิกได้ (อาจได้รับอนุมัติแล้ว — แจ้งผู้จัดตาราง)', subs=subs), 404
        return jsonify(success=True, subs=subs)

    # ── แลกคาบ: ครูที่ไม่มาเลือกครูคู่แลก + คาบที่จะสอนคืน → ครูคู่แลกยืนยัน → ผู้จัดสอนแทนอนุมัติ ─────
    @app.post('/api/tt/subs/swap')
    @login_required
    def tt_sub_swap():
        """{date, period, lesson_id, sub_id, swap_date, swap_period, swap_lesson_id} — คาบนี้ของฉัน (ครูที่ไม่มา) ให้ครู sub_id สอน
        แลกกับคาบ swap_* ของครูคนนั้นที่ฉันจะไปสอนคืน → รอครูคู่แลกยืนยัน
        ผู้จัดสอนแทนบันทึกแทนครูที่ไม่มาได้ (absent_id) = การแลกที่ตกลงกันแล้ว อนุมัติทันที ย้อนหลังได้
        ตอบ 400/409 พร้อมเหตุผล (ไม่ใช้ 403 — apiFetch ซ่อนข้อความ)"""
        b = request.get_json() or {}
        tg = sub_target(b)
        try:
            sid, sp, sl = int(b.get('sub_id')), int(b.get('swap_period')), int(b.get('swap_lesson_id'))
        except (TypeError, ValueError):
            tg = None
        sd = str(b.get('swap_date') or '')
        if not tg or not DATE_RE.match(sd):
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        d, p, lid = tg
        today = datetime.date.today().isoformat()
        u = current_user()
        mgr = can_manage_subs(u)
        if not mgr and (d < today or sd < today):
            return jsonify(success=False, message='แลกคาบย้อนหลังไม่ได้'), 400
        if (sd, sp) == (d, p):
            return jsonify(success=False, message='คาบที่สอนคืนต้องเป็นคนละคาบกัน'), 400
        s_ = get_settings()
        with get_db() as con:
            me = con.execute('SELECT id FROM tt_teachers WHERE user_id=?', (u['id'],)).fetchone()
            if not me and not mgr:
                return jsonify(success=False, message='บัญชีนี้ยังไม่ได้ผูกกับชื่อครูในตารางสอน (แจ้งแอดมิน)'), 400
            names = {r['id']: r['name'] for r in con.execute('SELECT id, name FROM tt_teachers')}
            sm = day_summary(con, d, s_)
            need = next((n for n in sm['needs'] if n['period'] == p and n['lesson_id'] == lid), None)
            if not need or not published(con, sm['term']['id']):
                return jsonify(success=False, message='คาบนี้ไม่ต้องมีครูสอนแทนแล้ว'), 404
            if mgr:                                      # ผู้จัดสอนแทนบันทึกแทนครูที่ไม่มา (เลือกได้ถ้าคาบนั้นไม่มาหลายคน)
                try:
                    want = int(b.get('absent_id') or 0)
                except (TypeError, ValueError):
                    want = 0
                me = want if want in need['absent_ids'] else min(need['absent_ids'])
            else:
                me = me['id']
                if me not in need['absent_ids']:
                    return jsonify(success=False, message='แลกได้เฉพาะคาบของตัวเองที่ฝากสอนไว้'), 400
            if sid == me or sid not in names:
                return jsonify(success=False, message='เลือกครูคู่แลก'), 400
            if need['status']:
                return jsonify(success=False, message='คาบนี้มีผู้รับแล้ว', subs=day_subs(con, d)), 409
            first = names[sid].split(' ')[0]
            if (ns := no_sub_of(con, sid)):
                return jsonify(success=False, message=f'{kru(first)}ไม่รับสอนแทน ({ns})'), 409
            if (why := teacher_busy(con, sid, d, p)):
                return jsonify(success=False, message=f'{kru(first)}ไม่ว่างคาบนี้ ({why})'), 409
            # คาบที่จะสอนคืน: คาบสอนของครูคู่แลก ในภาคเรียนที่เผยแพร่ ไม่ใช่วันหยุด และฉันว่าง
            term2 = term_for_date(con, sd, s_)
            wd2 = tt_day(con, sd)
            hol = con.execute("SELECT 1 FROM holidays WHERE date=? AND type='holiday'", (sd,)).fetchone()
            if not term2 or not published(con, term2['id']) or wd2 > 5 or hol:
                return jsonify(success=False, message='วันที่สอนคืนไม่มีการเรียนการสอน'), 400
            l2 = con.execute("""SELECT l.* FROM tt_lessons l JOIN tt_slots s ON s.lesson_id=l.id
                                WHERE l.id=? AND l.term_id=? AND s.day=? AND s.period=?""", (sl, term2['id'], wd2, sp)).fetchone()
            if not l2 or sid not in jl(l2['teacher_ids'], []) or me in jl(l2['teacher_ids'], []) or not jl(l2['classes'], []):
                return jsonify(success=False, message=f'คาบที่สอนคืนต้องเป็นคาบสอนของ{kru(first)}'), 400
            if (why := teacher_busy(con, me, sd, sp)):
                who = f"{kru(names[me].split(' ')[0])}" if mgr else 'คุณ'
                return jsonify(success=False, message=f'{who}ไม่ว่างคาบที่จะสอนคืน ({why})'), 409
            if con.execute("SELECT 1 FROM tt_subs WHERE kind='swap' AND swap_date=? AND swap_period=? AND swap_lesson_id=?",
                           (sd, sp, sl)).fetchone():
                return jsonify(success=False, message='คาบที่สอนคืนนี้ถูกใช้แลกไปแล้ว'), 409
            cfg2 = jl(term2['config'], {})
            one_room = all(c.endswith('/1') for c in cfg2.get('classes', []))
            cls2 = ', '.join('ม.' + (c.split('/')[0] if one_room else c) for c in jl(l2['classes'], []))
            cur = con.execute("""INSERT INTO tt_subs (date, period, lesson_id, absent_id, sub_id, subject, class_label, note, status,
                                                      approved_by, requested_at, updated_at, kind, swap_date, swap_period, swap_lesson_id,
                                                      swap_subject, swap_class_label)
                                 VALUES (?,?,?,?,?,?,?,'',?,?,datetime('now','localtime'),datetime('now','localtime'),
                                         'swap',?,?,?,?,?)
                                 ON CONFLICT(date, period, lesson_id) DO NOTHING""",
                              (d, p, lid, me, sid, need['subject'], need['class_label'],
                               'approved' if mgr else 'offer', u['full_name'] if mgr else '', sd, sp, sl,
                               l2['code'] or l2['title'], cls2))
            if not cur.rowcount:
                return jsonify(success=False, message='คาบนี้มีผู้รับแล้ว', subs=day_subs(con, d)), 409
            subs = day_subs(con, d)
        return jsonify(success=True, subs=subs)

    @app.post('/api/tt/subs/swap/answer')
    @login_required
    def tt_sub_swap_answer():
        """ครูคู่แลกตอบคำขอ {date, period, lesson_id, accept} — ยืนยัน = รอผู้จัดสอนแทนอนุมัติ · ไม่รับ = คาบกลับมาว่าง"""
        b = request.get_json() or {}
        tg = sub_target(b)
        if not tg:
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        with get_db() as con:
            me = con.execute('SELECT id FROM tt_teachers WHERE user_id=?', (current_user()['id'],)).fetchone()
            r = con.execute("""SELECT * FROM tt_subs WHERE date=? AND period=? AND lesson_id=? AND kind='swap' AND status='offer'
                               AND sub_id=?""", (*tg, me['id'] if me else -1)).fetchone()
            if not r:
                return jsonify(success=False, message='ไม่พบคำขอแลกคาบ (อาจถูกยกเลิกแล้ว)', subs=day_subs(con, tg[0])), 404
            if not b.get('accept'):
                con.execute('DELETE FROM tt_subs WHERE id=?', (r['id'],))
                return jsonify(success=True, accepted=False, subs=day_subs(con, tg[0]))
            if (ns := no_sub_of(con, r['sub_id'])):
                return jsonify(success=False, message=f'คุณอยู่ในรายชื่อครูไม่รับสอนแทน ({ns}) — กด "ไม่รับ" ได้'), 409
            if (why := teacher_busy(con, r['sub_id'], r['date'], r['period'], r['id'])):
                return jsonify(success=False, message=f'คุณไม่ว่างคาบนี้แล้ว ({why}) — กด "ไม่รับ" ได้'), 409
            if (why := teacher_busy(con, r['absent_id'], r['swap_date'], r['swap_period'], r['id'])):
                return jsonify(success=False, message=f'ครูที่ขอแลกไม่ว่างคาบที่จะสอนคืนแล้ว ({why})'), 409
            con.execute("UPDATE tt_subs SET status='pending', updated_at=datetime('now','localtime') WHERE id=?", (r['id'],))
            subs = day_subs(con, tg[0])
        return jsonify(success=True, accepted=True, subs=subs)

    @app.post('/api/tt/subs/approve')
    @tt_subs_required
    def tt_sub_approve():
        """อนุมัติคำขอรับสอนแทน {date, items: [{period, lesson_id}]} · ไม่อนุมัติ = ลบผ่าน POST /api/tt/subs (clear)"""
        b = request.get_json() or {}
        d = str(b.get('date') or '')
        if not DATE_RE.match(d):
            return jsonify(success=False, message='วันที่ไม่ถูกต้อง'), 400
        try:
            keys = [(int(i['period']), int(i['lesson_id'])) for i in (b.get('items') or [])]
        except (TypeError, ValueError, KeyError):
            return jsonify(success=False, message='ข้อมูลไม่ถูกต้อง'), 400
        by = current_user()['full_name']
        with get_db() as con:
            n = sum(con.execute("""UPDATE tt_subs SET status='approved', approved_by=?, updated_at=datetime('now','localtime')
                                    WHERE date=? AND period=? AND lesson_id=? AND status='pending'""", (by, d, p, lid)).rowcount
                    for p, lid in keys)
            subs = day_subs(con, d)
        return jsonify(success=True, approved=n, subs=subs)

    # ── รีเซตสถิติสอนแทน (แอดมิน) — ล้างข้อมูลทดลองของภาคเรียน เช่น ก่อนเปิดเทอม / หลังสาธิตในที่ประชุม ──
    def reset_scope(con, term_id):
        """บันทึกครูไม่มาที่เริ่มในช่วงภาคเรียน + การจัดครูแทนในช่วงภาคเรียน → (ช่วงวันที่, absences, จำนวนคาบ) หรือ None
        บันทึกไม่มาที่เริ่มก่อนเปิดภาคเรียน (เช่น ย้ายออก ไม่มีกำหนด) ไม่ลบ"""
        t = con.execute('SELECT name FROM tt_terms WHERE id=?', (term_id,)).fetchone()
        f, e = term_dates(t['name'], get_settings()) if t else ('', '')
        if not f:
            return None
        names = {r['id']: r['name'] for r in con.execute('SELECT id, name FROM tt_teachers')}
        absences = [dict(id=r['id'], teacher=names.get(r['teacher_id'], ''), date_from=r['date_from'], date_to=r['date_to'],
                         reason=r['reason']) for r in con.execute(
            'SELECT * FROM tt_absences WHERE date_from BETWEEN ? AND ? ORDER BY date_from, id', (f, e))]
        n = con.execute('SELECT COUNT(*) FROM tt_subs WHERE date BETWEEN ? AND ?', (f, e)).fetchone()[0]
        return (f, e), absences, n

    @app.get('/api/tt/subs/reset')
    @admin_required
    def tt_subs_reset_preview():
        try:
            tid = int(request.args.get('term_id', ''))
        except ValueError:
            return jsonify(success=False, message='ไม่พบภาคเรียน'), 400
        with get_db() as con:
            sc = reset_scope(con, tid)
        if not sc:
            return jsonify(success=False, message='ภาคเรียนนี้ไม่มีช่วงวันที่ (ตั้งที่หน้าตั้งค่า)'), 400
        (f, e), absences, n = sc
        return jsonify(date_from=f, date_to=e, absences=absences, subs=n)

    @app.post('/api/tt/subs/reset')
    @admin_required
    def tt_subs_reset():
        try:
            tid = int((request.get_json(silent=True) or {}).get('term_id') or 0)
        except (TypeError, ValueError):
            tid = 0
        with get_db() as con:
            sc = reset_scope(con, tid)
            if not sc:
                return jsonify(success=False, message='ไม่พบภาคเรียน'), 400
            (f, e), absences, n = sc
            con.execute('DELETE FROM tt_subs WHERE date BETWEEN ? AND ?', (f, e))
            con.execute('DELETE FROM tt_absences WHERE date_from BETWEEN ? AND ?', (f, e))
        return jsonify(success=True, absences=len(absences), subs=n)
