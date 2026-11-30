"""Catherine Voice V1. Local, push-to-talk, no automated ChatGPT scraping."""
import datetime, json, math, queue, re, sqlite3, threading, time, tkinter as tk
from pathlib import Path
from contextlib import closing
from tkinter import filedialog, messagebox, simpledialog
import catherine_voice_pin as voice_pin
import webbrowser
from urllib.parse import urlencode
import requests

ROOT=Path(__file__).resolve().parent
DB=ROOT/'knowledge.sqlite3'
from public_config import MODEL
SPEECH=ROOT/'speech-models'/'vosk-model-small-fr-0.22'
SHARE=Path.home()/'Echange-assistant'
def connect():
    c=sqlite3.connect(DB)
    c.execute('CREATE TABLE IF NOT EXISTS knowledge(id INTEGER PRIMARY KEY, question TEXT NOT NULL, answer TEXT NOT NULL, source TEXT NOT NULL, verified_at TEXT NOT NULL)')
    return c
def save_note(q,a,s,d=None):
    q,a,s=q.strip(),a.strip(),s.strip()
    if not q or not a or not s: raise ValueError('Question, réponse et source obligatoires.')
    with closing(connect()) as c, c: c.execute('INSERT INTO knowledge(question,answer,source,verified_at) VALUES (?,?,?,?)',(q[:500],a[:5000],s[:1000],d or datetime.date.today().isoformat()))
def words(s):
    return set(re.findall(r'\w{3,}',s.casefold()))-{'est','une','les','des','que','qui','quel','quelle','pour','dans','avec','comment','sur','aux','pas','peux','moi','catherine'}
def recall(q):
    w=words(q)
    with closing(connect()) as c: rows=c.execute('SELECT question,answer,source,verified_at FROM knowledge ORDER BY id DESC LIMIT 300').fetchall()
    ranked=[]
    for x in rows:
        t=words(x[0]); overlap=len(w&t)
        score=overlap/max(1,len(w|t))
        if score>=0.34 and overlap>=1:ranked.append((score,x))
    return sorted(ranked,key=lambda x:x[0],reverse=True)[:3]
def ask_local(q,prefs=None,channel='desktop'):
    import catherine_context as context
    if prefs is None and channel=='desktop':
        import catherine_learning as learning
        with closing(sqlite3.connect(ROOT/'sms-service.sqlite3',timeout=10)) as c:
            prefs=learning.preferences(c)
    notes=recall(q)
    data=[dict(question=x[1][0],answer=x[1][1],source=x[1][2],date=x[1][3]) for x in notes]
    return context.answer(q,data,prefs,channel)
def speak(text):
    import pythoncom,win32com.client
    pythoncom.CoInitialize()
    try:
        voice=win32com.client.Dispatch('SAPI.SpVoice')
        for v in voice.GetVoices():
            if 'Hortense' in v.GetDescription():voice.Voice=v;break
        voice.Rate=0;voice.Volume=80
        voice.Speak(text,16)
    finally:pythoncom.CoUninitialize()
def transcribe(stop):
    import sounddevice as sd
    import numpy as np
    import gc
    data=queue.Queue(maxsize=100)
    def callback(indata,frames,t,status):
        try:data.put_nowait(bytes(indata))
        except queue.Full:pass
    chunks=[]
    with sd.RawInputStream(samplerate=16000,blocksize=1600,dtype='int16',channels=1,callback=callback):
        deadline=time.monotonic()+12
        while not stop.is_set() and time.monotonic()<deadline:
            try:chunks.append(data.get(timeout=.2))
            except queue.Empty:continue
        while not data.empty():chunks.append(data.get_nowait())
    if not chunks:return '',False
    audio=np.frombuffer(b''.join(chunks),dtype=np.int16).astype(np.float32)/32768.0
    del chunks
    if len(audio)<8000 or float(np.sqrt(np.mean(audio**2)))<0.002:return '',False
    from faster_whisper import WhisperModel
    model=WhisperModel('base',device='cpu',compute_type='int8',cpu_threads=4,download_root=str(ROOT/'speech-models'/'whisper'),local_files_only=True)
    try:
        segments,info=model.transcribe(audio,language='fr',beam_size=3,vad_filter=True,condition_on_previous_text=False,initial_prompt='Catherine, assistant, expert, NicoLotte Labs, boîte mail, support, question, réponse.')
        segs=[s for s in segments if s.no_speech_prob<0.6 and s.avg_logprob>-1.2]
        text=' '.join(s.text.strip() for s in segs).strip()
        good=bool(segs) and all(s.avg_logprob>-.8 for s in segs)
        return text,good
    finally:
        del model
        gc.collect()

