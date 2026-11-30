"""Local PIN gate for permanent instructions; no PIN in speech or model prompts."""
import hashlib,hmac,re,secrets,sqlite3,time
from pathlib import Path
from contextlib import closing
from tkinter import simpledialog,messagebox
import catherine_learning as learning
DB=Path(__file__).resolve().parent/'sms-service.sqlite3'
def connect():
    c=sqlite3.connect(DB,timeout=10)
    c.execute('CREATE TABLE IF NOT EXISTS voice_pin(id INTEGER PRIMARY KEY CHECK(id=1),salt BLOB NOT NULL,digest BLOB NOT NULL,failures INTEGER NOT NULL DEFAULT 0,blocked_until INTEGER NOT NULL DEFAULT 0)')
    c.commit()
    return c
def derive(pin,salt):
    return hashlib.pbkdf2_hmac('sha256',pin.encode('utf-8'),salt,600000)
def enroll(c,pin):
    if not re.fullmatch(r'\d{6,12}',pin):return False
    salt=secrets.token_bytes(32)
    with c:
        return c.execute('INSERT OR IGNORE INTO voice_pin(id,salt,digest) VALUES(1,?,?)',(salt,derive(pin,salt))).rowcount==1
def verify(c,pin,stamp=None):
    stamp=int(time.time()) if stamp is None else stamp
    with c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT salt,digest,failures,blocked_until FROM voice_pin WHERE id=1').fetchone()
        if not row or row[3]>stamp:return False
        ok=hmac.compare_digest(derive(pin,row[0]),row[1])
        failures=0 if ok else row[2]+1
        until=stamp+300 if failures>=5 else 0
        c.execute('UPDATE voice_pin SET failures=?,blocked_until=? WHERE id=1',(0 if until else failures,until))
        return ok
def authorize(root):
    with closing(connect()) as c:
        row=c.execute('SELECT blocked_until FROM voice_pin WHERE id=1').fetchone()
        if not row:
            messagebox.showinfo('Configuration PIN','Premiere utilisation : le proprietaire doit choisir un PIN local de 6 a 12 chiffres. Ne le dicte pas au micro.',parent=root)
            pin=simpledialog.askstring('Nouveau PIN','PIN (6 a 12 chiffres) :',show='*',parent=root)
            if not pin or not re.fullmatch(r'\d{6,12}',pin):return False
            confirm=simpledialog.askstring('Confirmation PIN','Confirme le PIN :',show='*',parent=root)
            return bool(pin==confirm and enroll(c,pin))
        if row[0]>time.time():
            messagebox.showwarning('PIN','Trop de tentatives. Reessaie dans cinq minutes.',parent=root);return False
        pin=simpledialog.askstring('Consignes protegees','PIN proprietaire :',show='*',parent=root)
        return pin is not None and verify(c,pin)
def cleaned(q):
    return re.sub(r'^catherine\b\s*[,!:]?\s*','',q.strip(),flags=re.I)
def instruction_action(q):
    q=cleaned(q)
    a=learning.parse(q)
    if not a:
        a=learning.parse(q.rstrip('.!? '))
    return a if a and a[0].startswith('instructions_') else None
def looks_like_instruction(q):
    n=learning.fold(cleaned(q))
    return bool(re.search(r'\b(?:consignes?|instructions? permanentes?|memorise|retiens|souviens-toi|oublie)\b',n))
def execute(action):
    if not action[0].startswith('instructions_'):raise ValueError('Invalid action')
    with closing(connect()) as c:
        learning.init(c)
        if action[0]=='instructions_list':
            rows=c.execute('SELECT id,text FROM instructions WHERE active=1 AND id>=? ORDER BY id',(action[1],)).fetchall()
            return '\n'.join(f'{i}. {t}' for i,t in rows) or 'Aucune consigne active.'
        out=[]
        learning.handle(c,action,lambda conn,text:out.append(text))
        return '\n'.join(out)

# Session RAM only: absolute fifteen-minute duration, never stored on disk.
SESSION_SECONDS=900
_session_until=0.0
def session_active():
    return time.monotonic()<_session_until
def session_remaining():
    return max(0,int(_session_until-time.monotonic()+0.999)) if session_active() else 0
def lock_session():
    global _session_until
    _session_until=0.0
def authorize_session(root):
    global _session_until
    if session_active():return True
    if not authorize(root):return False
    _session_until=time.monotonic()+SESSION_SECONDS
    return True
