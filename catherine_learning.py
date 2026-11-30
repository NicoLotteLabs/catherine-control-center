"""Owner's SMS preferences and incremental mail briefs. No mail sending or permission changes."""
import datetime,json,re,time,unicodedata
from email.utils import parseaddr
from pathlib import Path
import catherine_tools as tools

DEFAULT="Pour les nouveaux mails : depuis le dernier bilan, expéditeur, objet, résumé court, réponse nécessaire et proposition si utile."
def init(c):
    c.execute('CREATE TABLE IF NOT EXISTS instructions(id INTEGER PRIMARY KEY, text TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1)')
    c.execute('CREATE TABLE IF NOT EXISTS mail_brief_state(k TEXT PRIMARY KEY,v TEXT NOT NULL)')
    c.execute('INSERT OR IGNORE INTO mail_brief_state VALUES(?,?)',('initialized','1'))
    if not c.execute("SELECT 1 FROM mail_brief_state WHERE k='default_seeded'").fetchone():
        c.execute('INSERT INTO instructions(text) VALUES(?)',(DEFAULT,))
        c.execute("INSERT INTO mail_brief_state VALUES('default_seeded','1')")
    c.commit()
def get(c,k,default=''):
    r=c.execute('SELECT v FROM mail_brief_state WHERE k=?',(k,)).fetchone()
    return r[0] if r else default
def put(c,k,v):
    c.execute('INSERT OR REPLACE INTO mail_brief_state VALUES(?,?)',(k,str(v)))
def fold(s):return tools.fold(s)
def parse(q):
    n=fold(q.strip())
    if re.fullmatch(r"(?:quelles? sont (?:tes|mes) consignes|(?:liste|affiche|montre|rappelle)(?:-moi| moi)? (?:tes|mes|les) consignes|consignes)(?:\s*\?)?",n):return ('instructions_list',1)
    m=re.fullmatch(r'(?:consignes|liste des consignes)\s+(\d+)',n)
    if m:return ('instructions_list',max(1,int(m[1])))
    m=re.fullmatch(r'(?:retiens|m[\u00e9e]morise|souviens-toi de|note|enregistre cette consigne|nouvelle consigne)(?:\s+(?:cette consigne|que|ceci))?\s*[: ]\s*(.+)',q.strip(),re.I|re.S)
    if m:return ('instructions_add',m[1].strip())
    m=re.fullmatch(r'corrige(?: la consigne| consigne)?\s+(\d+)\s*[: ]\s*(.+)',q.strip(),re.I|re.S)
    if m:return ('instructions_edit',int(m[1]),m[2].strip())
    m=re.fullmatch(r'oublie(?: la consigne| consigne)?\s+(\d+)\s*[.!]?',n)
    if m:return ('instructions_archive',int(m[1]))
    if re.fullmatch(r'(?:suite|mail suivant|courriel suivant|suite des mails)[?.! ]*',n):return ('mail_next',)
    if re.search(r'\b(mails?|emails?|courriels?)\b',n) and re.search(r'\b(nouveaux|nouveau|nouvelle?s?|depuis (?:le|mon) dernier bilan)\b',n) and not re.search(r'\b(non lus?|envoie|envoyer|supprime|efface|transfere|modifie|reponds|repondre)\b',n):
        if not re.search(r'aujourd.hui|hier',n):return ('mail_new',)
    return None
def preferences(c):
    init(c)
    return [r[0] for r in c.execute('SELECT text FROM instructions WHERE active=1 ORDER BY id DESC LIMIT 8')]
def validate(t):
    if not t or len(t)>450:return False
    from public_config import SUPPORT_EMAIL
    n=fold(t).replace(SUPPORT_EMAIL.lower(),"adresse publique du support")
    return not re.search(r'@|\b(?:\d[ .-]?){6,}\b|\b(?:mots? de passe|passwords?|tokens?|secrets?|api[ _.-]?key|codes? bancaires?)\b',n)
