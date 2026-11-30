"""Catherine Control Center: local configuration backend."""
import sqlite3,datetime,csv,shutil,tempfile,os,re,unicodedata,uuid,json
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).resolve().parent
DB=ROOT/'sms-service.sqlite3'
from public_config import SUPPORT_EMAIL
DEFAULTS={'unknown_reply':'Bonjour, ce numero ne dispose pas d un acces SMS autorise. Pour toute demande, ecrivez a '+SUPPORT_EMAIL+'. - Catherine / NicoLotte Labs','unknown_hours':'24','unknown_enabled':'1','mail_rules':'','mail_template':'','mail_signature':''}
def connect():
    c=sqlite3.connect(DB,timeout=10)
    c.execute('CREATE TABLE IF NOT EXISTS control_settings(k TEXT PRIMARY KEY,v TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS control_audit(id INTEGER PRIMARY KEY,at TEXT,action TEXT)')
    c.commit()
    return c
def settings():
    with closing(connect()) as c:
        return {**DEFAULTS,**{k:v for k,v in c.execute('SELECT k,v FROM control_settings') if k in DEFAULTS}}
def audit(action):
    with closing(connect()) as c,c:
        c.execute('INSERT INTO control_audit(at,action) VALUES(?,?)',(datetime.datetime.now().isoformat(timespec='seconds'),action))
def sms_ascii(s):
    s=''.join(c for c in unicodedata.normalize('NFKD',s) if not unicodedata.combining(c))
    return ' '.join(re.sub(r"[^a-zA-Z0-9 .,!?:;'()@+/_-]",' ',s).split())
def save_settings(values):
    merged={**settings(),**values}
    if set(values)-set(DEFAULTS):raise ValueError('Parametre inconnu')
    msg=sms_ascii(merged['unknown_reply'])
    if not 1<=len(msg)<=300:raise ValueError('SMS : 1 a 300 caracteres compatibles')
    if not 1<=int(merged['unknown_hours'])<=168:raise ValueError('Delai : 1 a 168 heures')
    if merged['unknown_enabled'] not in ('0','1'):raise ValueError('Etat SMS invalide')
    for k,maxlen in [('mail_rules',1000),('mail_template',600),('mail_signature',180)]:
        if len(merged[k])>maxlen:raise ValueError(k+' trop long')
    merged['unknown_reply']=msg
    with closing(connect()) as c,c:
        c.executemany('INSERT INTO control_settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v',[(k,merged[k]) for k in values])
        c.execute('INSERT INTO control_audit(at,action) VALUES(?,?)',(datetime.datetime.now().isoformat(timespec='seconds'),'Parametres : '+', '.join(sorted(values))))
def contact_rows():
    import catherine_access as a
    return a.read()[1]
def french_number(value):
    raw=re.sub(r'[\s().-]','',value.strip())
    if re.fullmatch(r'0[1-9]\d{8}',raw):return '+33'+raw[1:]
    if re.fullmatch(r'(?:\+33|0033|33)[1-9]\d{8}',raw):return '+33'+raw[-9:]
    if re.fullmatch(r'[1-9]\d{8}',raw):return '+33'+raw
    raise ValueError('Numero francais invalide : 06..., +336... ou 9 chiffres apres +33')
def display_number(value):
    try:return french_number(value)
    except ValueError:return value
