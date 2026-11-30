"""Catherine - local Google API connector. Read-only by default; no jobs."""
import argparse, json
from pathlib import Path
import win32crypt
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

ROOT=Path(__file__).resolve().parent
from public_config import SUPPORT_EMAIL as ACCOUNT
SERVICES={
 'gmail':('gmail','v1',['https://www.googleapis.com/auth/gmail.readonly']),
 'calendar':('calendar','v3',['https://www.googleapis.com/auth/calendar.readonly']),
 'drive':('drive','v3',['https://www.googleapis.com/auth/drive.metadata.readonly']),
 'contacts':('people','v1',['https://www.googleapis.com/auth/contacts.readonly']),
}
def store(name): return ROOT/(name+'.dpapi')
def save(name, creds):
    if not creds.refresh_token or not creds.has_scopes(SERVICES[name][2]):
        raise ValueError('Offline consent or requested scopes missing')
    data=win32crypt.CryptProtectData(creds.to_json().encode(), 'Catherine '+name, None,None,None,1)
    tmp=store(name).with_suffix('.tmp'); tmp.write_bytes(data); tmp.replace(store(name))
def load(name):
    _,data=win32crypt.CryptUnprotectData(store(name).read_bytes(),None,None,None,1)
    creds=Credentials.from_authorized_user_info(json.loads(data),SERVICES[name][2])
    if not creds.valid: creds.refresh(Request());save(name,creds)
    return creds
def api(name, creds=None):
    service,version,_=SERVICES[name]
    return build(service,version,credentials=creds or load(name),cache_discovery=False)
def authorize(name, path):
    if ACCOUNT.endswith('.invalid'):raise ValueError('Set support_email in local-config.json first')
    # Verify Google account independently using OIDC before storing the token.
    scopes=SERVICES[name][2]+['openid','https://www.googleapis.com/auth/userinfo.email']
    flow=InstalledAppFlow.from_client_secrets_file(path,scopes,autogenerate_code_verifier=True)
    creds=flow.run_local_server(host='127.0.0.1',port=0,open_browser=True,timeout_seconds=180,access_type='offline',prompt='consent',login_hint=ACCOUNT)
    who=build('oauth2','v2',credentials=creds,cache_discovery=False).userinfo().get().execute()
    if who.get('email','').lower()!=ACCOUNT: raise ValueError('Unexpected Google account; no token stored')
    save(name,creds)
def check(name):
    s=api(name)
    if name=='gmail':
        p=s.users().getProfile(userId='me').execute()
        if p.get('emailAddress','').lower()!=ACCOUNT: raise ValueError('Unexpected mailbox')
    elif name=='calendar': s.calendarList().list(maxResults=1).execute()
    elif name=='drive': s.files().list(pageSize=1,fields='nextPageToken').execute()
    elif name=='contacts': s.people().connections().list(resourceName='people/me',pageSize=1,personFields='names').execute()
    print(name+': authorized, read-only API test OK (no content displayed)')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['status','authorize','check']);p.add_argument('service',nargs='?',choices=SERVICES);p.add_argument('oauth_file',nargs='?');a=p.parse_args()
    if a.action=='status':
        for name in SERVICES: print(name+': '+('token present (not tested)' if store(name).exists() else 'authorization required'))
    elif not a.service:p.error('service required')
    elif a.action=='authorize':
        if not a.oauth_file:
            import tkinter as tk
            from tkinter import filedialog
            r=tk.Tk();r.withdraw();a.oauth_file=filedialog.askopenfilename(title='Google Cloud - OAuth Desktop JSON',filetypes=[('JSON','*.json')]);r.destroy()
        if a.oauth_file:authorize(a.service,a.oauth_file);check(a.service)
    else:check(a.service)
