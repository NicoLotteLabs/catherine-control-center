import msvcrt,subprocess,time,sys
from pathlib import Path
root=Path(__file__).resolve().parent
lock=(root/'sms-supervisor.lock').open('a+b');lock.seek(0)
if not lock.read(1):lock.write(b'0');lock.flush()
lock.seek(0)
try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
except OSError:sys.exit(0)
while True:
    subprocess.run([sys.executable,str(root/'catherine_sms_service.py')],cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    time.sleep(15)
