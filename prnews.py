"""
ประชาสัมพันธ์ (ลงเพจ Facebook โรงเรียน) — ทุกชิ้นต้องผ่านรอง ผอ. ตรวจก่อนลงเพจ

ขั้นตอน
  0. ส่งรูป    ครูที่ไปงาน/ประชุม ส่งรูป + ชื่องาน วันที่ สถานที่ รายละเอียด ให้ผู้รับผิดชอบ (ผู้ลงเพจ) → สถานะ raw
               ผู้รับผิดชอบเลือกรูป เขียนแคปชัน แล้วส่งให้รองตรวจ (ผู้รับผิดชอบเป็นคนแก้เมื่อรองขอแก้)
  1. ส่งตรวจ   ใครก็ได้ที่ล็อกอิน (ครูฝ้ายทำจดหมายข่าว / ครูพรเทพข่าวกิจกรรม) อัปภาพ + ร่างแคปชัน + วันที่อยากลง + ด่วน
  2. ตรวจ      ผู้ตรวจ (ตั้งค่า pr_reviewers = ชื่อผู้ใช้ คั่นด้วยจุลภาค · เริ่มต้น pukkanya) กด อนุมัติ / ขอแก้ + ความเห็น
               แก้ชื่อเรื่อง/แคปชันเองได้ในขั้นเดียว (เป็นฉบับใหม่ ใช้ภาพเดิม เก็บข้อความเดิมไว้ในประวัติ) · ภาพต้องขอแก้
  3. แก้       เจ้าของส่งฉบับใหม่ (ฉบับเดิมเก็บไว้เทียบ) → กลับไปรอตรวจ · แก้หลังอนุมัติแล้ว = ต้องตรวจใหม่
  4. ลงเพจ     ผู้ลงเพจ (แอดมิน + pr_posters) เห็นปุ่มเฉพาะชิ้นที่อนุมัติแล้ว → ดาวน์โหลด/แชร์ภาพ + คัดลอกแคปชัน → วางลิงก์โพสต์กลับ

ระบบไม่โพสต์ลง Facebook เอง (ต้องใช้แอป + โทเคนเพจ) — คนกดโพสต์เอง ระบบล็อกว่าอะไรผ่านรองแล้ว และเก็บประวัติ
ผอ. ดูได้อย่างเดียว ผ่านลิงก์หน้า ผอ. (?key=director_view_key)
การมองเห็น: ครูทั่วไปเห็นเฉพาะเรื่องที่ตัวเองส่ง (บัญชีเดียวกัน) + ข่าวที่ลงเพจแล้ว · ผู้รับผิดชอบ/รอง/แอดมิน/ผอ. เห็นทั้งหมด

ตาราง
  pr_posts    1 ชิ้นข่าว · version = ฉบับล่าสุด · approved_version = ฉบับที่รองอนุมัติ
  pr_images   ภาพรายฉบับ (ภาพย่อในเบราว์เซอร์แล้ว JPEG ≤ 2048 px) · ฉบับใหม่ที่ "ใช้ภาพเดิม" อ้างไฟล์เดิม
  pr_events   ประวัติทุกขั้น ใคร ทำอะไร เมื่อไร
"""
import datetime
import os
import re
import secrets

SCHEMA = """
CREATE TABLE IF NOT EXISTS pr_posts (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    title            TEXT NOT NULL,
    caption          TEXT DEFAULT '',
    want_date        TEXT DEFAULT '',
    urgent           INTEGER DEFAULT 0,
    status           TEXT NOT NULL DEFAULT 'review',   -- review / revise / approved / posted / cancelled
    version          INTEGER NOT NULL DEFAULT 1,
    approved_version INTEGER,
    owner_id         INTEGER,
    owner_name       TEXT DEFAULT '',
    review_note      TEXT DEFAULT '',
    reviewed_by      TEXT DEFAULT '',
    reviewed_at      TEXT,
    posted_by        TEXT DEFAULT '',
    posted_at        TEXT,
    post_url         TEXT DEFAULT '',
    created_at       TEXT,
    updated_at       TEXT
);
CREATE INDEX IF NOT EXISTS idx_pr_posts_status ON pr_posts(status);
CREATE TABLE IF NOT EXISTS pr_images (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id   INTEGER NOT NULL,
    version   INTEGER NOT NULL,
    ord       INTEGER NOT NULL DEFAULT 0,
    file      TEXT NOT NULL,
    name      TEXT DEFAULT '',
    size      INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_pr_images_post ON pr_images(post_id, version);
CREATE TABLE IF NOT EXISTS pr_events (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id  INTEGER NOT NULL,
    at       TEXT,
    by_name  TEXT DEFAULT '',
    action   TEXT NOT NULL,          -- raw_submit / compose / submit / revise_submit / reviewer_edit / approve / revise / posted / cancel / reopen
    version  INTEGER,
    note     TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_pr_events_post ON pr_events(post_id);
"""

