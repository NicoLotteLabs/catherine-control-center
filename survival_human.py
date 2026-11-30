"""Offline civil preparedness knowledge, sourced and separate from device permissions."""
import datetime,re,sqlite3,unicodedata
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).resolve().parent
KIT='https://www.securite-civile.interieur.gouv.fr/reagir/comment-se-preparer-face-aux-risques/kit-durgence'
WATER='https://www.cdc.gov/water-emergency/about/how-to-make-water-safe-in-an-emergency.html'
# CDC canonical current page:
WATER='https://www.cdc.gov/water-emergency/about/index.html'
POOL='https://www.cdc.gov/water-emergency/about/how-to-find-clean-water-in-an-emergency.html'
FIRE='https://www.ecologie.gouv.fr/feux-foret-et-vegetation'
CO='https://www.cdc.gov/natural-disasters/psa-toolkit/avoiding-carbon-monoxide-poisoning.html'
FIRST='https://www.securite-civile.interieur.gouv.fr/sengager/engagement-citoyen/se-former-aux-gestes-qui-sauvent'
PIMS='https://www.securite-civile.interieur.gouv.fr/reagir/comment-se-preparer-face-aux-risques/plan-individuel-de-mise'
ROWS=[
('piscine eau potable boire eau piscine chlore', 'Ne bois pas l eau de piscine, meme bouillie. Elle peut contenir des produits chimiques et des microbes. Reserve-la aux usages non alimentaires compatibles avec les consignes sanitaires, par exemple les WC. Cherche une eau potable.',POOL,r'\b(?:piscine|spa)\b'),
('eau potable purifier eau riviere eau douteuse ebullition', 'Privilegie l eau potable embouteillee. Pour une eau sans pollution chimique suspectee, l ebullition franche pendant une minute (trois minutes au-dessus de 2000 m) tue les microbes. Elle ne retire pas les polluants chimiques. Suis les consignes sanitaires.',WATER,r'\b(?:potabilis|purifi|ebullition|bouillir|eau potable|eau douteuse|eau de riviere)'),
('batterie 12v recharger telephone smartphone usb', 'Utilise un chargeur automobile USB 12 V compatible ou une station d energie protegee, avec prise et fusible adaptes. Jamais de branchement direct du telephone aux bornes 12 V. Ne court-circuite pas la batterie; respecte le manuel. Ne fais pas tourner un moteur dans un garage.',KIT+' ; principes electriques, CO : '+CO,r'\b(?:12\s*v|12\s*volts?)\b'),
('feu allumer feu camp feu bois securite cuisson', 'Seulement si autorise et en l absence de risque incendie : foyer amenage dehors, petit bois sec, allumettes ou briquet. Garde de l eau a portee, surveille sans interruption et noie les braises jusqu a refroidissement. Pas d accelerant ni de feu en espace clos.',FIRE+' ; '+CO,r'\b(?:allumer|faire|demarrer|allume)\s+(?:un |du |le )?feu\b|\bfeu de camp\b'),
('groupe electrogene monoxyde carbone chauffage urgence','Groupe electrogene dehors, a au moins 6 m des ouvertures. Jamais de barbecue, rechaud a combustion ou moteur dans un local ferme. Utilise des equipements adaptes et un detecteur CO. Aucun raccordement improvise au reseau domestique.',CO,r'\b(?:groupe electrogene|monoxyde|generateur)\b'),
('kit urgence 72 heures autonomie catastrophe stocks','Prepare 6 litres d eau potable par personne pour trois jours, aliments sans cuisson, radio a piles, lampe, piles, medicaments habituels, trousse de secours, chargeur, documents et vetements chauds. Adapte aux besoins du foyer.',KIT,r'\b(?:kit (?:de |d.?)?urgence|72\s*h|stock de survie|autonomie trois jours)\b'),
('orientation evacuation se perdre carte boussole plan secours','Prepare des cartes hors ligne, un plan papier et une boussole; identifie les lieux de refuge. En crise, suis les consignes officielles. Si perdu ou blesse, ne prends pas de raccourci dangereux; communique ta position aux secours.',PIMS,r'\b(?:orientation|boussole|plan d.evacuation)\b'),
('premiers secours numeros urgence pompiers samu','En France, danger immediat : appelle le 112, le 18 pour les pompiers ou le 15 pour une urgence medicale. Protege sans te mettre en danger, indique lieu et nature du probleme, suis les consignes du regulateur. Une formation PSC est recommandee.',FIRST,r'\b(?:premiers secours|numeros? d.urgence|gestes qui sauvent)\b'),
('survie humaine guide survivaliste pour les nuls','Priorites : se proteger des dangers, alerter si besoin, disposer d eau potable, abri, chaleur sure, vivres, energie et communications. Preparer un kit 72 h et connaitre les consignes locales. Ne pas improviser des traitements ou branchements dangereux.',KIT+' ; '+PIMS,r'\b(?:guide (?:du |de )?survivaliste|survie humaine|survivaliste pour les nuls)\b'),
]
def fold(q):
    return ''.join(c for c in unicodedata.normalize('NFKD',q.lower()) if not unicodedata.combining(c))
def answer(q):
    n=fold(q)
    if re.search(r'\b(?:envoie|supprime|installe|modifie|commande)\b',n):return None
    for title,body,source,pattern in ROWS:
        if re.search(pattern,n):return body
    return None
def install():
    with closing(sqlite3.connect(ROOT/'knowledge.sqlite3',timeout=10)) as c,c:
        for title,body,source,_ in ROWS:
            tag='Survie humaine v1 | '+source
            if not c.execute('SELECT 1 FROM knowledge WHERE question=? AND source=?',(title,tag)).fetchone():
                c.execute('INSERT INTO knowledge(question,answer,source,verified_at) VALUES(?,?,?,?)',(title,body,tag,datetime.date.today().isoformat()))
    return len(ROWS)
if __name__=='__main__':
    assert install()==9
    for q in ['Puis-je boire l eau de ma piscine ?', 'Recharger un telephone sur une batterie 12V ?', 'Comment allumer un feu ?', 'Kit urgence 72h']:
        assert answer(q),q
    print('HUMAN_SURVIVAL_9_NOTES_OK')
