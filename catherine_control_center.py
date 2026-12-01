"""Catherine Control Center V1.0 - local Windows administration."""
import tkinter as tk
from tkinter import ttk,messagebox
import threading,queue,time
from pathlib import Path
import catherine_control_config as cfg
import catherine_voice_pin as pin
import catherine_tools as tools
import catherine_roles as roles
class Center:
    def __init__(self,root):
        self.root=root;self.events=queue.Queue();self.generation=0;self.unlocked=False
        root.title('Catherine Control Center V1.4.0 | NicoLotte Labs')
        root.geometry('1100x720');root.minsize(760,560);root.configure(bg='#10151f')
        style=ttk.Style(root);style.theme_use('clam')
        bg='#151c29';panel='#1c2535';fg='#edf2fb';muted='#a9b8cb';accent='#51c8b7'
        style.configure('.',background=bg,foreground=fg,font=('Segoe UI',10))
        style.configure('TFrame',background=bg)
        style.configure('TLabel',background=bg,foreground=fg)
        style.configure('Header.TLabel',background=bg,foreground=accent,font=('Segoe UI',19,'bold'))
        style.configure('Muted.TLabel',background=bg,foreground=muted)
        style.configure('TButton',background='#2c3b50',foreground=fg,borderwidth=0,padding=(11,7))
        style.map('TButton',background=[('active','#415875'),('disabled','#222b38')],foreground=[('disabled','#758399')])
        style.configure('Accent.TButton',background=accent,foreground='#102722',font=('Segoe UI',10,'bold'))
        style.map('Accent.TButton',background=[('active','#82e1d2')],foreground=[('active','#102722')])
        style.configure('TEntry',fieldbackground='#0e1520',foreground=fg,insertcolor=fg,padding=6,bordercolor='#34465d')
        style.configure('TCombobox',fieldbackground='#0e1520',foreground=fg,arrowcolor=fg)
        style.configure('TSpinbox',fieldbackground='#0e1520',foreground=fg,arrowcolor=fg)
        style.map('TCombobox',fieldbackground=[('readonly','#26364b')],foreground=[('readonly',fg)])
        style.configure('TCheckbutton',background=bg,foreground=fg,indicatorcolor='#293b50')
        style.map('TCheckbutton',indicatorcolor=[('selected',accent)],background=[('active',bg)])
        style.configure('TNotebook',background=bg,borderwidth=0)
        style.configure('TNotebook.Tab',background='#26354a',foreground=muted,padding=(12,9))
        style.map('TNotebook.Tab',background=[('selected','#38516b'),('active','#30435a')],foreground=[('selected','#ffffff')])
        style.configure('Treeview',background=panel,fieldbackground=panel,foreground=fg,rowheight=29,borderwidth=0)
        style.configure('Treeview.Heading',background='#2b3c53',foreground=fg,font=('Segoe UI',10,'bold'),padding=6)
        style.map('Treeview',background=[('selected','#376a86')],foreground=[('selected','#ffffff')])
        style.configure('TLabelframe',background=bg,bordercolor='#34465d')
        style.configure('TLabelframe.Label',background=bg,foreground=accent,font=('Segoe UI',10,'bold'))
        root.option_add('*Text.background','#0e1520');root.option_add('*Text.foreground',fg)
        root.option_add('*Text.insertBackground',fg);root.option_add('*Text.highlightThickness',1)
        root.option_add('*Text.highlightBackground','#34465d');root.option_add('*Text.relief','flat')
        top=ttk.Frame(root,padding=12);top.pack(fill='x')
        ttk.Label(top,text='CATHERINE  /  CONTROL CENTER',style='Header.TLabel').pack(side='left')
        self.clock=ttk.Label(top,text='Verrouille');self.clock.pack(side='right',padx=12)
        ttk.Button(top,text='Verrouiller',command=self.lock).pack(side='right')
        self.body=ttk.Frame(root,padding=12);self.body.pack(fill='both',expand=True)
        self.status=tk.StringVar(value='Administration locale - V1.4.0')
        ttk.Label(root,textvariable=self.status,relief='sunken',padding=5).pack(fill='x',side='bottom')
        self.lock();self.poll_id=root.after(200,self.poll)
        root.protocol('WM_DELETE_WINDOW',self.close)
    def close(self):
        self.root.after_cancel(self.poll_id);pin.lock_session();self.root.destroy()
    def lock(self):
        pin.lock_session();self.unlocked=False;self.generation+=1
        for w in self.body.winfo_children():w.destroy()
        self.clock.config(text='Verrouille')
        ttk.Label(self.body,text='Administration protegee',font=('Segoe UI',17)).pack(pady=(100,12))
        ttk.Label(self.body,text='Utilise le PIN Catherine existant. Session de 15 minutes.').pack()
        ttk.Button(self.body,text='Deverrouiller',command=self.unlock).pack(pady=20)
        self.status.set('Session verrouillee')
    def unlock(self):
        if not pin.authorize_session(self.root):return
        self.unlocked=True;self.generation+=1
        for w in self.body.winfo_children():w.destroy()
        self.tabs=ttk.Notebook(self.body);self.tabs.pack(fill='both',expand=True)
        for label,fn in [('Accueil',self.dashboard),('Contacts',self.contacts),('SMS',self.sms),('Appels',self.calls),('Mails',self.mail),('Consignes',self.instructions),('Journal technique',self.logs)]:
            f=ttk.Frame(self.tabs,padding=12);self.tabs.add(f,text=label);fn(f)
        self.status.set('Session proprietaire ouverte')
    def check(self):
        if not self.unlocked or not pin.session_active():self.lock();return False
        return True
    def guard(self,fn):
        if not self.check():return
        try:fn()
        except Exception as e:messagebox.showerror('Catherine',str(e),parent=self.root)
    def async_run(self,fn,done):
        if not self.check():return
        generation=self.generation
        self.status.set('Consultation en cours...')
        def work():
            try:self.events.put((generation,done,fn(),None))
            except Exception as e:self.events.put((generation,done,None,str(e)))
        threading.Thread(target=work,daemon=True).start()
    def poll(self):
        if self.unlocked:
            rem=pin.session_remaining()
            if not rem:self.lock()
            else:self.clock.config(text=f'PIN {rem//60:02}:{rem%60:02}')
        try:
            while True:
                gen,fn,result,error=self.events.get_nowait()
                if gen!=self.generation or not self.unlocked:continue
                if error:self.status.set('Erreur : '+error)
                else:
                    try:fn(result);self.status.set('Consultation terminee')
                    except Exception as e:self.status.set(str(e))
        except queue.Empty:pass
        self.poll_id=self.root.after(200,self.poll)
    def table(self,parent,columns,height=10):
        frame=ttk.Frame(parent);frame.pack(fill='both',expand=True,pady=6)
        tree=ttk.Treeview(frame,columns=[x[0] for x in columns],show='headings',height=height)
        for key,label,width in columns:tree.heading(key,text=label);tree.column(key,width=width,minwidth=60,stretch=True)
        bar=ttk.Scrollbar(frame,orient='vertical',command=tree.yview)
        hbar=ttk.Scrollbar(frame,orient='horizontal',command=tree.xview)
        tree.configure(yscrollcommand=bar.set,xscrollcommand=hbar.set)
        tree.grid(row=0,column=0,sticky='nsew');bar.grid(row=0,column=1,sticky='ns');hbar.grid(row=1,column=0,sticky='ew')
        frame.rowconfigure(0,weight=1);frame.columnconfigure(0,weight=1)
        tree.tag_configure('even',background='#1c2535');tree.tag_configure('odd',background='#202d3f')
        return tree
    def fill(self,tree,rows):
        tree.delete(*tree.get_children())
        for i,row in enumerate(rows):tree.insert('', 'end',values=row,tags=('odd' if i%2 else 'even',))
    def heading(self,f,title,description):
        ttk.Label(f,text=title,font=('Segoe UI',15,'bold')).pack(anchor='w')
        ttk.Label(f,text=description,wraplength=690,style='Muted.TLabel').pack(anchor='w',pady=(4,8))
    def dashboard(self,f):
        self.heading(f,'Services Catherine','Etat en direct sur ce PC. Aucun envoi declenche par le diagnostic.')
        text=tk.StringVar(value='Clique sur Actualiser pour interroger les services.')
        ttk.Label(f,textvariable=text,wraplength=900,font=('Segoe UI',12)).pack(anchor='w',pady=12)
        ttk.Button(f,text='Actualiser',command=lambda:self.async_run(tools.health,text.set)).pack(anchor='w')
        ttk.Label(f,text='Ollama : Qwen3 1.7B (configuration actuelle du service)\nMemoire : SQLite commune\nGmail : lecture seule\nSMS : quotas et autorisations conserves',justify='left').pack(anchor='w',pady=15)
    def contacts(self,f):
        self.heading(f,'Carnet & autorisations','Ajoute un contact ou sélectionne une ligne pour le modifier. Choisis un profil et ses droits. Les habilitations sont vérifiées par Catherine, pas par Ollama.')
        form=ttk.Labelframe(f,text='Fiche contact',padding=12);form.pack(fill='x',pady=(0,8))
        name=tk.StringVar();number=tk.StringVar(value='+33');email=tk.StringVar();role_var=tk.StringVar(value=roles.LABELS['blocked']);selected=[None];rights=set()
        mode=tk.StringVar(value='Nouveau contact')
        ttk.Label(form,textvariable=mode,style='Muted.TLabel').grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,7))
        ttk.Label(form,text='Nom').grid(row=1,column=0,sticky='w',padx=(0,10))
        ttk.Label(form,text='Téléphone · +33').grid(row=1,column=1,sticky='w')
        name_entry=ttk.Entry(form,textvariable=name,width=1);name_entry.grid(row=2,column=0,sticky='ew',padx=(0,10))
        phone_entry=ttk.Entry(form,textvariable=number,width=1);phone_entry.grid(row=2,column=1,sticky='ew')
        ttk.Label(form,text='Adresse e-mail (facultative)').grid(row=3,column=0,columnspan=2,sticky='w',pady=(9,0))
        email_entry=ttk.Entry(form,textvariable=email,width=1);email_entry.grid(row=4,column=0,columnspan=2,sticky='ew')
        role_row=ttk.Frame(form);role_row.grid(row=5,column=0,columnspan=2,sticky='ew',pady=(8,3))
        ttk.Label(role_row,text='Profil').pack(side='left',padx=(0,8))
        choices={roles.LABELS[k]:k for k in ('blocked','guest','trusted','admin')}
        combo=ttk.Combobox(role_row,textvariable=role_var,values=[roles.LABELS[k] for k in ('blocked','guest','trusted')],state='readonly',width=25);combo.pack(side='left')
        detail=tk.StringVar(value='0 droit')
        ttk.Label(role_row,textvariable=detail,style='Muted.TLabel').pack(side='left',padx=8)
        def update_detail():
            detail.set(str(len(rights))+' droit(s)')
        def preset(event=None):
            rights.clear();rights.update(roles.DEFAULTS.get(choices.get(role_var.get()),set()));update_detail()
        combo.bind('<<ComboboxSelected>>',preset)
        def permissions():
            if not self.check():return
            key=choices.get(role_var.get())
            if key in ('admin','blocked'):
                messagebox.showinfo('Habilitations','Profil fixe : choisis Invité ou Utilisateur de confiance pour personnaliser.',parent=self.root);return
            win=tk.Toplevel(self.root);win.title('Habilitations détaillées');win.transient(self.root);win.grab_set()
            box=ttk.Frame(win,padding=18);box.pack(fill='both',expand=True)
            labels={'general':'Questions générales','sms_send':'Envoyer des SMS aux contacts autorisés','sms_read':'Consulter le journal SMS','calls_read':'Consulter les appels','mail_read':'Consulter les mails','mail_draft':'Préparer des brouillons','instructions':'Lire et modifier les consignes permanentes'}
            flags={k:tk.BooleanVar(value=k in rights) for k in roles.RIGHTS}
            ttk.Label(box,text='Droits de '+(name.get() or 'ce contact'),font=('Segoe UI',14,'bold')).pack(anchor='w',pady=(0,10))
            for k in roles.RIGHTS:ttk.Checkbutton(box,text=labels[k],variable=flags[k]).pack(anchor='w',pady=4)
            ttk.Label(box,text='Les journaux, mails et consignes concernent Catherine.\nLa gestion des habilitations reste réservée au propriétaire.',style='Muted.TLabel').pack(anchor='w',pady=9)
            def apply():
                if not self.check():win.destroy();return
                rights.clear();rights.update(k for k in roles.RIGHTS if flags[k].get())
                if rights-{'general'}:role_var.set(roles.LABELS['trusted'])
                update_detail();win.destroy()
            ttk.Button(box,text='Appliquer',style='Accent.TButton',command=apply).pack(anchor='e')
            def expire():
                if not self.unlocked or not pin.session_active():win.destroy()
                else:win.after(300,expire)
            win.after(300,expire)
        ttk.Button(role_row,text='Droits détaillés',command=permissions).pack(side='right')
        form.columnconfigure(0,weight=1);form.columnconfigure(1,weight=1)
        bar=ttk.Frame(form);bar.grid(row=6,column=0,columnspan=2,sticky='ew')
        tree=self.table(f,[('name','Nom',150),('num','Téléphone',150),('mail','Adresse e-mail',220),('role','Accès SMS',125)],height=7)
        def normalize(event=None):
            try:number.set(cfg.french_number(number.get()))
            except ValueError:pass
        phone_entry.bind('<FocusOut>',normalize)
        def reload():
            tree.delete(*tree.get_children())
            for i,r in enumerate(cfg.contact_rows()):
                tree.insert('','end',iid=r['id'],values=(r['nom'],cfg.display_number(r.get('telephone','')),r.get('email',''),roles.LABELS[roles.profile(r)[0]]),tags=('odd' if i%2 else 'even',))
        def clear():
            selected[0]=None;mode.set('Nouveau contact')
            for item in tree.selection():tree.selection_remove(item)
            name.set('');number.set('+33');email.set('');role_var.set(roles.LABELS['blocked']);combo.config(state='readonly');preset();name_entry.focus_set()
        def select(event=None):
            sel=tree.selection()
            if not sel:return
            selected[0]=sel[0];row=tree.item(sel[0],'values')
            name.set(row[0]);number.set(row[1]);email.set(row[2]);contact=next(r for r in cfg.contact_rows() if r['id']==sel[0]);key,grants=roles.profile(contact);role_var.set(roles.LABELS[key]);rights.clear();rights.update(grants);update_detail();combo.config(state='disabled' if key=='admin' else 'readonly')
            mode.set('Propriétaire protégé' if sel[0]=='owner' else 'Modifier : '+row[0])
        def save():
            key=choices[role_var.get()]
            if key=='admin':raise ValueError('Le propriétaire est protégé')
            cfg.save_contact(selected[0],name.get(),number.get(),email.get(),key!='blocked',key,rights);reload();clear();self.status.set('Contact et droits enregistrés')
        tree.bind('<<TreeviewSelect>>',select);reload()
        ttk.Button(bar,text='Enregistrer',style='Accent.TButton',command=lambda:self.guard(save)).pack(side='left')
        ttk.Button(bar,text='Nouveau contact',command=clear).pack(side='left',padx=6)
        ttk.Button(bar,text='Actualiser',command=lambda:self.guard(reload)).pack(side='right')
    def sms(self,f):
        self.heading(f,'SMS : modele automatique','Le texte et le delai sont lus par le service SMS. Les quotas globaux restent actifs.')
        s=cfg.settings();enabled=tk.BooleanVar(value=s['unknown_enabled']=='1');hours=tk.StringVar(value=s['unknown_hours'])
        row=ttk.Frame(f);row.pack(fill='x')
        ttk.Checkbutton(row,text='Repondre aux numeros non autorises',variable=enabled).pack(side='left')
        ttk.Label(row,text='Delai (heures)').pack(side='left',padx=(20,5))
        ttk.Spinbox(row,from_=1,to=168,textvariable=hours,width=6).pack(side='left')
        txt=tk.Text(f,height=4,wrap='word',font=('Segoe UI',11));txt.insert('1.0',s['unknown_reply']);txt.pack(fill='x',pady=8)
        def save():
            cfg.save_settings({'unknown_enabled':'1' if enabled.get() else '0','unknown_hours':hours.get(),'unknown_reply':txt.get('1.0','end-1c')})
            txt.delete('1.0','end');txt.insert('1.0',cfg.settings()['unknown_reply']);self.status.set('Regles SMS enregistrees')
        ttk.Button(f,text='Enregistrer le modele',command=lambda:self.guard(save)).pack(anchor='w')
        self.journal_tab(f,'sms')
    def journal_tab(self,f,kind):
        row=ttk.Frame(f);row.pack(fill='x',pady=(10,0))
        ttk.Label(row,text='Journal des SMS recus' if kind=='sms' else 'Journal des appels').pack(side='left')
        days=tk.StringVar(value='1')
        ttk.Combobox(row,textvariable=days,values=('1','2','7','30'),state='readonly',width=5).pack(side='left',padx=6)
        ttk.Label(row,text='jours').pack(side='left')
        tree=self.table(f,[('date','Date / heure',145),('name','Contact',170),('num','Numero',140),('type','Type',100),('duration','Duree (s)',90)])
        def refresh():
            selected_days=int(days.get())
            self.async_run(lambda:cfg.journal(kind,selected_days),lambda x:self.fill(tree,x))
        ttk.Button(row,text='Actualiser',command=refresh).pack(side='left',padx=10)
    def calls(self,f):
        import catherine_communication_journal as journal
        journal.journal_ui(self,f,'calls')
    def mail(self,f):
        import catherine_communication_journal as journal
        tabs=ttk.Notebook(f);tabs.pack(fill='both',expand=True)
        inbox=ttk.Frame(tabs,padding=6);tabs.add(inbox,text='Journal des mails')
        journal.journal_ui(self,inbox,'mail')
        rules=ttk.Frame(tabs,padding=6);tabs.add(rules,text='Regles et modeles')
        self.mail_rules(rules)
    def mail_rules(self,f):
        self.heading(f,'Mails : configuration de tri','Le modele propose des brouillons uniquement. Aucun envoi automatique de mail.')
        s=cfg.settings();widgets={}
        for key,label,height in [('mail_rules','Consignes supplementaires de tri',3),('mail_template','Modele fixe facultatif (si reponse necessaire)',2),('mail_signature','Signature des propositions',2)]:
            ttk.Label(f,text=label).pack(anchor='w')
            txt=tk.Text(f,height=height,wrap='word',font=('Segoe UI',10));txt.insert('1.0',s[key]);txt.pack(fill='x',pady=3);widgets[key]=txt
        def save():
            cfg.save_settings({k:w.get('1.0','end-1c') for k,w in widgets.items()});self.status.set('Regles mails enregistrees')
        row=ttk.Frame(f);row.pack(fill='x')
        ttk.Button(row,text='Enregistrer les modeles',command=lambda:self.guard(save)).pack(side='left')
        tree=self.table(f,[('date','Date',170),('from','Expediteur',220),('subject','Objet',340),('state','Etat',80)],height=5)
        ttk.Button(row,text='Actualiser les 20 derniers mails',command=lambda:self.async_run(cfg.mail_headers,lambda x:self.fill(tree,x))).pack(side='left',padx=8)
    def instructions(self,f):
        self.heading(f,'Consignes permanentes','Memoire commune SMS et Voice. Retrait logique, pas de suppression definitive.')
        tree=self.table(f,[('id','ID',65),('text','Consigne',700),('state','Etat',85)])
        txt=tk.Text(f,height=4,wrap='word');txt.pack(fill='x')
        def reload():
            from contextlib import closing
            import catherine_learning as l
            with closing(pin.connect()) as c:
                l.init(c);self.fill(tree,[(i,t,'Active' if a else 'Archivee') for i,t,a in c.execute('SELECT id,text,active FROM instructions ORDER BY id')])
        def pick(event=None):
            if tree.selection():
                row=tree.item(tree.selection()[0],'values');txt.delete('1.0','end');txt.insert('1.0',row[1])
        tree.bind('<<TreeviewSelect>>',pick)
        def change(kind):
            t=txt.get('1.0','end-1c').strip()
            if kind=='instructions_add':act=(kind,t)
            else:
                if not tree.selection():raise ValueError('Selectionne une consigne')
                i=int(tree.item(tree.selection()[0],'values')[0])
                act=(kind,i,t) if kind=='instructions_edit' else (kind,i)
            result=pin.execute(act);cfg.audit('Consigne : '+kind);reload();self.status.set(result)
        row=ttk.Frame(f);row.pack(fill='x',pady=6)
        for label,kind in [('Ajouter','instructions_add'),('Modifier','instructions_edit'),('Archiver','instructions_archive')]:
            ttk.Button(row,text=label,command=lambda k=kind:self.guard(lambda:change(k))).pack(side='left',padx=4)
        reload()
    def logs(self,f):
        self.heading(f,'Historique administratif','Modifications effectuees depuis le panneau. Le PIN et les contenus prives ne sont pas journalises.')
        tree=self.table(f,[('at','Date',200),('action','Action',650)])
        ttk.Button(f,text='Actualiser',command=lambda:self.guard(lambda:self.fill(tree,cfg.audit_rows()))).pack(anchor='w')
        self.fill(tree,cfg.audit_rows())
if __name__=='__main__':
    root=tk.Tk();Center(root);root.mainloop()