STATUS_TH = {'raw': 'รูปรอทำข่าว', 'review': 'รอรองตรวจ', 'revise': 'ขอแก้', 'approved': 'อนุมัติแล้ว รอลงเพจ',
             'posted': 'ลงเพจแล้ว', 'cancelled': 'ยกเลิก'}
IMG_MAX = 6 * 1024 * 1024          # ต่อภาพ (ย่อในเบราว์เซอร์แล้ว ปกติ < 1.5 MB)
IMG_COUNT = 30                     # ต่อฉบับ
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
CATEGORIES = ['กิจกรรมนักเรียน', 'รางวัล/ความสำเร็จ', 'ประชุม/อบรม/พัฒนาครู', 'ประกาศ/ประชาสัมพันธ์', 'จดหมายข่าว',
              'ชุมชน/ผู้ปกครอง', 'อื่น ๆ']


def init(app, get_db, login_required, current_user, get_settings, data_dir=None):
    from flask import jsonify, request, send_file

    img_dir = os.path.join(data_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data'), 'pr_images')
    os.makedirs(img_dir, exist_ok=True)

    with get_db() as con:
        con.executescript(SCHEMA)
        for k, v in (('pr_reviewers', 'pukkanya'), ('pr_posters', '')):
            con.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', (k, v))
        cols = {r[1] for r in con.execute('PRAGMA table_info(pr_posts)')}
        for c, t in (('event_date', "TEXT DEFAULT ''"), ('place', "TEXT DEFAULT ''"), ('detail', "TEXT DEFAULT ''"),
                     ('editor_id', 'INTEGER'), ('editor_name', "TEXT DEFAULT ''"),
                     ('category', "TEXT DEFAULT ''")):                               # ประเภทข่าว (ใช้ในรายงาน)       # ส่งรูปให้ผู้รับผิดชอบ (17 ธ.ค. 69)
            if c not in cols:
                con.execute(f'ALTER TABLE pr_posts ADD COLUMN {c} {t}')

    def bad(msg, code=400):
        return jsonify(success=False, message=msg), code

    def now():
        return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    def clean(s, n):
        s = re.sub(r'[ \t]+', ' ', str(s or '').replace('\r\n', '\n')).strip()
        return re.sub(r'\n{3,}', '\n\n', s)[:n]

    def names(key):
        return [x.strip().lower() for x in (get_settings().get(key) or '').split(',') if x.strip()]

    # ── ตัวตน: ผู้ใช้ที่ล็อกอิน หรือ ผอ. (ลิงก์หน้า ผอ. ?key=) ดูอย่างเดียว ────────
    def who():
        key = (request.args.get('key') or '').strip()
        if key:
            exp = (get_settings().get('director_view_key') or '').strip()
            if not exp or not secrets.compare_digest(key, exp):
                return None, bad('ลิงก์หมดอายุ — ขอลิงก์หน้า ผอ. ใหม่จากแอดมิน', 403)
            return dict(uid=None, name='ผู้อำนวยการ', admin=False, reviewer=False, poster=False, director=True), None
        u = current_user()
        if not u:
            return None, (jsonify(error='unauthorized'), 401)
        un = (u['username'] or '').lower()
        admin = u['role'] == 'admin'
        return dict(uid=u['id'], name=u['full_name'], username=u['username'], admin=admin, director=False,
                    reviewer=un in names('pr_reviewers'),
                    poster=admin or un in names('pr_posters')), None

    def ident(write=False):
        def deco(fn):
            from functools import wraps

            @wraps(fn)
            def wrapper(*a, **kw):
                me, err = who()
                if err:
                    return err
                if write and me['director']:
                    return bad('ลิงก์ ผอ. ดูได้อย่างเดียว', 403)
                return fn(me, *a, **kw)
            return wrapper
        return deco

    def staff(me):
        return me['admin'] or me['reviewer'] or me['poster'] or me['director']

    def vis(me):
        """ครูทั่วไปเห็นเฉพาะเรื่องที่ตัวเองส่ง (บัญชีเดียวกัน) + ข่าวที่ลงเพจแล้ว · ผู้รับผิดชอบ/รอง/แอดมิน/ผอ. เห็นทั้งหมด"""
        return ('1=1', []) if staff(me) else ("(owner_id=? OR status='posted')", [me['uid']])

    def can_see(me, p):
        return staff(me) or p['owner_id'] == me['uid'] or p['status'] == 'posted'

    def can_edit(me, p):
        """เจ้าของ (ผู้ส่ง) / ผู้รับผิดชอบ (ผู้ลงเพจ) / แอดมิน · ลงเพจแล้วหรือยกเลิกแล้วแก้ไม่ได้"""
        return p['status'] not in ('posted', 'cancelled') and (me['admin'] or me['poster'] or p['owner_id'] == me['uid'])

    def event(con, pid, me, action, version=None, note=''):
        con.execute('INSERT INTO pr_events (post_id, at, by_name, action, version, note) VALUES (?,?,?,?,?,?)',
                    (pid, now(), me['name'], action, version, note))

    def imgs_of(con, pid, version=None):
        q = 'SELECT id, version, ord, name, size FROM pr_images WHERE post_id=?'
        args = [pid]
        if version is not None:
            q += ' AND version=?'
            args.append(version)
        return [dict(r) for r in con.execute(q + ' ORDER BY version, ord, id', args)]

    def brief(con, p, me):
        d = dict(p)
        d['status_th'] = STATUS_TH.get(p['status'], p['status'])
        im = imgs_of(con, p['id'], p['version'])
        d['images'] = [i['id'] for i in im]
        d['can_edit'] = can_edit(me, p)
        return d

    def read_images(files):
        """→ ([(bytes, ชื่อ)], ข้อผิดพลาด) · รับ JPEG/PNG/WebP"""
        out = []
        for f in files:
            if not f or not f.filename:
                continue
            data = f.read(IMG_MAX + 1)
            if len(data) > IMG_MAX:
                return None, f'ภาพ {f.filename} ใหญ่เกิน 6 MB'
            if not (data[:3] == b'\xff\xd8\xff' or data[:8] == b'\x89PNG\r\n\x1a\n'
                    or (data[:4] == b'RIFF' and data[8:12] == b'WEBP')):
                return None, f'ไฟล์ {f.filename} ไม่ใช่ภาพ (รับ JPG / PNG / PDF)'
            out.append((data, clean(os.path.basename(f.filename.replace('\\', '/')), 120)))
        if len(out) > IMG_COUNT:
            return None, f'ภาพได้ไม่เกิน {IMG_COUNT} ภาพต่อชิ้น'
        return out, None

    def ext_of(data):
        return '.png' if data[:4] == b'\x89PNG' else '.webp' if data[:4] == b'RIFF' else '.jpg'

    def save_images(con, pid, version, items):
        for i, (data, name) in enumerate(items):
            fn = f'{pid}_{version}_{secrets.token_hex(8)}{ext_of(data)}'
            with open(os.path.join(img_dir, fn), 'wb') as out:
                out.write(data)
            con.execute('INSERT INTO pr_images (post_id, version, ord, file, name, size) VALUES (?,?,?,?,?,?)',
                        (pid, version, i, fn, name, len(data)))

    def form_fields():
        f = request.form
        title = clean(f.get('title'), 200)
        want = (f.get('want_date') or '').strip()
        if want and not DATE_RE.match(want):
            want = ''
        cat = (f.get('category') or '').strip()
        return dict(title=title, caption=clean(f.get('caption'), 5000), want_date=want,
                    urgent=1 if f.get('urgent') in ('1', 'true', 'on') else 0, category=cat if cat in CATEGORIES else '')

    # ── ฉันคือใคร + ตั้งค่า ─────────────────────────────────
    @app.get('/api/pr/me')
    @ident()
    def pr_me(me):
        s = get_settings()
        out = dict(me=me, reviewers=[], posters=[], status_th=STATUS_TH, categories=CATEGORIES)
        with get_db() as con:
            for key, dst in (('pr_reviewers', 'reviewers'), ('pr_posters', 'posters')):
                for un in names(key):
                    r = con.execute('SELECT username, full_name FROM users WHERE lower(username)=?', (un,)).fetchone()
                    out[dst].append(dict(username=un, full_name=r['full_name'] if r else '', exists=bool(r)))
            out['teachers'] = [r['name'] for r in con.execute(
                'SELECT name FROM tt_teachers WHERE COALESCE(active,1)=1 ORDER BY sort_order, id')] \
                if con.execute("SELECT 1 FROM sqlite_master WHERE name='tt_teachers'").fetchone() else []
            if me['uid']:
                t = con.execute('SELECT name FROM tt_teachers WHERE user_id=?', (me['uid'],)).fetchone() \
                    if out['teachers'] else None
                out['my_teacher'] = t['name'] if t else ''
            if me['admin']:
                out['users'] = [dict(r) for r in con.execute('SELECT username, full_name, role FROM users ORDER BY full_name')]
                out['director_key'] = bool((s.get('director_view_key') or '').strip())
        return jsonify(out)

    @app.put('/api/pr/config')
    @ident(write=True)
    def pr_config(me):
        if not me['admin']:
            return bad('เฉพาะแอดมิน', 403)
        b = request.get_json(silent=True) or {}
        with get_db() as con:
            valid = {r['username'].lower() for r in con.execute('SELECT username FROM users')}
            for key, field in (('pr_reviewers', 'reviewers'), ('pr_posters', 'posters')):
                if field not in b:
                    continue
                lst = [str(x).strip().lower() for x in (b.get(field) or []) if str(x).strip().lower() in valid]
                if field == 'reviewers' and not lst:
                    return bad('ต้องมีผู้ตรวจอย่างน้อย 1 คน')
                con.execute('INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                            (key, ','.join(dict.fromkeys(lst))))
        return jsonify(success=True, message='บันทึกแล้ว')

    # ── รายการ ───────────────────────────────────────────
    @app.get('/api/pr/posts')
    @ident()
    def pr_list(me):
        st = request.args.get('status', '')
        vw, args = vis(me)
        q = f'SELECT * FROM pr_posts WHERE {vw}'
        if st in STATUS_TH:
            q += ' AND status=?'
            args = args + [st]
        elif st == 'active':
            q += " AND status IN ('raw','review','revise','approved')"
        q += ' ORDER BY CASE status WHEN \'review\' THEN 0 WHEN \'raw\' THEN 1 WHEN \'approved\' THEN 2 WHEN \'revise\' THEN 3 ELSE 4 END, ' \
             'urgent DESC, COALESCE(updated_at, created_at) DESC LIMIT 300'
        with get_db() as con:
            rows = con.execute(q, args).fetchall()
            out = [brief(con, r, me) for r in rows]
            vw, va = vis(me)
            counts = {r['status']: r['n'] for r in con.execute(f'SELECT status, COUNT(*) n FROM pr_posts WHERE {vw} GROUP BY status', va)}
        return jsonify(posts=out, counts=counts)

    @app.get('/api/pr/posts/<int:pid>')
    @ident()
    def pr_get(me, pid):
        with get_db() as con:
            p = con.execute('SELECT * FROM pr_posts WHERE id=?', (pid,)).fetchone()
            if not p or not can_see(me, p):
                return bad('ไม่พบรายการนี้ (หรือไม่ใช่เรื่องที่คุณส่ง)', 404)
            d = brief(con, p, me)
            allimg = imgs_of(con, pid)
            d['versions'] = {}
            for i in allimg:
                d['versions'].setdefault(str(i['version']), []).append(i)
            d['events'] = [dict(r) for r in con.execute('SELECT * FROM pr_events WHERE post_id=? ORDER BY id', (pid,))]
        return jsonify(d)

    @app.get('/api/pr/img/<int:iid>')
    @ident()
    def pr_img(me, iid):
        with get_db() as con:
            r = con.execute('SELECT i.*, p.title, p.owner_id, p.status FROM pr_images i JOIN pr_posts p ON p.id=i.post_id WHERE i.id=?',
                            (iid,)).fetchone()
        if r and not can_see(me, r):
            r = None
        path = os.path.join(img_dir, r['file']) if r else ''
        if not r or not os.path.isfile(path):
            return bad('ไม่พบภาพ', 404)
        ext = os.path.splitext(r['file'])[1]
        mime = {'.png': 'image/png', '.webp': 'image/webp'}.get(ext, 'image/jpeg')
        base = re.sub(r'[\\/:*?"<>|\s]+', '-', r['title'])[:60].strip('-') or 'ภาพ'
        resp = send_file(path, mimetype=mime, download_name=f'{base}-{r["ord"] + 1}{ext}', max_age=0,
                         as_attachment=request.args.get('dl') == '1')
        resp.headers['Cache-Control'] = 'private, max-age=86400'
        return resp

    # ── ส่งตรวจ / ส่งฉบับแก้ ──────────────────────────────────
    @app.post('/api/pr/posts')
    @ident(write=True)
    def pr_create(me):
        f = form_fields()
        if not f['title']:
            return bad('ใส่ชื่อเรื่องก่อน')
        items, err = read_images(request.files.getlist('files'))
        if err:
            return bad(err)
        if not items:
            return bad('แนบภาพอย่างน้อย 1 ภาพ')
        t = now()
        with get_db() as con:
            cur = con.execute('INSERT INTO pr_posts (title, caption, want_date, urgent, category, status, version, owner_id, owner_name, '
                              'created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                              (f['title'], f['caption'], f['want_date'], f['urgent'], f['category'], 'review', 1, me['uid'],
                               me['name'], t, t))
            pid = cur.lastrowid
            save_images(con, pid, 1, items)
            event(con, pid, me, 'submit', 1)
        return jsonify(success=True, id=pid, message='ส่งให้รองตรวจแล้ว')

    @app.post('/api/pr/raw')
    @ident(write=True)
    def pr_raw(me):
        """ขั้น 0: ครูที่ไปงานส่งรูป + ข้อมูลงาน ให้ผู้รับผิดชอบทำข่าว"""
        f = request.form
        title = clean(f.get('title'), 200)
        if not title:
            return bad('ใส่ชื่องาน/กิจกรรมก่อน')
        ev = (f.get('event_date') or '').strip()
        ev = ev if DATE_RE.match(ev) else ''
        sender = clean(f.get('sender'), 120) or me['name']          # บัญชีใช้ร่วมกัน → เลือกชื่อครูผู้ส่งเอง
        cat = (f.get('category') or '').strip()
        cat = cat if cat in CATEGORIES else ''
        items, err = read_images(request.files.getlist('files'))
        if err:
            return bad(err)
        if not items:
            return bad('แนบรูปอย่างน้อย 1 รูป')
        t = now()
        with get_db() as con:
            cur = con.execute('INSERT INTO pr_posts (title, caption, status, version, owner_id, owner_name, event_date, place, '
                              'detail, urgent, category, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                              (title, '', 'raw', 1, me['uid'], sender, ev, clean(f.get('place'), 200),
                               clean(f.get('detail'), 3000), 1 if f.get('urgent') in ('1', 'true', 'on') else 0, cat, t, t))
            pid = cur.lastrowid
            save_images(con, pid, 1, items)
            event(con, pid, dict(me, name=sender), 'raw_submit', 1)
        return jsonify(success=True, id=pid, message='ส่งรูปให้ผู้รับผิดชอบแล้ว')

    @app.post('/api/pr/posts/<int:pid>/version')
    @ident(write=True)
    def pr_new_version(me, pid):
        f = form_fields()
        if not f['title']:
            return bad('ใส่ชื่อเรื่องก่อน')
        keep = request.form.get('keep_images') == '1'
        keep_ids = None
        if 'keep_ids' in request.form:                          # เลือกรูปเดิมที่จะใช้ทีละรูป (เรียงตามลำดับที่ส่งมา)
            try:
                keep_ids = [int(x) for x in request.form.get('keep_ids', '').split(',') if x.strip()]
            except ValueError:
                return bad('รายการรูปไม่ถูกต้อง')
        items, err = read_images(request.files.getlist('files'))
        if err:
            return bad(err)
        with get_db() as con:
            p = con.execute('SELECT * FROM pr_posts WHERE id=?', (pid,)).fetchone()
            if not p:
                return bad('ไม่พบรายการนี้', 404)
            if not can_edit(me, p):
                return bad('แก้ไม่ได้ — ลงเพจแล้ว/ยกเลิกแล้ว หรือไม่ใช่งานของคุณ', 403)
            old = con.execute('SELECT id, file, name, size FROM pr_images WHERE post_id=? AND version=? ORDER BY ord, id',
                              (pid, p['version'])).fetchall()
            if keep_ids is not None:
                by_id = {r['id']: r for r in old}
                if any(i not in by_id for i in keep_ids):
                    return bad('รูปเดิมไม่ตรงกับฉบับล่าสุด — โหลดหน้าใหม่แล้วลองอีกครั้ง', 409)
                old, keep = [by_id[i] for i in dict.fromkeys(keep_ids)], True
            if not items and not (keep and old):
                return bad('แนบภาพอย่างน้อย 1 ภาพ')
            if keep and len(old) + len(items) > IMG_COUNT:
                return bad(f'ภาพได้ไม่เกิน {IMG_COUNT} ภาพต่อชิ้น')
            v = p['version'] + 1
            n = 0
            if keep:                                     # ใช้ภาพเดิมทั้งชุด (แก้แค่แคปชัน) + ต่อท้ายภาพใหม่ถ้ามี
                for r in old:
                    con.execute('INSERT INTO pr_images (post_id, version, ord, file, name, size) VALUES (?,?,?,?,?,?)',
                                (pid, v, n, r['file'], r['name'], r['size']))
                    n += 1
            for i, (data, name) in enumerate(items):
                fn = f'{pid}_{v}_{secrets.token_hex(8)}{ext_of(data)}'
                with open(os.path.join(img_dir, fn), 'wb') as out:
                    out.write(data)
                con.execute('INSERT INTO pr_images (post_id, version, ord, file, name, size) VALUES (?,?,?,?,?,?)',
                            (pid, v, n + i, fn, name, len(data)))
            was = p['status']
            con.execute('UPDATE pr_posts SET title=?, caption=?, want_date=?, urgent=?, category=?, status=?, version=?, updated_at=? '
                        'WHERE id=?', (f['title'], f['caption'], f['want_date'], f['urgent'], f['category'] or p['category'] or '',
                                       'review', v, now(), pid))
            if was == 'raw':                             # ผู้รับผิดชอบทำข่าวจากรูปที่ครูส่ง → เป็นคนรับเรื่องเมื่อรองขอแก้
                con.execute('UPDATE pr_posts SET editor_id=?, editor_name=? WHERE id=?', (me['uid'], me['name'], pid))
            note = clean(request.form.get('note'), 1000)
            if was == 'approved':
                note = ('แก้หลังอนุมัติ ต้องตรวจใหม่' + (' · ' + note if note else ''))
            event(con, pid, me, 'compose' if was == 'raw' else 'revise_submit', v, note)
        msg = {'raw': 'ทำข่าวแล้ว ส่งให้รองตรวจแล้ว', 'approved': 'บันทึกแล้ว — แก้หลังอนุมัติ ต้องให้รองตรวจใหม่ก่อนลงเพจ'}
        return jsonify(success=True, message=msg.get(was, 'ส่งฉบับแก้ให้รองตรวจแล้ว'))

    # ── รองตรวจ ─────────────────────────────────────────
    @app.post('/api/pr/posts/<int:pid>/review')
    @ident(write=True)
    def pr_review(me, pid):
        if not me['reviewer']:
            return bad('เฉพาะผู้ตรวจ (รอง ผอ.)', 403)
        b = request.get_json(silent=True) or {}
        action = b.get('action')
        note = clean(b.get('note'), 2000)
        try:
            ver = int(b.get('version'))
        except (TypeError, ValueError):
            ver = None
        if action not in ('approve', 'revise'):
            return bad('เลือก อนุมัติ หรือ ขอแก้')
        if action == 'revise' and not note:
            return bad('พิมพ์ว่าต้องแก้ตรงไหนก่อน')
        with get_db() as con:
            p = con.execute('SELECT * FROM pr_posts WHERE id=?', (pid,)).fetchone()
            if not p:
                return bad('ไม่พบรายการนี้', 404)
            if p['status'] != 'review':
                return bad(f'รายการนี้ไม่ได้รอตรวจ (สถานะ: {STATUS_TH.get(p["status"])})', 409)
            if ver != p['version']:                        # กันอนุมัติฉบับที่ไม่ได้เห็น (มีคนส่งฉบับใหม่ระหว่างเปิดดู)
                return bad('มีฉบับใหม่ส่งเข้ามาระหว่างเปิดดู — โหลดหน้าใหม่แล้วตรวจอีกครั้ง', 409)
            # รองแก้ข้อความเอง (ชื่อเรื่อง / แคปชัน) → บันทึกเป็นฉบับใหม่ ใช้ภาพชุดเดิม แล้วตัดสินฉบับใหม่นั้นต่อในขั้นเดียว
            edits = []
            new_title = clean(b['title'], 200) if 'title' in b else p['title']
            new_cap = clean(b['caption'], 5000) if 'caption' in b else p['caption']
            if not new_title:
                return bad('ชื่อเรื่องว่างไม่ได้')
            if new_title != p['title']:
                edits.append(f'ชื่อเรื่องเดิม: {p["title"]}')
            if new_cap != (p['caption'] or ''):
                edits.append(f'แคปชันเดิม:\n{p["caption"] or "(ว่าง)"}')
            if edits:
                ver = p['version'] + 1
                for r in con.execute('SELECT file, name, size, ord FROM pr_images WHERE post_id=? AND version=? ORDER BY ord, id',
                                     (pid, p['version'])).fetchall():
                    con.execute('INSERT INTO pr_images (post_id, version, ord, file, name, size) VALUES (?,?,?,?,?,?)',
                                (pid, ver, r['ord'], r['file'], r['name'], r['size']))
                con.execute('UPDATE pr_posts SET title=?, caption=?, version=?, updated_at=? WHERE id=?',
                            (new_title, new_cap, ver, now(), pid))
                event(con, pid, me, 'reviewer_edit', ver, '\n'.join(edits)[:3000])
            t = now()
            if action == 'approve':
                con.execute("UPDATE pr_posts SET status='approved', approved_version=?, review_note=?, reviewed_by=?, "
                            'reviewed_at=?, updated_at=? WHERE id=?', (ver, note, me['name'], t, t, pid))
            else:
                con.execute("UPDATE pr_posts SET status='revise', review_note=?, reviewed_by=?, reviewed_at=?, updated_at=? "
                            'WHERE id=?', (note, me['name'], t, t, pid))
            event(con, pid, me, action, ver, note)
        msg = 'อนุมัติแล้ว' if action == 'approve' else 'ส่งกลับให้แก้แล้ว'
        return jsonify(success=True, message=('แก้ข้อความแล้ว · ' + msg) if edits else msg)

    # ── ลงเพจแล้ว ───────────────────────────────────────
    @app.post('/api/pr/posts/<int:pid>/posted')
    @ident(write=True)
    def pr_posted(me, pid):
        if not me['poster']:
            return bad('เฉพาะผู้ลงเพจ', 403)
        b = request.get_json(silent=True) or {}
        url = (b.get('url') or '').strip()[:500]
        if url and not re.match(r'^https://', url):
            return bad('ลิงก์โพสต์ต้องขึ้นต้นด้วย https://')
        with get_db() as con:
            p = con.execute('SELECT * FROM pr_posts WHERE id=?', (pid,)).fetchone()
            if not p:
                return bad('ไม่พบรายการนี้', 404)
            if p['status'] == 'posted':                     # แก้ลิงก์โพสต์ภายหลัง
                con.execute('UPDATE pr_posts SET post_url=?, updated_at=? WHERE id=?', (url, now(), pid))
                event(con, pid, me, 'posted', p['version'], 'แก้ลิงก์โพสต์')
                return jsonify(success=True, message='บันทึกลิงก์แล้ว')
            if p['status'] != 'approved' or p['approved_version'] != p['version']:
                return bad('ยังลงเพจไม่ได้ — ต้องให้รองอนุมัติฉบับล่าสุดก่อน', 409)
            t = now()
            con.execute("UPDATE pr_posts SET status='posted', posted_by=?, posted_at=?, post_url=?, updated_at=? WHERE id=?",
                        (me['name'], t, url, t, pid))
            event(con, pid, me, 'posted', p['version'], url)
        return jsonify(success=True, message='บันทึกว่าลงเพจแล้ว')

    # ── ยกเลิก / เปิดใหม่ / ลบ ──────────────────────────────
    @app.post('/api/pr/posts/<int:pid>/cancel')
    @ident(write=True)
    def pr_cancel(me, pid):
        b = request.get_json(silent=True) or {}
        with get_db() as con:
            p = con.execute('SELECT * FROM pr_posts WHERE id=?', (pid,)).fetchone()
            if not p:
                return bad('ไม่พบรายการนี้', 404)
            if not can_edit(me, p):
                return bad('ยกเลิกไม่ได้', 403)
            con.execute("UPDATE pr_posts SET status='cancelled', updated_at=? WHERE id=?", (now(), pid))
            event(con, pid, me, 'cancel', p['version'], clean(b.get('note'), 500))
        return jsonify(success=True, message='ยกเลิกแล้ว')

    @app.post('/api/pr/posts/<int:pid>/reopen')
    @ident(write=True)
    def pr_reopen(me, pid):
        with get_db() as con:
            p = con.execute('SELECT * FROM pr_posts WHERE id=?', (pid,)).fetchone()
            if not p:
                return bad('ไม่พบรายการนี้', 404)
            if p['status'] != 'cancelled' or not (me['admin'] or p['owner_id'] == me['uid']):
                return bad('เปิดใหม่ไม่ได้', 403)
            back = 'raw' if not p['editor_id'] and con.execute(            # ยังไม่เคยทำข่าวจากรูป → กลับไปรอทำข่าว
                "SELECT 1 FROM pr_events WHERE post_id=? AND action='raw_submit'", (pid,)).fetchone() else 'review'
            con.execute('UPDATE pr_posts SET status=?, updated_at=? WHERE id=?', (back, now(), pid))
            event(con, pid, me, 'reopen', p['version'])
        return jsonify(success=True, message='เปิดใหม่แล้ว')

    @app.delete('/api/pr/posts/<int:pid>')
    @ident(write=True)
    def pr_delete(me, pid):
        with get_db() as con:
            p = con.execute('SELECT * FROM pr_posts WHERE id=?', (pid,)).fetchone()
            if not p:
                return bad('ไม่พบรายการนี้', 404)
            if not me['admin'] and not (p['owner_id'] == me['uid'] and p['status'] in ('raw', 'review', 'revise', 'cancelled')):
                return bad('ลบได้เฉพาะงานของตัวเองที่ยังไม่อนุมัติ (ลงเพจแล้วลบได้เฉพาะแอดมิน)', 403)
            files = {r['file'] for r in con.execute('SELECT file FROM pr_images WHERE post_id=?', (pid,))}
            con.execute('DELETE FROM pr_images WHERE post_id=?', (pid,))
            con.execute('DELETE FROM pr_events WHERE post_id=?', (pid,))
            con.execute('DELETE FROM pr_posts WHERE id=?', (pid,))
        for fn in files:
            try:
                os.remove(os.path.join(img_dir, fn))
            except OSError:
                pass
        return jsonify(success=True, message='ลบแล้ว')

    # ── รายงานสรุป (พิมพ์ได้) ─────────────────────────────────
    @app.get('/api/pr/report')
    @ident()
    def pr_report(me):
        """ข่าวที่ลงเพจแล้วในช่วงวันที่ (ตามวันลงเพจ) + สรุปรายเดือน/ประเภท + สถิติขั้นตอน · เฉพาะผู้รับผิดชอบ/รอง/แอดมิน/ผอ."""
        if not staff(me):
            return bad('รายงานดูได้เฉพาะผู้รับผิดชอบ รอง ผอ. และแอดมิน', 403)
        d_from, d_to = request.args.get('from', ''), request.args.get('to', '')
        if not (DATE_RE.match(d_from) and DATE_RE.match(d_to)) or d_from > d_to:
            return bad('ระบุช่วงวันที่ให้ถูกต้อง')
        with get_db() as con:
            rows = con.execute("SELECT * FROM pr_posts WHERE status='posted' AND substr(posted_at,1,10) BETWEEN ? AND ? "
                               'ORDER BY posted_at', (d_from, d_to)).fetchall()
            items, waits, revs = [], [], 0
            for p in rows:
                ev = con.execute('SELECT action, at FROM pr_events WHERE post_id=? ORDER BY id', (p['id'],)).fetchall()
                sub = next((e['at'] for e in ev if e['action'] in ('submit', 'compose')), None)
                ok = next((e['at'] for e in ev if e['action'] == 'approve'), None)
                if sub and ok and ok >= sub:
                    t0 = datetime.datetime.strptime(sub, '%Y-%m-%d %H:%M:%S')
                    t1 = datetime.datetime.strptime(ok, '%Y-%m-%d %H:%M:%S')
                    waits.append((t1 - t0).total_seconds() / 3600)
                n_rev = sum(1 for e in ev if e['action'] == 'revise')
                revs += 1 if n_rev else 0
                n_img = con.execute('SELECT COUNT(*) FROM pr_images WHERE post_id=? AND version=?',
                                    (p['id'], p['version'])).fetchone()[0]
                items.append(dict(id=p['id'], title=p['title'], category=p['category'] or 'อื่น ๆ', posted_at=p['posted_at'],
                                  event_date=p['event_date'], owner_name=p['owner_name'], editor_name=p['editor_name'],
                                  reviewed_by=p['reviewed_by'], post_url=p['post_url'], images=n_img, revisions=n_rev))
            pending = {r['status']: r['n'] for r in con.execute(
                "SELECT status, COUNT(*) n FROM pr_posts WHERE status IN ('raw','review','revise','approved') GROUP BY status")}
        by_month, by_cat = {}, {}
        for it in items:
            by_month[it['posted_at'][:7]] = by_month.get(it['posted_at'][:7], 0) + 1
            by_cat[it['category']] = by_cat.get(it['category'], 0) + 1
        cats = [c for c in CATEGORIES if c in by_cat] + [c for c in by_cat if c not in CATEGORIES]
        return jsonify(items=items, total=len(items), by_month=by_month, by_cat=[dict(name=c, n=by_cat[c]) for c in cats],
                       avg_wait_h=round(sum(waits) / len(waits), 1) if waits else None, with_revision=revs,
                       pending=pending, school=get_settings().get('school_name') or '')

    # ── หน้าแรก: งานที่รอฉัน ─────────────────────────────────
    @app.get('/api/pr/home')
    @ident()
    def pr_home(me):
        with get_db() as con:
            c = {r['status']: r['n'] for r in con.execute(
                "SELECT status, COUNT(*) n FROM pr_posts WHERE status IN ('raw','review','approved','revise') GROUP BY status")}
            urgent = con.execute("SELECT COUNT(*) FROM pr_posts WHERE status='review' AND urgent=1").fetchone()[0]
            mine = con.execute("SELECT id, title, review_note FROM pr_posts WHERE status='revise' AND COALESCE(editor_id, owner_id)=? "
                               'ORDER BY updated_at DESC',
                               (me['uid'],)).fetchall() if me['uid'] else []
        return jsonify(reviewer=me['reviewer'], poster=me['poster'],
                       to_review=c.get('review', 0) if me['reviewer'] else 0, urgent=urgent if me['reviewer'] else 0,
                       to_post=c.get('approved', 0) if me['poster'] else 0,
                       to_compose=c.get('raw', 0) if me['poster'] else 0,
                       my_revise=[dict(r) for r in mine])
