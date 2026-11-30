import unittest,tempfile,sqlite3,csv,re
from pathlib import Path
from unittest.mock import patch,MagicMock
from contextlib import closing
import catherine_control_config as cfg,catherine_access as a,catherine_roles as roles,catherine_delegated as delegate,catherine_sms_service as sms,catherine_control_center as ui,catherine_voice_pin as pin
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.csv=self.root/'contacts.csv'
        self.csv.write_text('id;nom;telephone;email;reponse_sms;accord_contact\nowner;owner;+33600000001;;non;proprietaire\ncontact_a;Contact A;+33600000002;;auto_beta;manuel\nother;Other;+33600000003;;auto_beta;manuel\nblocked;Blocked;+33600000004;;non;manuel\n',encoding='utf-8-sig')
        self.patches=[patch.object(cfg,'DB',self.root/'test.sqlite3'),patch.object(a,'FILE',self.csv),patch.object(sms,'DB',self.root/'test.sqlite3')]
        for p in self.patches:p.start()
        self.c=sms.db();self.sent=[]
        self.p=patch.object(sms,'send',side_effect=lambda c,r,body,*args,**kwargs:self.sent.append((r['id'],body)));self.p.start()
    def tearDown(self):
        self.p.stop();self.c.close()
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def grant(self,id='contact_a',rights=None):
        roles.store(id,'trusted',rights or {'general','sms_send'})
    def code(self):
        return re.search(r'CONFIRME (\d{6})',self.sent[-1][1])[1]
    def test_defaults(self):
        self.assertEqual(roles.profile(a.resolve('Contact A')),('guest',{'general'}))
        self.assertEqual(roles.profile(a.resolve('Blocked')),('blocked',set()))
        self.assertEqual(roles.profile(a.resolve('owner'))[0],'admin')
        with self.assertRaises(ValueError):roles.store('owner','trusted',{'general'})
        delegate.handle(self.c,'0600000002','Envoie un SMS a owner : test')
        self.assertEqual([x[0] for x in self.sent],['contact_a'])
        self.assertIn('non autorise',self.sent[-1][1])
    def test_relay_and_replay(self):
        self.grant();delegate.handle(self.c,'0600000002','Catherine, envoie un SMS a owner pour lui dire que je rentre vers 19 heures.')
        self.assertEqual([x[0] for x in self.sent],['contact_a'])
        code=self.code()
        self.grant('other');delegate.handle(self.c,'0600000003','CONFIRME '+code)
        self.assertEqual([x[0] for x in self.sent],['contact_a','other'])
        delegate.handle(self.c,'0600000002','CONFIRME '+code)
        self.assertEqual([x[0] for x in self.sent],['contact_a','other','owner','contact_a'])
        self.assertIn('De la part de Contact A',self.sent[-2][1])
        self.assertIn('19 heures',self.sent[-2][1])
        delegate.handle(self.c,'0600000002','CONFIRME '+code)
        self.assertEqual(sum(r=='owner' for r,_ in self.sent),1)
    def test_revocation_and_expiry(self):
        self.grant();delegate.handle(self.c,'0600000002','Envoie un SMS a owner : test');code=self.code()
        roles.store('contact_a','guest',{'general'});self.grant()
        delegate.handle(self.c,'0600000002','CONFIRME '+code)
        self.assertFalse(any(r=='owner' for r,_ in self.sent))
        delegate.handle(self.c,'0600000002','Envoie un SMS a owner : test');code=self.code()
        self.c.execute('UPDATE delegated_pending SET expires=0');self.c.commit()
        delegate.handle(self.c,'0600000002','CONFIRME '+code)
        self.assertFalse(any(r=='owner' for r,_ in self.sent))
    def test_recipient_and_rights(self):
        self.grant()
        delegate.handle(self.c,'0600000002','Envoie un SMS a Blocked : test')
        self.assertIn('non autorise',self.sent[-1][1])
        with patch.object(sms.shared,'execute',return_value='LIVE_JOURNAL') as execute:
            delegate.handle(self.c,'0600000002',"Qui a envoye des SMS aujourd'hui ?");execute.assert_not_called()
            self.grant(rights={'general','sms_read'})
            delegate.handle(self.c,'0600000002',"Qui a envoye des SMS aujourd'hui ?")
            self.assertEqual(self.sent[-1][0],'contact_a');self.assertIn('LIVE_JOURNAL',self.sent[-1][1])
        delegate.handle(self.c,'0600000002','Autorise Other a solliciter Catherine')
        self.assertIn('reservee au proprietaire',self.sent[-1][1])
    def test_save_profile(self):
        cfg.save_contact('contact_a','Contact A','0600000002','',True,'trusted',{'general','sms_send'})
        self.assertEqual(roles.profile(a.resolve('Contact A')),('trusted',{'general','sms_send'}))
        cfg.save_contact('contact_a','Contact A','0600000002','',False,'blocked',set())
        self.assertNotIn('0600000002',a.guests())
        a.set_permission('Contact A',True)
        self.assertEqual(roles.profile(a.resolve('Contact A')),('guest',{'general'}))
    def test_gui(self):
        import tkinter as tk
        from tkinter import ttk
        root=tk.Tk();root.withdraw();pin.lock_session()
        try:
            with patch.object(pin,'authorize',return_value=True):
                app=ui.Center(root);app.unlock();app.tabs.select(1);root.update()
                self.assertEqual(len(app.tabs.tabs()),7)
                app.close()
        finally:pin.lock_session()
if __name__=='__main__':unittest.main(verbosity=2)
