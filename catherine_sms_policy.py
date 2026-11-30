"""Public SMS rules shared by Voice and SMS. No personal data."""
from catherine_control_config import DEFAULTS
UNKNOWN_REPLY=DEFAULTS['unknown_reply']
UNKNOWN_WINDOW=86400000

def current():
    from catherine_control_config import settings
    s=settings()
    return s['unknown_enabled']=='1',s['unknown_reply'],int(s['unknown_hours'])*3600000
def report():
    enabled,reply,window=current()
    return ('Reponse automatique active' if enabled else 'Reponse automatique desactivee')+' :\n'+reply+'\n\nLimite : une reponse par numero toutes les '+str(window//3600000)+' heures.'
