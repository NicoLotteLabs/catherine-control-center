"""Catherine: shared, read-only service functions. No outbound messages or writes."""
import csv,datetime,json,re,subprocess,time,unicodedata
from pathlib import Path
import requests
from google_local import api
ROOT=Path(__file__).resolve().parent
def fold(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c))
def sms_history_intent(q):
    n=re.sub(r'^catherine\b\s*[,!:]?\s*','',fold(q.strip()))
    if re.match(r'^(?:retiens|memorise|note|oublie|corrige|modifie|change|envoi\w*|expedie|transmets|autorise|revoque|ajoute|supprime)\b',n):return None
    if not re.search(r'\b(?:sms|textos?|messages?)\b',n):return None
    if re.search(r'\b(?:dois|doits|doit|devrais|devrait|vas|automatique|regle|delai|frequence)\b',n):return None
    period=re.search(r"\b(?:aujourd.hui|hier|ce matin|24 heures?|7 jours?|cette semaine)\b",n)
    past=re.search(r'\b(?:envoye[es]?|recu[es]?|ecrit|contacte[es]?|arrive[es]?|expediteurs?|journal|historique|reception|nouveaux|derniers?)\b',n)
    ask=re.search(r'\b(?:qui|quel\w*|combien|liste|bilan|journal|historique|montre|affiche|donne|consulte)\b',n)
    if not ask or not (past or period):return None
    if re.search(r'\b(?:a qui|quels destinataires|sms sortants|sms que tu as envoyes)\b',n):return None
    span='yesterday' if 'hier' in n else 'morning' if 'ce matin' in n else '24h' if re.search(r'\b24 heures?\b',n) else '7d' if re.search(r'\b7 jours?\b',n) else 'week' if 'cette semaine' in n else 'today'
    count=bool(re.search(r'\b(?:combien|nombre)\b',n))
    only_unknown=bool(re.search(r'\b(?:non autorise\w*|inconnu\w*)\b',n))
    return ('sms_history',span,count,only_unknown)
def unknown_policy_intent(q):
    if sms_history_intent(q):return False
    n=re.sub(r'^catherine\b\s*[,!:]?\s*','',fold(q.strip()))
    if re.match(r'^(?:retiens|memorise|note|oublie|corrige|modifie|change|envoie|expedie|transmets|autorise|revoque|ajoute|supprime)\b',n):return False
    unknown=re.search(r'\b(?:non\s+autorise\w*|inconnu\w*|non\s+habilite\w*|pas\s+autorise\w*|hors\s+carnet)\b',n)
    sms=re.search(r'\b(?:sms|messages?|textos?|reponses?)\b',n)
    question=re.search(r'\b(?:quel\w*|que|quoi|comment|combien|quand|delai|frequence|regle|texte|montre|affiche|rappelle)\b',n) or '?' in n
    return bool(unknown and sms and question)
def contact_intent(q):
    if sms_history_intent(q) or unknown_policy_intent(q):return False
    n=fold(q)
    if re.search(r'\b(?:autorise|revoque|desautorise|ajoute|supprime|efface|modifie|bloque|debloque|envoie|appelle)\b',n) and not re.search(r'\b(?:qui|quel\w*|liste|combien|affiche|montre|donne)\b',n):return False
    return bool(re.search(r'\b(?:numeros?|telephones?|contacts?|carnet|personnes?|destinataires?|qui)\b',n) and re.search(r'\b(?:autorise\w*|habilite\w*|autorisation\w*|permissions?|acces|carnet|contacts?|destinataires?|solliciter|contacter)\b',n))
def contact_report(q=''):
    import catherine_access as access
    rows=access.contacts()
    owner=next((x for x in rows if x['id']=='owner' and x.get('accord_contact')=='proprietaire'),None)
    guests=access.guests()
    if not owner:raise ValueError('Proprietaire introuvable')
    show_numbers=bool(re.search(r'\b(?:numeros?|telephones?)\b',fold(q)))
    def label(r):
        return r['nom']+(' ('+access.norm(r['telephone'])+')' if show_numbers else '')
    if re.search(r'\b(?:combien|nombre)\b',fold(q)):
        return f'{1+len(guests)} numero(s) autorise(s) a solliciter Catherine, dont le proprietaire.'
    import catherine_roles as roles
    return 'Proprietaire : '+label(owner)+'. Contacts autorises : '+(', '.join(label(r)+' ['+roles.LABELS[roles.profile(r)[0]]+']' for r in guests.values()) or 'aucun')+'. Droits selon profil.'
