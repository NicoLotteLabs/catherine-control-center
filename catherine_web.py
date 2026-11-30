"""Bounded public lookup; fixed APIs, no arbitrary URL fetching, no private context."""
import datetime,json,re,unicodedata
import requests
from catherine_context import fold
UA={'User-Agent':'NicoLotteLabs-Catherine/1.0 (personal public-information assistant)'}
def safe(q):
    n=fold(q)
    return 2<=len(q)<=180 and not re.search(r'@|https?://|\\|[<>]|\b\d{5,}\b|\b(?:mon|ma|mes|notre|nos|ton|tes|prive|personnel|secret|password|token|identifiant|adresse|telephone|sms|mail|courriel|dossier|client|banque|sante|maladie|medicament|contact_a|contact_b|contact_c|owner|owner|assistant|catherine|nicolottelabs)\b',n)
def explicit(q):
    m=re.fullmatch(r'(?:cherche|recherche|verifie)(?:\s+sur\s+(?:internet|le web|wikipedia))?\s*[: ]\s*(.+)',q.strip(),re.I)
    return m[1].strip() if m else None
def weather_query(q):
    n=fold(q.strip())
    m=re.fullmatch(r'(?:quelle (?:est|sera) la |quel temps (?:fait.il|fera.t.il) |la )?(?:meteo|temps)(?:\s+(aujourd.hui|demain))?\s+(?:a|pour|sur)\s+([a-z][a-z \-]{1,45}?)(?:\s+(aujourd.hui|demain))?\s*[?!.]?',n)
    if not m:return None
    city=m[2].strip();day=m[1] or m[3] or 'aujourd hui'
    return city,1 if day=='demain' else 0
def auto_public(q):
    if not safe(q):return False
    n=fold(q)
    return bool(re.search(r'\b(?:planete|astronomie|constellation|galaxie|physique|chimie|mathematiques|geologie|photosynthese|dinosaure|volcan|gravitation|systeme solaire)\b',n) and not re.search(r'\b(?:actuel|actuellement|aujourd.hui|demain|derniere|recent|prix|horaire|actualite)\b',n))
def get_json(url,params):
    with requests.get(url,params=params,headers=UA,timeout=(5,10),allow_redirects=False,stream=True) as r:
        if r.status_code!=200:raise RuntimeError('Source indisponible')
        raw=bytearray()
        for chunk in r.iter_content(8192):
            raw.extend(chunk)
            if len(raw)>300000:raise RuntimeError('Réponse trop volumineuse')
        return json.loads(raw)
def wiki(q):
    data=get_json('https://fr.wikipedia.org/w/api.php',{'action':'query','generator':'search','gsrsearch':q,'gsrlimit':2,'prop':'extracts|info','exintro':1,'explaintext':1,'exchars':700,'inprop':'url','format':'json'})
    pages=sorted(data.get('query',{}).get('pages',{}).values(),key=lambda x:x.get('index',999))
    out=[]
    for p in pages:
        id=p.get('pageid')
        txt=' '.join(str(p.get('extract','')).split())
        if type(id) is int and id>0 and txt and not re.search(r'peut (?:designer|faire reference)|page d.homonymie',fold(txt[:120])):
            out.append({'title':str(p.get('title',''))[:80],'extract':txt[:600],'url':'https://fr.wikipedia.org/wiki/Special:Redirect/page/'+str(id)})
    return out
def weather(q):
    m=weather_query(q)
    if not m:return None
    city,day=m
    loc=get_json('https://geocoding-api.open-meteo.com/v1/search',{'name':city,'count':5,'language':'fr','format':'json'}).get('results',[])
    loc=[x for x in loc if fold(x.get('name',''))==city]
    if not loc:return 'Ville non trouvée. Précise le nom de la commune.'
    # Catherine is configured for France; no assumption for ambiguous places abroad.
    fr=[x for x in loc if x.get('country_code')=='FR']
    if len(fr)!=1:return 'Ville ambiguë ou hors France. Il faut préciser la commune.'
    x=fr[0]
    data=get_json('https://api.open-meteo.com/v1/forecast',{'latitude':x['latitude'],'longitude':x['longitude'],'daily':'temperature_2m_min,temperature_2m_max,precipitation_probability_max','forecast_days':2,'timezone':'Europe/Paris'})
    d=data['daily']
    return f"{x['name']} {d['time'][day]} : {d['temperature_2m_min'][day]} à {d['temperature_2m_max'][day]} C, risque de pluie {d['precipitation_probability_max'][day]} pour cent. Prévision Open-Meteo.com, consultée {datetime.date.today():%d/%m/%Y}."
def lookup(q,channel='sms',automatic=False):
    q=q.strip()
    if not safe(q):return None
    if weather_query(q):
        try:return weather(q)
        except Exception:return 'Prévision météo indisponible. Je ne vais pas inventer.'
    if automatic and not auto_public(q):return None
    if re.search(r'\b(?:aujourd.hui|demain|actuel|actuellement|derniere|recent|actualite|prix|horaire|ouvert|ferme|reservation)\b',fold(q)):
        return 'Mon outil encyclopédique ne vérifie pas les informations en temps réel. Il faut une source dédiée.'
    try:pages=wiki(q)
    except Exception:return 'Recherche encyclopédique indisponible.'
    if not pages:return 'Aucune source encyclopédique exploitable.'
    # Quoted extracts, not invented conclusions; no external page instructions executed.
    p=pages[0]
    date=datetime.date.today().strftime('%d/%m/%Y')
    if channel=='sms':
        tail=f' Source : {p["url"]} - {date}.'
        head=f'Wikipedia, {p["title"][:35]} : '
        budget=max(40,270-len(head)-len(tail))
        extract=p['extract']
        part=extract[:budget]
        if len(extract)>budget:part=part.rsplit(' ',1)[0]+'...'
        return head+part+tail
    return '\n\n'.join(f'{x["title"]} : {x["extract"]}\nSource : {x["url"]} (consultée le {date})' for x in pages)+'\nExtraits encyclopédiques, non recoupés par une source indépendante.'
