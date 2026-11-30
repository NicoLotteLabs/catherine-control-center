"""Local hardware skills: fixed functions, no autonomous recording or printing."""
import base64,datetime,json,re,sqlite3,sys,subprocess
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).resolve().parent
DB=ROOT/'hardware-learning.sqlite3'
def record(skill,state,detail):
    with closing(sqlite3.connect(DB,timeout=5)) as c,c:
        c.execute('CREATE TABLE IF NOT EXISTS observations(skill TEXT PRIMARY KEY,state TEXT,detail TEXT,checked_at TEXT)')
        c.execute('CREATE TABLE IF NOT EXISTS changes(id INTEGER PRIMARY KEY,skill TEXT,state TEXT,detail TEXT,checked_at TEXT)')
        stamp=datetime.datetime.now().isoformat(timespec='seconds');detail=detail[:500]
        old=c.execute('SELECT state,detail FROM observations WHERE skill=?',(skill,)).fetchone()
        if old!=(state,detail):c.execute('INSERT INTO changes(skill,state,detail,checked_at) VALUES(?,?,?,?)',(skill,state,detail,stamp))
        c.execute('INSERT OR REPLACE INTO observations VALUES(?,?,?,?)',(skill,state,detail,stamp))
def observations():
    if not DB.exists():return {}
    with closing(sqlite3.connect(DB)) as c:
        return {r[0]:dict(state=r[1],detail=r[2],checked_at=r[3]) for r in c.execute('SELECT * FROM observations')}
def inventory():
    import sounddevice as sd,win32print
    devices=sd.query_devices()
    out=[d['name'] for d in devices if d['max_output_channels']>0 and 'realtek' in d['name'].lower()]
    inp=[d['name'] for d in devices if d['max_input_channels']>0]
    printers=[x[2] for x in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL|win32print.PRINTER_ENUM_CONNECTIONS)]
    hp=[x for x in printers if 'deskjet 3700' in x.lower()]
    record('speaker','detected' if out else 'unknown','Realtek audio detecte' if out else 'Sortie Realtek non confirmee')
    record('microphone','detected' if inp else 'unknown','Entrees audio detectees' if inp else 'Micro non confirme')
    record('printer','detected' if hp else 'unknown',hp[0] if hp else 'HP DeskJet non trouvee')
    return summary()
def summary():
    o=observations()
    def status(k):
        a=o.get(k)
        return a['detail'] if a else 'Non teste'
    return 'Camera : '+status('camera')+'. Enceintes : '+status('speaker')+'. Micro : '+status('microphone')+'. Imprimante : '+status('printer')+'. Scanner : '+status('scanner')+'.'
def camera_frame():
    import cv2
    cap=cv2.VideoCapture(0,cv2.CAP_DSHOW)
    try:
        if not cap.isOpened():raise RuntimeError('Camera inaccessible')
        frame=None
        for _ in range(5):
            ok,f=cap.read()
            if ok:frame=f
        if frame is None:raise RuntimeError('Image indisponible')
        h,w=frame.shape[:2]
        record('camera','capture_ok',f'Capture locale testee {w}x{h}')
        return frame
    finally:cap.release()
def camera_probe():
    try:
        frame=camera_frame()
        del frame
        return observations()['camera']['detail']
    except Exception:
        record('camera','failed','Capture non confirmee')
        return 'Capture non confirmee'
def preview():
    import cv2
    frame=camera_frame()
    h,w=frame.shape[:2];frame=cv2.resize(frame,(min(w,640),max(1,int(h*min(w,640)/w))))
    ok,data=cv2.imencode('.png',frame)
    if not ok:raise RuntimeError('Encodage impossible')
    return base64.b64encode(data.tobytes()).decode('ascii')
def print_status():
    import win32print
    names=[x[2] for x in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL|win32print.PRINTER_ENUM_CONNECTIONS) if 'deskjet 3700' in x[2].lower()]
    if len(names)!=1:raise RuntimeError('Imprimante HP non identifiee')
    h=win32print.OpenPrinter(names[0])
    try:
        info=win32print.GetPrinter(h,2)
        return names[0]+' : file Windows accessible, '+str(info['cJobs'])+' document(s) en attente. Impression physique non verifiee.'
    finally:win32print.ClosePrinter(h)
def print_test():
    # Only invoked by a local button after explicit confirmation. One page, no arbitrary documents.
    import win32print,win32ui,win32con
    names=[x[2] for x in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL|win32print.PRINTER_ENUM_CONNECTIONS) if 'deskjet 3700' in x[2].lower()]
    if len(names)!=1:raise RuntimeError('Imprimante HP non identifiee')
    dc=win32ui.CreateDC();dc.CreatePrinterDC(names[0])
    started=False
    try:
        dc.StartDoc('Catherine - Test local');started=True;dc.StartPage()
        font=win32ui.CreateFont({'name':'Arial','height':-max(20,dc.GetDeviceCaps(win32con.LOGPIXELSY)//5),'weight':400})
        old=dc.SelectObject(font)
        dc.TextOut(100,100,'NicoLotte Labs - Catherine')
        dc.TextOut(100,220,'Test impression locale - '+datetime.date.today().isoformat())
        dc.SelectObject(old);dc.EndPage();dc.EndDoc();started=False
        record('print_test','submitted','Page test soumise; sortie papier a confirmer')
        return 'Page test envoyee a la HP. Sortie papier a confirmer.'
    finally:
        if started:
            try:dc.AbortDoc()
            except Exception:pass
        dc.DeleteDC()
def detect(q):
    from catherine_context import fold
    n=fold(q.strip()).rstrip(' ?. !')
    if re.fullmatch(r'(?:diagnostic materiel|etat du materiel|tes peripheriques|quels sont tes peripheriques|inventaire materiel|quel materiel as-tu)',n):return 'inventory'
    if re.fullmatch(r'(?:etat (?:de |de la |de l.)?imprimante|statut (?:de |de l.)?imprimante|imprimante|as-tu une imprimante)',n):return 'printer'
    if re.fullmatch(r'(?:etat (?:de la )?camera|etat (?:de la )?webcam|as-tu une camera|as-tu une webcam|camera|webcam)',n):return 'camera'
    return None
def describe(kind):
    if kind=='inventory':
        try:return inventory()
        except Exception:return 'Inventaire indisponible. Dernier constat : '+summary()
    if kind=='printer':
        try:return print_status()
        except Exception:return 'File imprimante non accessible actuellement.'
    if kind=='camera':
        return observations().get('camera',{}).get('detail','Camera non testee')+'. Photo locale sur demande dans mon interface; aucune surveillance.'
    raise ValueError('Unknown hardware query')
if __name__=='__main__':
    if sys.argv[1:]==['--camera-probe']:print(camera_probe())
    elif sys.argv[1:]==['--inventory']:print(inventory());print(print_status())
    else:raise SystemExit(2)