class Voice:
    def __init__(self,root):
        self.root=root; self.events=queue.Queue(); self.busy=False; self.stop=None; self.state='PRETE';self.phase=0;self.lastq='';self.private_output=False;self.private_question=False
        root.title('Catherine Voice V2.2 | NicoLotte Labs');root.geometry('900x680');root.minsize(650,550);root.configure(bg='#10090d')
        root.bind('<Escape>',lambda e:root.attributes('-fullscreen',False))
        root.bind('<F11>',lambda e:root.attributes('-fullscreen',not root.attributes('-fullscreen')))
        tk.Label(root,text='C A T H E R I N E   /   V O I C E',bg='#10090d',fg='#ff6677',font=('Consolas',20,'bold')).pack(pady=(18,0))
        self.face=tk.Canvas(root,height=220,bg='#10090d',highlightthickness=0);self.face.pack(fill='x',padx=20)
        self.status=tk.StringVar(value='PRETE  |  Micro désactivé');tk.Label(root,textvariable=self.status,bg='#10090d',fg='#ff8592',font=('Consolas',12)).pack()
        self.q=tk.Entry(root,font=('Segoe UI',14),bg='#28151d',fg='white',insertbackground='white',relief='flat');self.q.pack(fill='x',padx=28,pady=12,ipady=8);self.q.bind('<Return>',lambda e:self.submit())
        bar=tk.Frame(root,bg='#10090d');bar.pack()
        self.mic=self.button(bar,'Micro / parler',self.record);self.ask=self.button(bar,'Répondre localement',self.submit)
        self.button(bar,'Recherche web',self.web);self.button(bar,'Demander à expert',self.expert)
        self.output=tk.Text(root,wrap='word',bg='#1b1016',fg='#f6dbe1',font=('Segoe UI',12),relief='flat',height=8);self.output.pack(fill='both',expand=True,padx=28,pady=12);self.output.insert('1.0','Pose une question au clavier ou avec le micro. Aucune écoute permanente. Les réponses locales peuvent être erronées.')
        foot=tk.Frame(root,bg='#10090d');foot.pack(pady=(0,12))
        self.button(foot,'Consignes (PIN)',self.instructions);self.pin_button=self.button(foot,'PIN verrouille',self.lock_pin);self.button(foot,'Mémoriser une réponse',self.learn);self.button(foot,'Importer une fiche',self.import_note);self.button(foot,'Plein écran',lambda:root.attributes('-fullscreen',not root.attributes('-fullscreen')))
        hwbar=tk.Frame(root,bg='#10090d');hwbar.pack(pady=(0,8))
        self.button(hwbar,'Matériel',self.hardware);self.button(hwbar,'Photo locale',self.photo);self.button(hwbar,'Tester la voix',self.audio_test);self.button(hwbar,'Page test HP',self.print_test);self.button(hwbar,'Control Center',self.open_control_center)
        root.after(100,self.poll);root.after(100,self.animate)
    def button(self,parent,label,fn):
        b=tk.Button(parent,text=label,command=fn,bg='#51212c',fg='#fff0f3',activebackground='#7d3444',activeforeground='white',relief='flat',padx=9,pady=7);b.pack(side='left',padx=3);return b
    def set_state(self,s):
        self.state=s;self.status.set(s+'  |  '+('Micro actif (12 s max)' if s=='ECOUTE' else 'Micro désactivé'))
    def show(self,t):
        self.output.delete('1.0','end');self.output.insert('1.0',t)
    def work(self,kind,fn):
        def run():
            try:self.events.put((kind,fn()))
            except Exception as e:self.events.put(('error',type(e).__name__+': '+str(e)[:220]))
        threading.Thread(target=run,daemon=True).start()
    def record(self):
        if self.state=='ECOUTE' and self.stop:self.stop.set();return
        if self.busy:return
        self.busy=True;self.stop=threading.Event();self.set_state('ECOUTE');self.mic.config(text='Terminer la dictée');self.work('heard',lambda:transcribe(self.stop))
    def hardware(self):
        if self.busy:return
        import catherine_hardware as hw
        self.busy=True;self.set_state('DIAGNOSTIC');self.work('hardware',hw.inventory)
    def photo(self):
        if self.busy:return
        if not messagebox.askyesno('Webcam','Prendre une image locale maintenant ? Aucune conservation ni transmission.',parent=self.root):return
        import catherine_hardware as hw
        self.busy=True;self.set_state('CAMERA');self.work('photo',hw.preview)
    def audio_test(self):
        if self.busy:return
        import catherine_hardware as hw
        def test():
            speak('Bonjour, je suis Catherine. Ceci est mon test de haut-parleurs.');hw.record('speaker_test','submitted','Parole SAPI terminee; audibilite a confirmer');return 'Test vocal termine. Confirme que tu as entendu le son.'
        self.busy=True;self.set_state('PAROLE');self.work('hardware',test)
    def print_test(self):
        if self.busy:return
        if not messagebox.askyesno('Imprimante HP','Envoyer une seule page test a la HP DeskJet 3700 ?',parent=self.root):return
        import catherine_hardware as hw
        self.busy=True;self.set_state('IMPRESSION');self.work('hardware',hw.print_test)
    def open_control_center(self):
        import subprocess,sys
        subprocess.Popen([sys.executable,str(ROOT/'catherine_control_center.py')],cwd=str(ROOT),creationflags=subprocess.CREATE_NO_WINDOW)
    def dispatch(self,q):
        import catherine_tools as public_tools
        if public_tools.unknown_policy_intent(q):return public_tools.execute(('unknown_policy',)),False,[]
        if voice_pin.instruction_action(q) or voice_pin.looks_like_instruction(q):return 'Utilise le bouton Consignes (PIN).',False,[]
        import catherine_tools as protected_tools
        if protected_tools.contact_intent(q):return 'Consultation du carnet via le PIN proprietaire.',False,[]
        import catherine_hardware as hw
        from catherine_context import fold as tools_fold_local
        import catherine_tools as cycle_tools
        n=tools_fold_local(q)
        n=re.sub(r'^catherine\s*[,!:]?\s*','',n).strip(' .!?')
        if n in ('verifie les sms maintenant','verifie les nouveaux sms maintenant','verifie les mails maintenant','lance un cycle complet de verification'):
            sms='sms' in n or 'cycle complet' in n
            mail='mails' in n or 'cycle complet' in n
            result=[]
            if sms:
                (Path(__file__).resolve().parent/'sms-cycle.request').touch()
                result.append('Cycle SMS demande au service.')
            if mail:
                try:result.append(cycle_tools.count_mail())
                except Exception:result.append('Verification mail indisponible.')
            return ' '.join(result),False,[]
        kind=hw.detect(q)
        if kind:return hw.describe(kind),False,[]
        if re.search(r'\b(?:photographie|filme|capture|imprime|scanner|scanne|camera|webcam)\b',tools_fold_local(q)) and re.search(r'\b(?:active|allume|ouvre|prends|capture|photographie|filme|imprime|scanne|scanner)\b',tools_fold_local(q)):
            return 'Utilise les boutons locaux pour la photo ou la page test. Le scanner reste a integrer.',False,[]
        import catherine_tools as tools
        import catherine_web as web
        public_query=web.explicit(q)
        if public_query or web.weather_query(q):
            result=web.lookup(public_query or q,channel='desktop')
            return (result or 'Recherche externe refusee : indique un sujet public, sans informations privees.',False,[])
        action=tools.detect(q)
        if action:
            if action[0]=='contacts':return 'Consultation du carnet via le PIN proprietaire.',False,[]
            try:return (tools.execute(action),False,[])
            except Exception:return ('Consultation temporairement indisponible. Je ne vais pas inventer une réponse.',True,[])
        if tools.re.search(r'\b(envoie|envoyer|appelle|appeler|supprime|modifie|installe)\b',tools.fold(q)):
            return ('Cette action nécessite un SMS du propriétaire ou une intervention humaine.',False,[])
        a,ext,notes=ask_local(q,channel='desktop')
        if ext:
            result=web.lookup(q,channel='desktop',automatic=True)
            if result:return result,False,[]
        return a,ext,notes
    def instructions(self):
        if self.busy:return
        q=simpledialog.askstring('Consignes permanentes','Consignes, Retiens : ..., Corrige la consigne 2 : ..., Oublie la consigne 2',parent=self.root)
        if q:
            self.q.delete(0,'end');self.q.insert(0,q);self.submit()
    def lock_pin(self):
        voice_pin.lock_session()
        if self.private_output:self.show('Session proprietaire verrouillee.')
        if self.private_question:self.q.delete(0,'end');self.lastq=''
        self.private_output=False;self.private_question=False
    def protected_query(self,q):
        import catherine_tools as t
        if t.unknown_policy_intent(q):return False
        action=t.detect(q)
        n=t.fold(q)
        return bool(voice_pin.instruction_action(q) or voice_pin.looks_like_instruction(q) or t.contact_intent(q) or (action and action[0] in ('contacts','mail_count','mail_review','calls','sms_history')) or re.search(r'\b(?:verifie les (?:nouveaux )?mails maintenant|lance un cycle complet de verification)\b',n))
    def submit(self):
        q=self.q.get().strip()
        if not q or self.busy:return
        import catherine_tools as t
        detected=t.detect(q)
        self.private_question=self.protected_query(q)
        if t.unknown_policy_intent(q):
            self.private_output=False;self.lastq=q
            self.show(t.execute(('unknown_policy',)))
            return
        action=voice_pin.instruction_action(q)
        if self.private_question:
            self.lastq=''
            if not voice_pin.authorize_session(self.root):
                self.private_output=False;self.show('Acces refuse ou annule. Ta question est conservee.');return
            self.busy=True;self.set_state('REFLEXION');self.private_output=True
            self.show('Consultation locale protegee...')
            if action:self.work('instruction',lambda:voice_pin.execute(action))
            elif t.contact_intent(q) or (detected and detected[0]=='contacts'):
                self.work('instruction',lambda:t.contact_report(q))
            elif voice_pin.looks_like_instruction(q):
                self.busy=False;self.set_state('PRETE');self.show('Utilise Consignes (PIN) ou : Retiens : ...')
            elif detected and detected[0] in ('mail_count','mail_review','calls','sms_history'):
                self.work('instruction',lambda:t.sms_history(*detected[1:],limit=10000) if detected[0]=='sms_history' else t.execute(detected))
            elif t.fold(q).strip(' .!?') in ('verifie les mails maintenant','verifie les nouveaux mails maintenant','lance un cycle complet de verification'):
                self.work('instruction',lambda:self.dispatch(q)[0])
            else:self.busy=False;self.set_state('PRETE');self.show('Consultation protegee non reconnue. Reformule ta question.')
            return
        self.private_output=False;self.lastq=q;self.busy=True;self.set_state('REFLEXION');self.show('Analyse locale…');self.work('answer',lambda:self.dispatch(q))
    def web(self):
        q=self.q.get().strip() or self.lastq
        if q and self.protected_query(q):self.show('Question privee : recherche externe bloquee.');return
        if q:webbrowser.open('https://www.google.com/search?'+urlencode({'q':q}))
    def expert(self):
        q=self.q.get().strip() or self.lastq
        if not q:return
        if self.protected_query(q):self.show('Question privee : partage externe bloque.');return
        prompt='Question transmise par Catherine : '+q+'\nMerci de donner une réponse vérifiable, les sources et la date de vérification pour sa mémoire locale.'
        self.root.clipboard_clear();self.root.clipboard_append(prompt);self.root.update()
        try:
            folder=SHARE/'Catherine-Questions';folder.mkdir(exist_ok=True)
            name=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json'
            (folder/name).write_text(json.dumps({'question':q,'date':datetime.datetime.now().isoformat(),'etat':'a_traiter'},ensure_ascii=False,indent=2),encoding='utf-8')
        except OSError:pass
        webbrowser.open('https://chatgpt.com/')
        self.show('Question copiée. Colle-la dans ChatGPT et soumets-la manuellement. Ensuite, utilise Mémoriser une réponse pour conserver la réponse vérifiée.')
    def learn(self):
        q=simpledialog.askstring('Mémoire','Question / sujet :',initialvalue=self.lastq or self.q.get(),parent=self.root)
        if not q:return
        win=tk.Toplevel(self.root);win.title('Fiche de connaissance validée');win.geometry('650x470')
        tk.Label(win,text='Réponse vérifiée (coller le texte) :').pack();a=tk.Text(win,wrap='word',height=13);a.pack(fill='both',expand=True,padx=10)
        tk.Label(win,text='Source / URL / origine :').pack();s=tk.Entry(win);s.pack(fill='x',padx=10)
        tk.Label(win,text='Date de vérification (AAAA-MM-JJ) :').pack();d=tk.Entry(win);d.insert(0,datetime.date.today().isoformat());d.pack(fill='x',padx=10)
        def commit():
            try:datetime.date.fromisoformat(d.get());save_note(q,a.get('1.0','end'),s.get(),d.get());win.destroy();self.show('Fiche enregistrée dans la mémoire locale. Elle pourra être retrouvée lors des prochaines questions.')
            except Exception as e:messagebox.showerror('Mémoire',str(e),parent=win)
        tk.Button(win,text='Valider et mémoriser',command=commit).pack(pady=10)
    def import_note(self):
        file=filedialog.askopenfilename(initialdir=str(SHARE),filetypes=[('Fiche JSON','*.json')])
        if not file:return
        try:
            o=json.loads(Path(file).read_text(encoding='utf-8-sig'));q,a,s,d=(o[k] for k in ('question','answer','source','verified_at'));datetime.date.fromisoformat(d)
            if messagebox.askyesno('Valider cette fiche ?',f'{q}\n\n{a}\n\nSource : {s}\nVérifié : {d}'):save_note(q,a,s,d);self.show('Fiche importée et validée.')
        except Exception as e:messagebox.showerror('Import',str(e))
    def poll(self):
        try:
            while True:
                k,v=self.events.get_nowait()
                if k=='heard':
                    self.busy=False;self.mic.config(text='Micro / parler');self.set_state('PRETE')
                    text,good=v
                    if text:
                        self.q.delete(0,'end');self.q.insert(0,text)
                        if good:self.submit()
                        else:self.show('Transcription incertaine : corrige la phrase puis clique sur Répondre localement.')
                    else:self.show('Aucune parole reconnue. Vérifie le microphone.')
                elif k=='instruction':
                    self.busy=False;self.set_state('PRETE')
                    if voice_pin.session_active():self.private_output=True;self.show(v)
                    else:self.private_output=False;self.show('Session expiree. Repose ta question apres deverrouillage.')
                elif k=='answer':
                    a,external,notes=v
                    tail='\n\n[Réponse locale à vérifier. Recherche externe conseillée.]' if external else '\n\n[Réponse locale, exactitude non garantie.]'
                    if notes:tail+='\nFiches retrouvées : '+', '.join(n['source']+' ('+n['date']+')' for n in notes)
                    self.show(a+tail);self.set_state('PAROLE');self.work('spoken',lambda:speak(a))
                elif k=='hardware':self.busy=False;self.set_state('PRETE');self.show(v)
                elif k=='photo':
                    self.busy=False;self.set_state('PRETE');win=tk.Toplevel(self.root);win.title('Photo locale - non enregistree');pic=tk.PhotoImage(data=v,format='png');lab=tk.Label(win,image=pic);lab.image=pic;lab.pack();tk.Button(win,text='Fermer',command=win.destroy).pack();self.show('Photo affichee localement. Aucune image enregistree.')
                elif k=='spoken':self.busy=False;self.set_state('PRETE')
                else:self.busy=False;self.mic.config(text='Micro / parler');self.set_state('PRETE');self.show('Erreur : '+v)
        except queue.Empty:pass
        remaining=voice_pin.session_remaining()
        self.pin_button.config(text=('PIN '+str(remaining//60)+':'+str(remaining%60).zfill(2)+' / verrouiller') if remaining else 'PIN verrouille')
        if not remaining and self.private_output:
            self.show('Session proprietaire expiree.');self.private_output=False
            if self.private_question:self.q.delete(0,'end');self.lastq='';self.private_question=False
        self.root.after(100,self.poll)
    def animate(self):
        c=self.face;c.delete('all');x=c.winfo_width()/2;y=100;self.phase+=1
        c.create_oval(x-82,y-82,x+82,y+82,outline='#71313d',width=2);c.create_oval(x-68,y-68,x+68,y+68,fill='#211017',outline='#ff566a',width=2)
        blink=self.phase%50 in (0,1);h=2 if blink else 8
        for dx in [-26,26]:c.create_oval(x+dx-13,y-15-h,x+dx+13,y-15+h,fill='#ff6477',outline='')
        if self.state=='PAROLE':
            r=4+8*abs(math.sin(self.phase*.65));c.create_oval(x-15,y+24-r,x+15,y+24+r,outline='#ff6477',width=3)
        else:c.create_arc(x-22,y+7,x+22,y+42,start=205,extent=130,style='arc',outline='#ff6477',width=3)
        if self.state in ('ECOUTE','REFLEXION','PAROLE'):
            for i in range(19):
                h=3+13*abs(math.sin(i*.7+self.phase*.4));c.create_line(x-72+i*8,205-h,x-72+i*8,205+h,fill='#ff6477',width=2)
        self.root.after(100,self.animate)
if __name__=='__main__':
    connect().close()
    r=tk.Tk();Voice(r);r.mainloop()