def save_contact(id,name,number,email,allowed,role=None,rights=None):
    import catherine_access as a
    import catherine_roles as roles
    if role is not None:
        rights=set(rights or ())
        if role not in roles.DEFAULTS or not rights<=set(roles.RIGHTS) or (role=='blocked' and rights):raise ValueError('Habilitation invalide')
        allowed=role!='blocked'
    original=a.FILE.read_bytes()
    fields,rows=a.read()
    name=name.strip();canonical=french_number(number);number=a.norm(canonical);email=email.strip()
    if not name or len(name)>60 or not re.fullmatch(r'0[1-9]\d{8}',number):raise ValueError('Nom et numero francais valides obligatoires')
    if any(ord(x)<32 for x in name+email):raise ValueError('Caracteres invalides')
    if email and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email):raise ValueError('Email invalide')
    matches=[r for r in rows if r['id']==id]
    if id and len(matches)!=1:raise ValueError('Contact introuvable')
    if id=='owner':raise ValueError('Le proprietaire est protege')
    if any(a.norm(r.get('telephone',''))==number and r['id']!=id for r in rows):raise ValueError('Numero deja utilise')
    if any(a.fold(r['nom'])==a.fold(name) and r['id']!=id for r in rows):raise ValueError('Nom deja utilise')
    if matches:
        r=matches[0]
        if role is not None or a.norm(r.get('telephone',''))!=number or (r.get('reponse_sms')=='auto_beta')!=allowed:roles.clear(id)
    else:
        id='contact_'+uuid.uuid4().hex[:12];r={k:'' for k in fields};r['id']=id;r['accord_contact']='manuel';rows.append(r)
    r.update(nom=name,telephone=canonical,email=email,reponse_sms='auto_beta' if allowed else 'non')
    backup=a.FILE.with_name(a.FILE.name+'.backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.write_bytes(original)
    fd,tmp=tempfile.mkstemp(dir=a.FILE.parent,suffix='.tmp');os.close(fd)
    try:
        with open(tmp,'w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields,delimiter=';');w.writeheader();w.writerows(rows)
        if a.FILE.read_bytes()!=original:raise RuntimeError('Carnet modifie simultanement : actualise et recommence')
        os.replace(tmp,a.FILE)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    if role is not None:roles.store(id,role,rights)
    audit('Contact ajoute/modifie : '+id)
    return id
def journal(kind,days=1):
    import catherine_tools as t
    import catherine_access as a
    import shlex,time
    if kind not in ('sms','calls'):raise ValueError('Journal inconnu')
    start=datetime.datetime.now().replace(hour=0,minute=0,second=0,microsecond=0)-datetime.timedelta(days=days-1)
    uri='content://sms/inbox' if kind=='sms' else 'content://call_log/calls'
    projection='_id:address:date' if kind=='sms' else '_id:number:date:type:duration'
    cmd=' '.join(shlex.quote(x) for x in ('content','query','--uri',uri,'--projection',projection,'--where',f'date>={int(start.timestamp()*1000)}'))
    raw=t.adb('shell',cmd)
    if re.search(r'Exception|Permission Denial|Error|Unknown URI',raw,re.I):raise RuntimeError('Journal indisponible')
    names={a.norm(r['telephone']):r['nom'] for r in a.contacts()}
    result=[]
    for line in raw.splitlines():
        if not line.strip() or line.strip()=='No result found.':continue
        m=re.fullmatch(r'Row: \d+ _id=(\d+), (?:address|number)=(.*?), date=(\d+)(?:, type=(\d+), duration=(\d+))?',line.strip())
        if not m:raise RuntimeError('Format du journal non reconnu')
        _,num,stamp,typ,duration=m.groups()
        result.append((datetime.datetime.fromtimestamp(int(stamp)/1000).strftime('%d/%m/%Y %H:%M'),names.get(a.norm(num),num),num,{'1':'Entrant','2':'Sortant','3':'Manque','4':'Messagerie','5':'Rejete','6':'Bloque'}.get(typ,typ or 'Recu'),duration or ''))
    return sorted(result,key=lambda r:datetime.datetime.strptime(r[0],'%d/%m/%Y %H:%M'),reverse=True)
def mail_headers():
    from google_local import api
    g=api('gmail')
    rows=g.users().messages().list(userId='me',q='in:inbox',maxResults=20).execute().get('messages',[])
    result=[]
    for r in rows:
        m=g.users().messages().get(userId='me',id=r['id'],format='metadata',metadataHeaders=['From','Subject','Date']).execute()
        h={x['name'].lower():x['value'] for x in m.get('payload',{}).get('headers',[])}
        result.append((h.get('date',''),h.get('from',''),h.get('subject',''), 'Non lu' if 'UNREAD' in m.get('labelIds',[]) else 'Lu'))
    return result
def audit_rows():
    with closing(connect()) as c:return c.execute('SELECT at,action FROM control_audit ORDER BY id DESC LIMIT 200').fetchall()