def handle(c,a,reply):
    init(c);kind=a[0]
    if kind=='instructions_list':
        rows=c.execute('SELECT id,text FROM instructions WHERE active=1 AND id>=? ORDER BY id LIMIT 2',(a[1],)).fetchall()
        if not rows:reply(c,'Aucune autre consigne active.');return
        r=rows[0]; suffix=f' Suite : consignes {rows[1][0]}.' if len(rows)>1 else ''
        reply(c,f'Consigne {r[0]} : {r[1][:215]}'+suffix);return
    if kind=='instructions_archive':
        r=c.execute('UPDATE instructions SET active=0 WHERE id=? AND active=1',(a[1],));c.commit()
        reply(c,'Consigne retiree.' if r.rowcount else 'Consigne active introuvable.');return
    t=a[-1]
    if not t:reply(c,'Consigne vide. Indique ce que je dois retenir.');return
    if len(t)>450:reply(c,'Consigne trop longue : limite de 450 caracteres. Divise-la en deux consignes.');return
    if not validate(t):reply(c,'Consigne potentiellement sensible. Ne transmets pas de codes, identifiants ou secrets par SMS.');return
    if kind=='instructions_add':
        existing=c.execute('SELECT id FROM instructions WHERE active=1 AND text=?',(t,)).fetchone()
        if existing:reply(c,f'Consigne {existing[0]} deja memorisee.');return
        r=c.execute('INSERT INTO instructions(text) VALUES(?)',(t,));id=r.lastrowid
    else:
        id=a[1];r=c.execute('UPDATE instructions SET text=? WHERE id=? AND active=1',(t,id))
        if not r.rowcount:reply(c,'Consigne active introuvable.');return
    c.commit()
    reply(c,f'Consigne {id} memorisee. Je l applique a mes reponses locales et aux options disponibles. Elle ne change pas mes droits ni ne cree de nouvel outil.')
def start_cutoff(c):
    v=get(c,'last_completed')
    if v:return int(v)
    return int(datetime.datetime.now().astimezone().replace(hour=0,minute=0,second=0,microsecond=0).timestamp()*1000)
def fetch_ids(g,cutoff,end):
    # Search by seconds then filter exact milliseconds to avoid boundary omissions.
    ids=[];token=None
    while True:
        r=g.users().messages().list(userId='me',q='in:inbox after:'+str(max(0,cutoff//1000-1))+' before:'+str(end//1000+2),maxResults=100,pageToken=token).execute()
        for x in r.get('messages',[]):
            m=g.users().messages().get(userId='me',id=x['id'],format='minimal').execute()
            # minimal format may omit internalDate; metadata always includes it.
            if 'internalDate' not in m:
                m=g.users().messages().get(userId='me',id=x['id'],format='metadata',metadataHeaders=['Subject']).execute()
            dt=int(m['internalDate'])
            if cutoff<dt<=end:ids.append((dt,x['id']))
        token=r.get('nextPageToken')
        if not token:break
        if len(ids)>500:raise RuntimeError('Bilan trop volumineux')
    return [x[1] for x in sorted(set(ids))]
def brief(g,id):
    from triage_ia import analyze
    m=g.users().messages().get(userId='me',id=id,format='metadata',metadataHeaders=['From','Subject']).execute()
    h={x['name'].lower():x['value'] for x in m.get('payload',{}).get('headers',[])}
    name,address=parseaddr(h.get('from',''));sender=(name or address or 'inconnu')[:32]
    subject=h.get('subject','Sans objet')[:45]
    snippet=' '.join(m.get('snippet','').split())
    try:
        a=analyze(subject,snippet)
        needed='Oui' if a['reponse_necessaire'] else 'Non'
        draft=str(a.get('proposition_reponse',''))[:48] if a['reponse_necessaire'] else ''
    except Exception:needed='A verifier';draft=''
    return f'De {sender}. Objet {subject}. Extrait : {snippet[:57] or "non disponible"}. Reponse utile (IA) : {needed}.'+(' Proposition : '+draft if draft else '')
def mail(c,kind,reply):
    init(c);g=tools.api('gmail')
    pending=json.loads(get(c,'pending','[]'))
    if not pending:
        if kind=='mail_next':reply(c,'Aucun autre mail dans le bilan. Demande les nouveaux mails pour actualiser.');return
        cutoff=start_cutoff(c);end=int(time.time()*1000)
        ids=fetch_ids(g,cutoff,end)
        if not ids:
            reply(c,'Aucun nouveau mail recu depuis '+('le dernier bilan.' if get(c,'last_completed') else 'minuit.'))
            put(c,'last_completed',end);c.commit();return
        pending=ids
        put(c,'pending',json.dumps(pending));put(c,'end',end);put(c,'total',len(ids));c.commit()
    total=int(get(c,'total',str(len(pending))))
    detail=brief(g,pending[0])
    number=total-len(pending)+1
    msg=f'Mail {number}/{total}. '+detail
    if len(pending)>1:msg+=' Suite ? Envoie SUITE.'
    # Send is verified by existing service before advancing. Never mark Gmail as read.
    reply(c,msg)
    pending=pending[1:]
    put(c,'pending',json.dumps(pending))
    if not pending:put(c,'last_completed',get(c,'end'))
    c.commit()
