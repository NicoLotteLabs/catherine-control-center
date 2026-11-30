"""Delegated SMS commands. No owner context, no implicit actions."""
import hashlib,hmac,re,secrets
import catherine_roles as roles
import catherine_access as access
TTL=3600000
def init(c):
    c.execute('CREATE TABLE IF NOT EXISTS delegated_pending(sender TEXT PRIMARY KEY, actor TEXT, target TEXT, target_number TEXT, body TEXT, salt TEXT, digest TEXT, expires INTEGER, failures INTEGER NOT NULL DEFAULT 0)')
    c.commit()
def digest(salt,code):return hashlib.sha256((salt+code).encode()).hexdigest()
def deliver(c,number,right,text):
    import catherine_sms_service as s
    r=roles.current(number,right)
    if not r:return False
    s.send(c,r,s.signed(text));return True
def tell(c,number,text):
    import catherine_sms_service as s
    r=access.guests().get(number)
    if r:s.send(c,r,s.signed(text))
def relay_body(actor,body):
    import catherine_sms_service as s
    return s.ascii_text('De la part de '+actor['nom']+' : '+body+' - Transmis par Catherine')
def prepare(c,number,action):
    import catherine_sms_service as s
    actor=roles.current(number,'sms_send')
    if not actor:return tell(c,number,'Envoi de SMS non autorise pour ton profil.')
    target=roles.target(action[1])
    if not target:return tell(c,number,'Destinataire non autorise ou ambigu. Aucun SMS envoye.')
    body=relay_body(actor,action[2])
    if not body or len(body)>300:return tell(c,number,'Message trop long avec la signature. Raccourcis-le.')
    code=f'{secrets.randbelow(1000000):06d}';salt=secrets.token_hex(16)
    preview=f'A {target["nom"]} : {body}. CONFIRME {code} (60 min).'
    if len(s.signed(preview))<len(s.ascii_text(preview))+len(s.SIGNATURE):
        return tell(c,number,'Message trop long pour une confirmation complete. Raccourcis-le.')
    init(c)
    with c:
        c.execute('DELETE FROM delegated_pending WHERE expires<=? OR sender=?',(s.now(),number))
        c.execute('INSERT INTO delegated_pending VALUES(?,?,?,?,?,?,?,?,0)',(number,actor['id'],target['id'],access.norm(target['telephone']),body,salt,digest(salt,code),s.now()+TTL))
    try:
        if not deliver(c,number,'sms_send',preview):
            with c:c.execute('DELETE FROM delegated_pending WHERE sender=?',(number,))
    except Exception:
        with c:c.execute('DELETE FROM delegated_pending WHERE sender=?',(number,))
        raise
def confirm(c,number,code):
    import catherine_sms_service as s
    init(c)
    actor=roles.current(number,'sms_send')
    row=c.execute('SELECT actor,target,target_number,body,salt,digest,expires,failures FROM delegated_pending WHERE sender=?',(number,)).fetchone()
    if not actor or not row or row[0]!=actor['id'] or row[6]<=s.now():
        with c:c.execute('DELETE FROM delegated_pending WHERE sender=?',(number,))
        return tell(c,number,'Aucune demande valide a confirmer. Aucun SMS envoye.')
    if not hmac.compare_digest(digest(row[4],code),row[5]):
        with c:
            if row[7]>=2:c.execute('DELETE FROM delegated_pending WHERE sender=?',(number,))
            else:c.execute('UPDATE delegated_pending SET failures=failures+1 WHERE sender=?',(number,))
        return tell(c,number,'Code incorrect. Aucun SMS envoye.')
    # Consume before delivery; no replay, including after uncertain delivery.
    with c:c.execute('DELETE FROM delegated_pending WHERE sender=?',(number,))
    actor=roles.current(number,'sms_send');target=roles.target(row[1])
    if not actor or actor['id']!=row[0] or not target or access.norm(target['telephone'])!=row[2]:
        return tell(c,number,'Habilitation ou destinataire modifie. Aucun SMS envoye.')
    try:s.send(c,target,row[3])
    except Exception:return tell(c,number,'Envoi non confirme. Verifie avant de recommencer.')
    return tell(c,number,'SMS transmis a '+target['nom']+'.')
def action_right(action):
    kind=action[0]
    if kind=='shared':
        return {'sms_history':'sms_read','calls':'calls_read','mail_count':'mail_read','mail_review':'mail_read'}.get(action[1][0])
    if kind=='calls':return 'calls_read'
    if kind in ('mail','mail_new','mail_next'):return 'mail_read'
    if kind=='draft':return 'mail_draft'
    if kind.startswith('instructions_'):return 'instructions'
    return None
def handle(c,number,q):
    import catherine_sms_service as s
    import catherine_tools as t
    import catherine_learning as learning
    actor=access.guests().get(number)
    if not actor:return
    if re.fullmatch(r'ANNULE(?:\s+SMS)?',q.strip(),re.I):
        init(c)
        with c:c.execute('DELETE FROM delegated_pending WHERE sender=?',(number,))
        return tell(c,number,'Demande annulee.')
    if re.fullmatch(r'(?:quels? sont mes droits|mes droits|mes habilitations|mon profil|que puis.je faire)(?:\s*[?!])?',access.fold(q.strip())):
        role,rights=roles.profile(actor)
        labels={'general':'questions generales','sms_send':'envoi SMS avec confirmation','sms_read':'journal SMS','calls_read':'appels','mail_read':'mails','mail_draft':'brouillons','instructions':'consignes'}
        return tell(c,number,'Profil : '+roles.LABELS[role]+'. Droits : '+(', '.join(labels[k] for k in roles.RIGHTS if k in rights) or 'aucun')+'.')
    action=s.parse(q);kind=action[0]
    if kind=='confirm':return confirm(c,number,action[1])
    if kind=='send':return prepare(c,number,action)
    if kind in ('send_format','recipient_not_allowed'):
        return tell(c,number,'Format : Envoie un SMS a NOM : texte.' if roles.current(number,'sms_send') else 'Envoi de SMS non autorise.')
    right=action_right(action)
    if right:
        if not roles.current(number,right):return tell(c,number,'Cette fonction est reservee aux utilisateurs habilites.')
        try:
            if kind=='shared':result=t.execute(action[1])
            elif kind=='calls':result=t.calls()
            elif kind=='mail':result=t.count_mail()
            elif kind in ('mail_new','mail_next'):result=t.review_mail()
            elif kind=='draft':
                import catherine_drafts as drafts
                result='Brouillon (non envoye) : '+drafts.draft(action[1])
            elif kind.startswith('instructions_'):
                # Keep the existing instruction validation and never route to owner reply.
                return learning.handle(c,action,lambda conn,text:deliver(conn,number,right,text))
            else:return
        except Exception:result='Consultation temporairement indisponible.'
        return deliver(c,number,right,result)
    if kind in ('qa','capability','web_lookup','unsupported','status','ignore') or (kind=='shared' and action[1][0]=='unknown_policy'):
        if not roles.current(number,'general'):return tell(c,number,'Questions generales non autorisees.')
        result=t.execute(('unknown_policy',)) if kind=='shared' else access.guest_answer(q)
        return deliver(c,number,'general',result)
    return tell(c,number,'Action reservee au proprietaire. Aucun changement effectue.')
