"""Read-only communication journals for the owner PIN session."""
import datetime
import tkinter as tk
from tkinter import ttk
import catherine_control_config as cfg

def call_rows(days, direction='Tous'):
    rows=cfg.journal('calls',days)
    groups={'Entrants':{'Entrant'},'Sortants':{'Sortant'},'Manques / refuses':{'Manque','Rejete','Bloque'}}
    return rows if direction=='Tous' else [r for r in rows if r[3] in groups[direction]]

def mail_rows(days, direction='Tous', service=None):
    if service is None:
        from google_local import api
        service=api('gmail')
    messages=service.users().messages()
    scope={'Tous':'{in:inbox in:sent}','Entrants':'in:inbox','Sortants':'in:sent','Non lus':'in:inbox is:unread','Brouillons':'in:drafts'}[direction]
    q=scope+' newer_than:'+str(int(days))+'d'
    ids=messages.list(userId='me',q=q,maxResults=50).execute().get('messages',[])
    rows=[]
    for item in ids:
        m=messages.get(userId='me',id=item['id'],format='metadata',metadataHeaders=['From','To','Subject']).execute()
        h={x['name'].lower():x['value'] for x in m.get('payload',{}).get('headers',[])}
        labels=set(m.get('labelIds',[]))
        typ='Brouillon' if 'DRAFT' in labels else 'Sortant' if 'SENT' in labels else 'Entrant'
        stamp=int(m.get('internalDate',0))
        date=datetime.datetime.fromtimestamp(stamp/1000).strftime('%d/%m/%Y %H:%M') if stamp else ''
        peer=h.get('to','') if typ in ('Sortant','Brouillon') else h.get('from','')
        state='Non lu' if 'UNREAD' in labels else 'Envoye' if typ=='Sortant' else 'Brouillon' if typ=='Brouillon' else 'Lu'
        rows.append((stamp,(date,typ,peer,h.get('subject','(Sans objet)'),state)))
    return [r for _,r in sorted(rows,key=lambda x:x[0],reverse=True)]

def journal_ui(center,f,kind):
    calls=kind=='calls'
    center.heading(f,'Journal telephonique' if calls else 'Journal des mails',
        'Appels entrants, sortants et manques. Consultation uniquement.' if calls else 'Boite de reception, mails envoyes et brouillons. Consultation uniquement ; 50 messages maximum par recherche.')
    bar=ttk.Frame(f);bar.pack(fill='x')
    period=tk.StringVar(value='7');direction=tk.StringVar(value='Tous');summary=tk.StringVar(value='Clique sur Actualiser.')
    ttk.Label(bar,text='Periode').pack(side='left')
    ttk.Combobox(bar,textvariable=period,values=('1','2','7','30'),state='readonly',width=4).pack(side='left',padx=5)
    ttk.Label(bar,text='jours').pack(side='left')
    options=('Tous','Entrants','Sortants','Manques / refuses') if calls else ('Tous','Entrants','Sortants','Non lus','Brouillons')
    chooser=ttk.Combobox(bar,textvariable=direction,values=options,state='readonly',width=19)
    chooser.pack(side='left',padx=8)
    ttk.Label(f,textvariable=summary,style='Muted.TLabel').pack(anchor='w',pady=4)
    cols=[('date','Date / heure',145),('name','Contact',170),('num','Numero',140),('type','Direction',115),('duration','Duree (s)',90)] if calls else [('date','Date / heure',145),('type','Direction',100),('peer','Correspondant',235),('subject','Objet',340),('state','Etat',90)]
    tree=center.table(f,cols,height=12)
    def refresh(event=None):
        d=int(period.get());k=direction.get()
        center.fill(tree,[]);summary.set('Consultation en cours...')
        def done(rows):
            center.fill(tree,rows)
            summary.set(str(len(rows))+' resultat(s) - '+k+(' (50 maximum)' if not calls else ''))
        center.async_run(lambda:call_rows(d,k) if calls else mail_rows(d,k),done)
    ttk.Button(bar,text='Actualiser',style='Accent.TButton',command=refresh).pack(side='left')
    chooser.bind('<<ComboboxSelected>>',refresh)