def detect(q):
    journal=sms_history_intent(q)
    if journal:return journal
    if unknown_policy_intent(q):return ('unknown_policy',)
    n=re.sub(r'^catherine\s*[,!:]?\s*','',fold(q.strip()))
    if re.search(r'\b(envoie|envoyer|appelle|appeler|supprime|efface|modifie|installe|execute|transfere|ajoute|bloque)\b',n):return None
    if contact_intent(q):return ('contacts',q)
    if re.search(r'\b(mails?|emails?|courriels?|messagerie)\b',n):
        if re.search(r'\b(combien|nombre|compte|non lus|nouveaux|aujourd.hui|hier)\b',n):
            return ('mail_count','today' if re.search(r'aujourd.hui',n) else 'yesterday' if 'hier' in n else 'unread')
        if re.search(r'\b(lis|lecture|resume|bilan|derniers?|consulte|quels)\b',n):return ('mail_review',)
    if re.search(r'\b(appels?|appele)\b',n) and re.search(r'\b(manques?|manquees?|qui|combien|journal|recus?)\b',n):return ('calls',)
    if re.search(r'\b(etat|statut|diagnostic|fonctionnement)\b',n) and re.search(r'\b(services?|systeme|telephone|ollama|usb|reseau|materiel|peripheriques?)\b',n):return ('health',)
    return None
def contacts():
    return contact_report()
def gmail_list(q,limit=100):
    g=api('gmail')
    return g,g.users().messages().list(userId='me',q=q,maxResults=limit).execute()
def count_mail(period='unread'):
    q='in:inbox is:unread';label='non lu(s)'
    t=datetime.datetime.now().astimezone().replace(hour=0,minute=0,second=0,microsecond=0)
    if period=='today':q='in:inbox after:'+str(int(t.timestamp()));label='reçu(s) aujourd’hui'
    if period=='yesterday':
        q='in:inbox after:'+str(int((t-datetime.timedelta(days=1)).timestamp()))+' before:'+str(int(t.timestamp()));label='reçu(s) hier'
    _,r=gmail_list(q)
    return f'Boîte support : {len(r.get("messages",[]))}'+(' ou plus' if r.get('nextPageToken') else '')+f' mail(s) {label}.'
def review_mail():
    from triage_ia import analyze
    g,r=gmail_list('in:inbox is:unread',3)
    msgs=r.get('messages',[])
    if not msgs:return 'Aucun mail non lu.'
    needed=0;unknown=0
    for item in msgs:
        m=g.users().messages().get(userId='me',id=item['id'],format='metadata',metadataHeaders=['Subject']).execute()
        h={x['name'].lower():x['value'] for x in m.get('payload',{}).get('headers',[])}
        try:needed+=int(analyze(h.get('subject',''),m.get('snippet',''))['reponse_necessaire'])
        except Exception:unknown+=1
    return f'{len(msgs)} derniers mails non lus analysés sur extrait : {needed} réponse(s) suggérée(s), {len(msgs)-needed-unknown} sans réponse, {unknown} à examiner. Bilan IA à vérifier.'
