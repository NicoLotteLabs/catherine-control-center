import tempfile,unittest,sqlite3,csv
from contextlib import closing
from pathlib import Path
from unittest.mock import patch,MagicMock
import catherine_control_config as cfg,catherine_sms_policy as policy,catherine_sms_service as sms,catherine_access as access,triage_ia as mail,catherine_control_center as ui,catherine_voice_pin as pin
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.p=patch.object(cfg,'DB',self.root/'test.sqlite3');self.p.start()
    def tearDown(self):
        self.p.stop();self.tmp.cleanup()
    def test_sms_live_config(self):
        self.assertEqual(policy.current(),(True,policy.UNKNOWN_REPLY,86400000))
        cfg.save_settings({'unknown_reply':'Bonjour, écrire au support.','unknown_hours':'48','unknown_enabled':'0'})
        self.assertEqual(policy.current(),(False,'Bonjour, ecrire au support.',172800000))
        self.assertIn('48 heures',policy.report())
        with closing(sqlite3.connect(cfg.DB)) as c:
            c.execute('CREATE TABLE settings(k TEXT PRIMARY KEY,v TEXT)')
            sms.init_unknown(c)
            self.assertTrue(sms.claim_unknown(c,'0600000001',100))
            self.assertFalse(sms.claim_unknown(c,'0600000001',86400100))
            self.assertTrue(sms.claim_unknown(c,'0600000001',172800100))
        with self.assertRaises(ValueError):cfg.save_settings({'unknown_hours':'0'})
        self.assertEqual(len(cfg.audit_rows()),1)
    def test_contacts(self):
        path=self.root/'contacts.csv'
        fields=['id','nom','telephone','email','reponse_sms','accord_contact']
        with path.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields,delimiter=';');w.writeheader()
            w.writerow(dict(id='owner',nom='Owner',telephone='0600000001',accord_contact='proprietaire'))
        with patch.object(access,'FILE',path):
            id=cfg.save_contact(None,'Guest','+33600000002','',True)
            self.assertIn('0600000002',access.guests())
            cfg.save_contact(id,'Guest','0600000002','',False)
            self.assertNotIn('0600000002',access.guests())
            with self.assertRaises(ValueError):cfg.save_contact(None,'Duplicate','0600000002','',True)
            with self.assertRaises(ValueError):cfg.save_contact('owner','Owner','0600000003','',True)
    def test_mail_template(self):
        cfg.save_settings({'mail_rules':'Triage concis','mail_template':'Merci, nous verifierons.','mail_signature':'Catherine'})
        r=MagicMock();r.json.return_value={'response':'{"categorie":"demande","reponse_necessaire":true,"proposition_reponse":"draft"}'}
        with patch.object(mail.requests,'post',return_value=r) as post:
            out=mail.analyze('Test','Question')
            self.assertEqual(out['proposition_reponse'],'Merci, nous verifierons.\nCatherine')
            self.assertTrue(out['validation_humaine'])
            self.assertIn('Triage concis',post.call_args.kwargs['json']['prompt'])
    def test_gui(self):
        import tkinter as tk
        root=tk.Tk();root.withdraw()
        pin.lock_session()
        try:
            with patch.object(pin,'authorize',return_value=True):
                app=ui.Center(root);app.unlock();root.update()
                self.assertEqual(len(app.tabs.tabs()),7)
                app.lock();self.assertFalse(app.unlocked)
        finally:root.destroy();pin.lock_session()
if __name__=='__main__':unittest.main(verbosity=2)
