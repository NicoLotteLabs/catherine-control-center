"""Create the owner locally; never commit the resulting CSV."""
import csv,sys
from pathlib import Path
from catherine_control_config import french_number
ROOT=Path(__file__).resolve().parent
p=ROOT/'contacts.csv'
if p.exists():sys.exit('contacts.csv already exists; edit through Control Center.')
name=input('Owner name: ').strip()
if not name:sys.exit('Name required')
num=french_number(input('French mobile number: '))
fields='id nom telephone email relation reponse_sms reponse_mail accord_contact ton consignes confidentialite'.split()
with p.open('x',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields,delimiter=';');w.writeheader()
    w.writerow(dict(id='owner',nom=name,telephone=num,relation='proprietaire',reponse_sms='non',reponse_mail='non',accord_contact='proprietaire',confidentialite='prive'))
print('Owner created. Start Control Center and choose a PIN.')
