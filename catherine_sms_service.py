"""Catherine SMS: owner-only, explicit commands, no shell generation, confirmation for third-party sends."""
import csv,contextlib,datetime,json,msvcrt,re,secrets,shlex,sqlite3,subprocess,time,unicodedata,xml.etree.ElementTree as ET
from pathlib import Path
import catherine_voice as voice
import catherine_tools as shared
from catherine_sms_policy import UNKNOWN_REPLY,UNKNOWN_WINDOW,current as unknown_policy
import catherine_learning as learning
import catherine_context as context
import catherine_web as web
import contact_intake as intake
import catherine_access as access
import catherine_delegated as delegated
from google_local import api
ROOT=Path(__file__).resolve().parent
from public_config import ADB, SERIAL, SMS_ENABLED, SIGNATURE_TEXT
DB=ROOT/'sms-service.sqlite3'
HEART=ROOT/'sms-service-status.json'
def load_contacts():
    with (ROOT/'contacts.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f,delimiter=';'))
    contacts={x['id']:x for x in rows if x.get('telephone')}
    if 'owner' not in contacts or contacts['owner'].get('accord_contact')!='proprietaire':
        raise ValueError('Configure owner with setup_local.py')
    return contacts
CONTACTS=load_contacts()
def norm(x):
    x=re.sub(r'\D','',x)
    if x.startswith('0033'):x='0'+x[4:]
    elif x.startswith('33') and len(x)==11:x='0'+x[2:]
    return x
def ascii_text(s):
    s=''.join(c for c in unicodedata.normalize('NFKD',s) if not unicodedata.combining(c))
    return ' '.join(re.sub(r"[^a-zA-Z0-9 .,!?:;'()@+/_-]",' ',s).split())
OWNER=norm(CONTACTS['owner']['telephone'])
def now():return int(time.time()*1000)
def adb(*args):
    return subprocess.run([str(ADB),'-s',SERIAL,*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=20,check=True,creationflags=subprocess.CREATE_NO_WINDOW).stdout
def shell(*args):return adb('shell',' '.join(shlex.quote(str(a)) for a in args))
def query(uri,projection,where):
    out=shell('content','query','--uri',uri,'--projection',projection,'--where',where)
    if re.search(r'Exception|Permission Denial|Error while accessing',out,re.I):raise RuntimeError('Provider inaccessible')
    return out
def db():
    c=sqlite3.connect(DB,timeout=10)
    c.execute('CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS seen(id INTEGER PRIMARY KEY,date INTEGER,status TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS pending(code TEXT PRIMARY KEY,recipient TEXT,body TEXT,expires INTEGER)')
    c.execute('CREATE TABLE IF NOT EXISTS attempts(at INTEGER)')
    c.execute("INSERT OR IGNORE INTO settings VALUES('start',?)",(str(now()),))
    c.execute("INSERT OR IGNORE INTO settings VALUES('paused','0')")
    c.commit();return c
def get(c,k):return c.execute('SELECT v FROM settings WHERE k=?',(k,)).fetchone()[0]
def setv(c,k,v):c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(k,str(v)));c.commit()
def ui():
    shell('uiautomator','dump','/sdcard/catherine-service-ui.xml')
    try:return list(ET.fromstring(shell('cat','/sdcard/catherine-service-ui.xml')).iter('node'))
    finally:
        try:shell('rm','-f','/sdcard/catherine-service-ui.xml')
        except Exception:pass
def tap(n):
    a,b,c,d=map(int,re.findall(r'\d+',n.attrib['bounds']))
    shell('input','tap',(a+c)//2,(b+d)//2)
def top(n):
    a=re.findall(r'\d+',n.get('bounds',''))
    return len(a)==4 and int(a[1])<160
def number_in(nodes,num,header=False):
    return any((not header or top(n)) and any(re.fullmatch(r'[+\d ().-]+',n.get(k,'')) and norm(n.get(k,''))==num for k in ('text','content-desc')) for n in nodes)
def name_in(nodes,name):
    return [n for n in nodes if top(n) and access.fold(n.get('text',''))==access.fold(name)]
def check_sent(num,body,after):
    variants="address IN ('"+num+"','+33"+num[1:]+"','33"+num[1:]+"')"
    rows=query('content://sms/sent','_id:address:date:body',f'date >= {after} AND {variants}')
    return any((m:=re.fullmatch(r'Row: \d+ _id=\d+, address=(.*?), date=(\d+), body=(.*)',r)) and norm(m[1])==num and int(m[2])>=after and m[3]==body for r in rows.splitlines())
def send(c,contact,body,unknown=False):
    if not SMS_ENABLED:raise RuntimeError('Live SMS disabled: configure and explicitly enable it first')
    num=norm(contact['telephone']); name=contact['nom']; body=ascii_text(body)[:300]
    if unknown:
        enabled,configured_reply,_=unknown_policy()
        if not enabled or body!=configured_reply or not eligible_unknown(num):raise ValueError('Reponse inconnue non autorisee')
        matches=[x for x in access.contacts() if norm(x['telephone'])==num]
        name=matches[0]['nom'] if len(matches)==1 and access.valid_recipient(matches[0]) else ''
    elif not body or not access.valid_recipient(contact):raise ValueError('Destinataire absent, ambigu ou texte vide')
    if c.execute('SELECT count(*) FROM attempts WHERE at>?',(now()-3600000,)).fetchone()[0]>=12:raise RuntimeError('Quota horaire')
    if c.execute('SELECT count(*) FROM attempts WHERE at>?',(now()-86400000,)).fetchone()[0]>=40:raise RuntimeError('Quota journalier')
    shell('cmd','display','power-on','0')
    shell('am','start','-a','android.intent.action.SENDTO','-d','smsto:+33'+num[1:])
    time.sleep(.8);nodes=ui()
    named=name_in(nodes,name) if name else []
    if not number_in(nodes,num,True):
        if len(named)!=1:raise RuntimeError('Conversation non identifiee')
        tap(named[0]);time.sleep(.5)
        if not number_in(ui(),num):raise RuntimeError('Numero non confirme')
        shell('input','keyevent','4');time.sleep(.5);nodes=ui()
        if len(name_in(nodes,name))!=1:raise RuntimeError('Retour conversation incorrect')
    boxes=[n for n in nodes if n.get('resource-id','').endswith('/compose_message_text')]
    if len(boxes)!=1 or boxes[0].get('text') not in ('','Message','SMS'):raise RuntimeError('Brouillon existant ou interface inconnue')
    tap(boxes[0]);shell('input','text',body.replace(' ','%s'))
    nodes=ui()
    if not (number_in(nodes,num,True) or (name and len(name_in(nodes,name))==1)):raise RuntimeError('Destinataire modifie')
    if not any(n.get('resource-id','').endswith('/compose_message_text') and n.get('text')==body for n in nodes):raise RuntimeError('Texte non confirme')
    buttons=[n for n in nodes if n.get('resource-id')=='Compose:Draft:Send' and n.get('enabled')=='true']
    if len(buttons)!=1:raise RuntimeError('Bouton envoi non confirme')
    stamp=now()-1000
    c.execute('INSERT INTO attempts VALUES(?)',(now(),));c.commit()
    tap(buttons[0]);time.sleep(2)
    if not check_sent(num,body,stamp):raise RuntimeError('Envoi non confirme: ne pas relancer')
SIGNATURE = SIGNATURE_TEXT
def signed(text):return ascii_text(text)[:300-len(SIGNATURE)].rstrip()+SIGNATURE
def reply(c,text):send(c,load_contacts()['owner'],signed(text))
def parse(text):
    text=text.strip()
    if re.fullmatch(r'STOP CATHERINE',text,re.I):return ('pause',)
    if re.fullmatch(r'REPRISE CATHERINE',text,re.I):return ('resume',)
    m=re.fullmatch(r'CONFIRME\s+(\d{6})',text,re.I)
    if m:return ('confirm',m[1])
    m=re.match(r'^catherine\s*[,!:]?\s+(.+)$',text,re.I|re.S)
    q=m[1].strip() if m else text
    if not q:return ('ignore',)
    journal=shared.sms_history_intent(q)
    if journal:return ('shared',journal)
    if shared.unknown_policy_intent(q):return ('shared',('unknown_policy',))
    # Parse outbound commands before inspecting their payload. Never route message text to other tools.
    m=re.fullmatch(r'(?:envoi(?:e|s|es)?|envoyer|expedie|expédie)(?:[- ]moi)?\s+(?:un\s+)?(?:sms|texto|message)\s+(?:[àa]|pour)\s+([^:\n]{1,60}?)\s*(?::\s*|\s+pour\s+lui\s+dire\s+(?:que\s+)?)(.+)',q,re.I|re.S)
    if m:
        target=ascii_text(m[1]).lower().strip()
        target='owner' if target=='owner' else target
        recipient=access.resolve(target)
        if not recipient:return ('recipient_not_allowed',)
        msg=ascii_text(m[2])
        if not msg or len(msg)>250:return ('send_format',)
        return ('send',recipient['id'],msg)
    if re.match(r'^(?:envoi[e]?[s]?|envoyer|expedie|expédie|transmets|transmettre)\b',q,re.I):return ('send_format',)
    permission=access.permission_command(q)
    if permission:return permission
    import catherine_drafts as drafts
    if drafts.detect(q):return ('draft',q)
    learned=learning.parse(q)
    if learned:return learned
    public_query=web.explicit(q)
    if public_query:return ('web_lookup',public_query)
    if web.weather_query(q):return ('web_lookup',q)
    contact_action=intake.parse(q)
    if contact_action:return contact_action
    n=ascii_text(q).lower()
    import catherine_hardware as hw
    hw_kind=hw.detect(q)
    if hw_kind:return ('hardware',hw_kind)
    if re.search(r'\b(?:photographie|filme|capture|imprime|scanne|scanner|webcam|camera)\b',n) and re.search(r'\b(?:active|allume|ouvre|prends|capture|photographie|filme|imprime|scanne|scanner)\b',n):return ('hardware_local_only',)
    if context.capability(q):return ('capability',q)
    natural=context.readonly_intent(q)
    if natural:return natural
    common=shared.detect(q)
    if common:return ('shared',common)
    if n in ('etat','statut','status','test','ping'):return ('status',)
    if re.fullmatch(r'(?:combien de )?(?:nouveaux |mes )?mails(?: non lus)?[? ]*',n) or 'mails non lus' in n:return ('mail',)
    if 'appels manques' in n:return ('calls',)
    if n.startswith('demande a expert'):
        question=q.split(':',1)[1].strip() if ':' in q else re.sub(r'^demande\s+[àa]\s+sol[eèé]ne\s*','',q,flags=re.I).strip()
        return ('expert',question) if question else ('invalid',)
    if re.search(r'\b(envoie|appelle|supprime|efface|execute|installe|transfere|modifie|rappelle|agenda|mail|sms|mot de passe|code bancaire)\b',n):
        return ('unsupported',q)
    return ('qa',q)
def queue_question(question,kind):
    # Shared only with the laboratory; never treat a question as executable code.
    question=question.strip()[:1000]
    if not question or re.search(r'mot de passe|password|code bancaire|code de securite|api.key|token|secret|\b\d{6,}\b',ascii_text(question),re.I):
        return False
    folder=voice.SHARE/'Catherine-Questions';folder.mkdir(exist_ok=True)
    name=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'-'+secrets.token_hex(3)
    path=folder/(name+'.json')
    tmp=folder/(name+'.tmp')
    tmp.write_text(json.dumps({'question':question,'date':datetime.datetime.now().isoformat(),'etat':'a_traiter','type':kind,'origine':'sms_proprietaire'},ensure_ascii=False),encoding='utf-8')
    tmp.replace(path)
    return True
def handle(c,action):
    kind=action[0]
    if kind=='pause':
        context.clear('sms')
        setv(c,'paused','1');c.execute('DELETE FROM pending');delegated.init(c);c.execute('DELETE FROM delegated_pending');c.commit();reply(c,'Service SMS suspendu. REPRISE CATHERINE pour reprendre.');return
    if kind=='resume':
        setv(c,'paused','0');reply(c,'Service SMS actif.');return
    if get(c,'paused')=='1' or kind=='ignore':return
    if kind.startswith('instructions_'):
        learning.handle(c,action,reply);return
    if kind in ('mail_new','mail_next'):
        try:learning.mail(c,kind,reply)
        except Exception:print('Mail brief failed or delivery uncertain; no cursor advance',flush=True)
        return
    if kind in ('contact_add','contact_confirm','contact_help'):
        intake.handle(c,action,reply);return
    if kind=='recipient_not_allowed':
        reply(c,'Contact absent ou ambigu dans le carnet. Aucun message envoye.');return
    if kind=='send_format':
        reply(c,'Format : Envoie un SMS a NOM : texte (250 caracteres maximum). Aucun message envoye.');return
    if kind=='guest_permission':
        reply(c,access.set_permission(action[1],action[2]));return
    if kind=='send':
        _,target,body=action
        recipient=access.resolve(target)
        if not recipient:reply(c,'Contact absent ou ambigu. Aucun message envoye.');return
        c.execute('DELETE FROM pending');c.commit()
        attempts_before=c.execute('SELECT count(*) FROM attempts').fetchone()[0]
        try:send(c,recipient,body)
        except Exception:
            attempts_after=c.execute('SELECT count(*) FROM attempts').fetchone()[0]
            if attempts_after==attempts_before:
                reply(c,'Envoi bloque avant validation sur le telephone. Aucun SMS transmis par cette tentative.')
            else:
                reply(c,'Envoi non confirme. Verifie la conversation avant toute nouvelle tentative.')
            return
        reply(c,'SMS envoye a '+recipient['nom']+'.')
    elif kind=='confirm':
        reply(c,'Les anciens codes SMS ne sont plus utilisables. Reformule une nouvelle demande explicite si necessaire.')
    elif kind=='draft':
        import catherine_drafts as drafts
        try:reply(c,'Brouillon (non envoye) : '+ascii_text(drafts.draft(action[1]))[:245])
        except Exception:reply(c,'Redaction locale indisponible. Aucun message transmis au destinataire.')
    elif kind=='web_lookup':
        result=web.lookup(action[1],channel='sms')
        reply(c,result or 'Recherche externe refusee : retire les informations privees et indique un sujet public.')
    elif kind=='hardware':
        import catherine_hardware as hw
        reply(c,hw.describe(action[1]))
    elif kind=='hardware_local_only':reply(c,'Photo et page test uniquement sur mon interface locale avec confirmation. Scanner non integre.')
    elif kind=='capability':reply(c,context.capability(action[1]))
    elif kind=='shared':
        try:reply(c,shared.execute(action[1]))
        except Exception:reply(c,'Consultation temporairement indisponible. Je ne vais pas inventer une reponse.')
    elif kind=='status':reply(c,'Catherine en ligne. USB actif. Service SMS autonome.')
    elif kind=='contacts':
        reply(c,shared.contact_report());return
    elif kind=='mail':
        g=api('gmail');r=g.users().messages().list(userId='me',q='in:inbox is:unread',maxResults=100).execute()
        n=len(r.get('messages',[]));reply(c,f'Boite support : {n}'+(' ou plus' if r.get('nextPageToken') else '')+' mail(s) non lu(s).')
    elif kind=='calls':
        rows=query('content://call_log/calls','_id:date:type',f'type=3 AND date>{now()-86400000}')
        n=sum(1 for r in rows.splitlines() if re.match(r'Row: \d+ _id=',r));reply(c,f'{n} appel(s) manque(s) sur 24 heures.')
    elif kind=='expert':
        folder=voice.SHARE/'Catherine-Questions';folder.mkdir(exist_ok=True)
        path=folder/(datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
        path.write_text(json.dumps({'question':action[1][:1000],'date':datetime.datetime.now().isoformat(),'etat':'a_traiter'},ensure_ascii=False),encoding='utf-8')
        reply(c,'Question enregistree pour expert. Elle sera traitee lors de votre prochain echange.')
    elif kind=='qa':
        prefs=learning.preferences(c)
        answer,external,_=voice.ask_local(action[1],prefs=prefs,channel='sms')
        if external:
            result=web.lookup(action[1],channel='sms',automatic=True)
            if result:
                reply(c,result);return
            queued=queue_question(action[1],'connaissance')
            reply(c,'Je ne connais pas la reponse avec certitude. '+('Demande transmise a assistant et expert pour examen.' if queued else 'Question non partagee par precaution.'))
        else:reply(c,ascii_text(answer)[:260]+' (reponse locale a verifier)')
    elif kind=='unsupported':
        queued=queue_question(action[1],'fonction')
        reply(c,'Je ne sais pas encore effectuer cette action. '+('Demande inscrite pour assistant et expert.' if queued else 'Demande non partagee par precaution.'))
    else:reply(c,'Je ne sais pas encore effectuer cette action. Je peux consulter les contacts, compter les mails non lus et les appels manques, preparer un SMS ou repondre a une question.')
def process(c):
    start=int(get(c,'start'))
    c.execute('CREATE TABLE IF NOT EXISTS guest_attempts(at INTEGER)')
    c.execute("INSERT OR IGNORE INTO settings VALUES('guest_rollout',?)",(str(now()),))
    c.commit()
    guest_start=int(get(c,'guest_rollout'))
    authorized=access.guests()
    numbers={OWNER}|set(authorized)
    variants="address IN ("+','.join("'"+v+"'" for n in sorted(numbers) for v in (n,'+33'+n[1:],'33'+n[1:]))+")"
    rows=query('content://sms/inbox','_id:address:date',f'date>{start} AND date>{now()-7200000} AND {variants}')
    parsed=[]
    for r in rows.splitlines():
        m=re.fullmatch(r'Row: \d+ _id=(\d+), address=(.*?), date=(\d+)',r)
        if m:
            n=norm(m[2]);date=int(m[3])
            if n==OWNER or (n in authorized and date>=guest_start):parsed.append((0 if n==OWNER else 1,date,int(m[1]),n))
    for _,date,id,n in sorted(parsed):
        if c.execute('SELECT 1 FROM seen WHERE id=?',(id,)).fetchone():continue
        if n!=OWNER and (get(c,'paused')=='1' or n not in access.guests()):continue
        raw=query('content://sms/inbox','_id:address:date:body',f'_id={id} AND {variants}')
        m=re.fullmatch(r'Row: \d+ _id=(\d+), address=(.*?), date=(\d+), body=(.*)\s*',raw,re.S)
        if not m or int(m[1])!=id or norm(m[2])!=n:continue
        c.execute('INSERT INTO seen VALUES(?,?,?)',(id,date,'claimed'));c.commit()
        try:
            if n==OWNER:handle(c,parse(m[4].strip()))
            else:
                guest=access.guests().get(n)
                count=c.execute('SELECT count(*) FROM guest_attempts WHERE at>?',(now()-3600000,)).fetchone()[0]
                daily=c.execute('SELECT count(*) FROM guest_attempts WHERE at>?',(now()-86400000,)).fetchone()[0]
                if guest and count<4 and daily<10:
                    c.execute('INSERT INTO guest_attempts VALUES(?)',(now(),));c.commit()
                    delegated.handle(c,n,m[4].strip())
            status='done'
        except Exception as e:status='error:'+type(e).__name__;print(status,flush=True)
        c.execute('UPDATE seen SET status=? WHERE id=?',(status,id));c.commit()
    process_unknown(c)

def unknown_number(raw):
    if not re.fullmatch(r'[+\d ().-]+',raw):return ''
    num=norm(raw)
    return num if re.fullmatch(r'0[1-79]\d{8}',num) else ''
def eligible_unknown(num):
    return bool(unknown_number(num)==num and num!=OWNER and num not in access.guests())
def init_unknown(c):
    c.execute('CREATE TABLE IF NOT EXISTS unknown_replies(number TEXT PRIMARY KEY, at INTEGER NOT NULL, status TEXT NOT NULL)')
    c.execute("INSERT OR IGNORE INTO settings VALUES('unknown_rollout',?)",(str(now()),))
    c.commit()
def claim_unknown(c,num,stamp,window=None):
    if window is None:window=unknown_policy()[2]
    with c:
        r=c.execute('INSERT INTO unknown_replies(number,at,status) VALUES(?,?,?) ON CONFLICT(number) DO UPDATE SET at=excluded.at,status=excluded.status WHERE unknown_replies.at<=?',(num,stamp,'claimed',stamp-window))
        return r.rowcount==1
def process_unknown(c):
    init_unknown(c)
    if get(c,'paused')=='1':return
    enabled,configured_reply,window=unknown_policy()
    if not enabled:return
    cutoff=max(int(get(c,'unknown_rollout')),now()-86400000)
    rows=query('content://sms/inbox','_id:address:date',f'date>{cutoff}')
    parsed=[]
    for row in rows.splitlines():
        m=re.fullmatch(r'Row: \d+ _id=(\d+), address=(.*?), date=(\d+)',row)
        if m:
            num=unknown_number(m[2])
            if num and eligible_unknown(num):parsed.append((int(m[3]),int(m[1]),num))
    for date,id,num in sorted(parsed):
        if get(c,'paused')=='1':return
        if not eligible_unknown(num):continue
        if c.execute('SELECT 1 FROM seen WHERE id=?',(id,)).fetchone():continue
        if c.execute('SELECT count(*) FROM attempts WHERE at>?',(now()-3600000,)).fetchone()[0]>=12:break
        if c.execute('SELECT count(*) FROM attempts WHERE at>?',(now()-86400000,)).fetchone()[0]>=40:break
        c.execute('INSERT OR IGNORE INTO seen VALUES(?,?,?)',(id,date,'unknown_claimed'));c.commit()
        if not claim_unknown(c,num,now(),window):
            c.execute('UPDATE seen SET status=? WHERE id=?',('unknown_cooldown',id));c.commit();continue
        status='sent'
        try:
            if not eligible_unknown(num):status='authorization_changed'
            else:send(c,{'telephone':num,'nom':''},configured_reply,unknown=True)
        except Exception as e:status='error:'+type(e).__name__
        c.execute('UPDATE unknown_replies SET status=? WHERE number=?',(status,num))
        c.execute('UPDATE seen SET status=? WHERE id=?',('unknown_'+status,id));c.commit()
def heartbeat(state):
    tmp=HEART.with_suffix('.tmp');tmp.write_text(json.dumps({'time':datetime.datetime.now().isoformat(),'state':state},ensure_ascii=False),encoding='utf-8');tmp.replace(HEART)
def run():
    if not SMS_ENABLED or not SERIAL:raise RuntimeError('Configure ADB serial and explicitly enable live SMS first')
    lock=(ROOT/'sms-service.lock').open('a+b');lock.seek(0)
    if not lock.read(1):lock.write(b'0');lock.flush()
    lock.seek(0)
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:return
    with contextlib.closing(db()) as c:
        while True:
            try:
                if adb('get-state').strip()!='device':raise RuntimeError('USB offline')
                process(c);heartbeat('paused' if get(c,'paused')=='1' else 'ready')
            except Exception as e:heartbeat('error:'+type(e).__name__)
            for _ in range(1800):
                flag=ROOT/'sms-cycle.request'
                try:
                    flag.unlink()
                    break
                except FileNotFoundError:pass
                time.sleep(1)
if __name__=='__main__':run()
