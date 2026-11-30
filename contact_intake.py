"""Ordinary contact additions: owner-only caller, direct addition, no permission grants."""
import csv,datetime,re,secrets,shutil,time,unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parent
FILE=ROOT/'contacts.csv'
def fold(s):return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c))
def normal(n):
    n=re.sub(r'\D','',n)
    if n.startswith('0033'):n='0'+n[4:]
    elif n.startswith('33') and len(n)==11:n='0'+n[2:]
    return n
def parse(q):
    q=q.strip()
    m=re.fullmatch(r'CONTACT\s+(\d{6})',q,re.I)
    if m:return ('contact_confirm',m[1])
    if not re.search(r'\b(ajoute|ajouter|enregistre|enregistrer|inscris|inscrire)\b',fold(q)):return None
    m=re.fullmatch(r'(?:peux[- ]tu\s+|pourrais[- ]tu\s+|merci de\s+|je veux que tu\s+)?(?:ajoute[r]?|enregistre[r]?|inscris|inscrire)\s+(?:(?:un|une|le|la)\s+contact\s+)?([\wÀ-ÿ][\wÀ-ÿ \'-]{0,49}?)\s*[: ,]\s*(\+33[ .-]?[1-9](?:[ .-]?\d){8}|0[1-9](?:[ .-]?\d){8})\s*[?.]?',q,re.I)
    if not m:return ('contact_help',) if re.search(r'\bcontact\b|\d{2}',q,re.I) else None
    name=m[1].strip();num=normal(m[2])
    if not re.fullmatch(r'0[1-9]\d{8}',num) or not name or not all(x.isalpha() or x in " -'" for x in name):return ('contact_help',)
    return ('contact_add',name,num)
def init(c):
    c.execute('CREATE TABLE IF NOT EXISTS pending_contact(code TEXT PRIMARY KEY,name TEXT,number TEXT,expires INTEGER)')
    c.commit()
def read():
    with FILE.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f,delimiter=';')
        return reader.fieldnames,list(reader)
def conflict(name,num,rows):
    return any(fold(r['nom'])==fold(name) or normal(r['telephone'])==num for r in rows)
def handle(c,a,reply):
    init(c)
    kind=a[0]
    if kind=='contact_help':
        reply(c,'Pour ajouter au carnet, indique le nom et le numero. Exemple : Ajoute Camille 06 XX XX XX XX. Aucun droit ne sera donne automatiquement.');return
    if kind=='contact_add':
        _,name,num=a
    else:
        # A confirmation already issued by the older version may finish normally.
        row=c.execute('SELECT name,number,expires FROM pending_contact WHERE code=?',(a[1],)).fetchone()
        if not row or row[2]<time.time():reply(c,'Ancienne confirmation inconnue ou expiree. Envoie simplement Ajoute nom numero.');return
        name,num,_=row
        c.execute('DELETE FROM pending_contact');c.commit()
    fields,rows=read()
    if conflict(name,num,rows):reply(c,'Ce contact existe deja. Aucun changement.');return
    new={k:'' for k in fields}
    new.update(id='contact_'+secrets.token_hex(6),nom=name,telephone='+33'+num[1:],relation='a_preciser',reponse_sms='non',reponse_mail='non',accord_contact='a_confirmer',confidentialite='prive')
    backup=FILE.with_name('contacts.csv.backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    shutil.copy2(FILE,backup)
    tmp=FILE.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter=';');w.writeheader();w.writerows(rows+[new])
    tmp.replace(FILE)
    reply(c,f'{name} ajoute au carnet. Aucun droit SMS ou pilotage accorde.')