def adb(*args):
    from public_config import ADB,SERIAL
    if not SERIAL:raise RuntimeError('ADB serial not configured')
    return subprocess.run([str(ADB),'-s',SERIAL,*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=20,check=True).stdout
def sms_history(period='today',count_only=False,only_unknown=False,limit=250):
    import catherine_access as access
    import shlex
    # Windows local calendar boundaries, including daylight saving transitions.
    local=datetime.datetime.now()
    day=local.replace(hour=0,minute=0,second=0,microsecond=0)
    end=local
    if period=='yesterday':start=day-datetime.timedelta(days=1);end=day;label='Hier'
    elif period=='24h':start=datetime.datetime.fromtimestamp(time.time()-86400);label='24 dernieres heures'
    elif period=='7d':start=datetime.datetime.fromtimestamp(time.time()-604800);label='7 derniers jours'
    elif period=='week':start=day-datetime.timedelta(days=day.weekday());label='Cette semaine'
    elif period=='morning':start=day;end=min(local,day+datetime.timedelta(hours=12));label='Ce matin'
    else:start=day;label="Aujourd'hui"
    where=f'date>={int(start.timestamp()*1000)} AND date<{int(end.timestamp()*1000)}'
    cmd=' '.join(shlex.quote(x) for x in ('content','query','--uri','content://sms/inbox','--projection','_id:address:date','--where',where))
    raw=adb('shell',cmd)
    if re.search(r'Exception|Permission Denial|Error|Unknown URI|not found',raw,re.I):raise RuntimeError('Journal SMS inaccessible')
    rows=access.contacts()
    contacts={}
    for r in rows:contacts.setdefault(access.norm(r['telephone']),[]).append(r)
    allowed=set(access.guests())|{access.norm(r['telephone']) for r in rows if r['id']=='owner'}
    grouped={};seen=set()
    for line in raw.splitlines():
        if not line.strip():continue
        if line.strip()=='No result found.':continue
        m=re.fullmatch(r'Row: \d+ _id=(\d+), address=(.*?), date=(\d+)',line.strip())
        if not m:raise RuntimeError('Format du journal SMS inconnu')
        id,addr,stamp=m.groups()
        if id in seen:continue
        seen.add(id)
        num=access.norm(addr) if re.fullmatch(r'[+\d ().-]+',addr) else addr
        if only_unknown and num in allowed:continue
        matches=contacts.get(num,[])
        name=matches[0]['nom'] if len(matches)==1 else (num if num else 'Expediteur inconnu')
        key=num or addr
        if key not in grouped:grouped[key]=[name,0,int(stamp)]
        grouped[key][1]+=1;grouped[key][2]=max(grouped[key][2],int(stamp))
    if not grouped:return label+' : aucun SMS recu'+(' de numero non autorise' if only_unknown else '')+'.'
    total=sum(x[1] for x in grouped.values())
    head=f'{label} : {total} SMS recu(s), {len(grouped)} expediteur(s)'+(' non autorise(s)' if only_unknown else '')+'.'
    if count_only:return head
    items=[f'{name} ({n})' for name,n,_ in sorted(grouped.values(),key=lambda x:x[2],reverse=True)]
    text=head+' '+', '.join(items)+'.'
    if len(text)<=limit:return text
    shown=[]
    for item in items:
        candidate=head+' '+', '.join(shown+[item])+f'. +{len(items)-len(shown)-1} autre(s).'
        if len(candidate)>limit:break
        shown.append(item)
    return head+(' '+', '.join(shown)+'.' if shown else '')+f' +{len(items)-len(shown)} autre(s).'
def calls():
    since=int(time.time()*1000)-86400000
    out=adb('shell',f"content query --uri content://call_log/calls --projection _id:date:type --where 'type=3 AND date>{since}'")
    if re.search(r'Exception|Permission Denial|Error while accessing',out,re.I):raise RuntimeError('Journal inaccessible')
    return f'{sum(1 for r in out.splitlines() if r.startswith("Row: "))} appel(s) manqué(s) sur les dernières 24 heures.'
def health():
    result=[]
    try:
        r=requests.get('http://127.0.0.1:11434/api/tags',timeout=5);r.raise_for_status();result.append('Ollama OK')
    except Exception:result.append('Ollama indisponible')
    try:result.append('USB OK' if adb('get-state').strip()=='device' else 'USB indisponible')
    except Exception:result.append('USB indisponible')
    try:
        h=json.loads((ROOT/'sms-service-status.json').read_text(encoding='utf-8'))
        age=(datetime.datetime.now()-datetime.datetime.fromisoformat(h['time'])).total_seconds()
        result.append('SMS '+(h['state'] if 0<=age<1950 else 'signal ancien'))
    except Exception:result.append('SMS état inconnu')
    result.append('Gmail jeton présent' if (ROOT/'gmail.dpapi').exists() else 'Gmail à autoriser')
    return '; '.join(result)+'.'
def execute(a):
    if a[0]=='unknown_policy':
        from catherine_sms_policy import report
        return report()
    if a[0]=='sms_history':return sms_history(*a[1:])
    if a[0]=='contacts':return contact_report(a[1] if len(a)>1 else '')
    if a[0]=='mail_count':return count_mail(a[1])
    if a[0]=='mail_review':return review_mail()
    if a[0]=='calls':return calls()
    if a[0]=='health':return health()
    raise ValueError('Action non autorisée')
