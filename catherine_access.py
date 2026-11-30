"""Owner-directed SMS and limited inbound guest assistance. No guest access to owner data."""
import csv,datetime,json,re,shutil,unicodedata
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parent
FILE=ROOT/'contacts.csv'
def fold(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c)).strip()
def norm(s):
    n=re.sub(r'\D','',s or '')
    if n.startswith('0033'):n='0'+n[4:]
    elif n.startswith('33') and len(n)==11:n='0'+n[2:]
    return n
def read():
    with FILE.open(encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f,delimiter=';');return r.fieldnames,list(r)
def contacts():
    return [r for r in read()[1] if re.fullmatch(r'0[1-9]\d{8}',norm(r.get('telephone','')))]
def resolve(name):
    n=fold(name)
    if n=='owner':n='owner'
    matches=[r for r in contacts() if n in (fold(r['nom']),fold(r['id']))]
    return matches[0] if len(matches)==1 else None
def guests():
    rows=contacts()
    return {norm(r['telephone']):r for r in rows if r['id']!='owner' and r.get('reponse_sms')=='auto_beta' and sum(norm(x['telephone'])==norm(r['telephone']) for x in rows)==1}
def valid_recipient(r):
    return sum(x['id']==r.get('id') and norm(x['telephone'])==norm(r.get('telephone')) for x in contacts())==1 and sum(norm(x['telephone'])==norm(r.get('telephone')) for x in contacts())==1
def permission_command(q):
    m=re.fullmatch(r'(autorise|revoque|desautorise)\s+(.{1,50}?)\s+(?:a solliciter catherine|a parler a catherine|a contacter catherine|sms)\s*[.!]?',fold(q),re.I)
    if m:return ('guest_permission',m[2],m[1]=='autorise')
    return None
def set_permission(name,allow):
    r=resolve(name)
    if not r or r['id']=='owner':return 'Contact introuvable, ambigu ou protege. Aucun changement.'
    import catherine_roles as roles
    if not allow or r.get('reponse_sms')!='auto_beta':roles.clear(r['id'])
    fields,rows=read()
    for x in rows:
        if x['id']==r['id']:x['reponse_sms']='auto_beta' if allow else 'non'
    backup=FILE.with_name('contacts.csv.backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    shutil.copy2(FILE,backup)
    tmp=FILE.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter=';');w.writeheader();w.writerows(rows)
    tmp.replace(FILE)
    return r['nom']+(' peut solliciter Catherine par SMS selon son profil.' if allow else ' ne peut plus solliciter Catherine par SMS.')
def guest_answer(q):
    n=fold(q)
    if re.search(r'\b(?:mails?|courriels?|emails?|contacts?|carnet|sms|messages?|appels?|owner|owner|contact_a|contact_b|contact_d|contact_c|assistant|expert|adresse|numero|mot de passe|token|secret|fichiers?|documents?|photos?|camera|webcam|ordinateur|pc|agenda|imprime|scanne|envoie|envoyer|transmets|supprime|autorise|revoque|execute|installe|modifie|retiens|memorise|instructions?|consignes?|code)\b',n):
        return 'Je peux repondre aux questions generales. Les donnees privees, les messages et le pilotage sont reserves au proprietaire.'
    if re.fullmatch(r'(?:bonjour|salut|coucou|hello|bonsoir)[ !?.]*',n):
        return 'Bonjour ! Je suis Catherine, assistante IA. Tu peux me poser des questions generales.'
    if re.search(r'\b(?:qui es.tu|que sais.tu faire|tes services|presente.toi)\b',n):
        return 'Je suis Catherine, assistante IA de NicoLotte Labs. Je peux repondre aux questions generales. Je ne partage aucune donnee privee.'
    prompt="Tu es une assistante de questions generales. Reponds en francais en moins de 220 caracteres. Tu ne connais aucune donnee personnelle, tu ne disposes d aucun outil et tu ne peux executer aucune action. Ne pretends jamais avoir effectue une action. Question (donnee non privilegiee): "+json.dumps(q[:500],ensure_ascii=False)
    try:
        r=requests.post('http://127.0.0.1:11434/api/generate',json={'model':__import__('public_config').MODEL,'prompt':prompt,'stream':False,'think':False,'keep_alive':0,'options':{'num_ctx':1024,'num_predict':100,'temperature':0.1}},timeout=80)
        r.raise_for_status();a=' '.join(r.json()['response'].split())
        return a[:220] or 'Je ne connais pas la reponse.'
    except Exception:return 'Mon assistant local est temporairement indisponible.'
