"""Local role policy. Authority is enforced by Python, never by the language model."""
import json,re,datetime
from contextlib import closing
RIGHTS=('general','sms_send','sms_read','calls_read','mail_read','mail_draft','instructions')
DEFAULTS={'blocked':set(),'guest':{'general'},'trusted':{'general','sms_send'}}
LABELS={'blocked':'Non autorise','guest':'Invite','trusted':'Utilisateur de confiance','admin':'Administrateur'}
def db():
    import catherine_control_config as cfg
    c=cfg.connect()
    c.execute('CREATE TABLE IF NOT EXISTS contact_roles(id TEXT PRIMARY KEY, number TEXT NOT NULL, role TEXT NOT NULL, rights TEXT NOT NULL)')
    c.commit();return c
def profile(contact):
    import catherine_access as a
    if contact['id']=='owner':return 'admin',set(RIGHTS)
    if contact.get('reponse_sms')!='auto_beta':return 'blocked',set()
    with closing(db()) as c:
        row=c.execute('SELECT role,rights FROM contact_roles WHERE id=? AND number=?',(contact['id'],a.norm(contact['telephone']))).fetchone()
    if not row:return 'guest',{'general'}
    try:
        role,rights=row[0],set(json.loads(row[1]))
        if role not in ('guest','trusted') or not rights<=set(RIGHTS):return 'blocked',set()
        return role,rights
    except (ValueError,TypeError):return 'blocked',set()
def store(id,role,rights):
    import catherine_access as a
    rights=set(rights)
    if role not in DEFAULTS or not rights<=set(RIGHTS) or (role=='blocked' and rights):raise ValueError('Habilitation invalide')
    r=next((x for x in a.contacts() if x['id']==id),None)
    if not r or id=='owner' or not a.valid_recipient(r):raise ValueError('Contact protege ou invalide')
    if (r.get('reponse_sms')=='auto_beta')!=(role!='blocked'):raise ValueError('Etat du carnet incoherent')
    with closing(db()) as c,c:
        c.execute('INSERT INTO contact_roles VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET number=excluded.number,role=excluded.role,rights=excluded.rights',(id,a.norm(r['telephone']),role,json.dumps(sorted(rights))))
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='delegated_pending'").fetchone():c.execute('DELETE FROM delegated_pending WHERE actor=? OR target=?',(id,id))
        c.execute('INSERT INTO control_audit(at,action) VALUES(?,?)',(datetime.datetime.now().isoformat(timespec='seconds'),'Habilitations : '+id+' / '+role))
def clear(id):
    with closing(db()) as c,c:
        c.execute('DELETE FROM contact_roles WHERE id=?',(id,))
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='delegated_pending'").fetchone():c.execute('DELETE FROM delegated_pending WHERE actor=? OR target=?',(id,id))
def current(number,right):
    import catherine_access as a
    r=a.guests().get(number)
    return r if r and right in profile(r)[1] else None
def target(id):
    import catherine_access as a
    r=a.resolve(id)
    if not r or not a.valid_recipient(r):return None
    return r if r['id']=='owner' or a.norm(r['telephone']) in a.guests() else None
