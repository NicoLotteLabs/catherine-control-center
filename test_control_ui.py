import unittest,tempfile,csv
from pathlib import Path
from unittest.mock import patch
import catherine_control_config as cfg,catherine_access as a,catherine_control_center as ui,catherine_voice_pin as pin
class Tests(unittest.TestCase):
    def test_phone_format(self):
        for val in ('06 00 00 00 02','+33 6 00 00 00 02','0033600000002','600000002'):
            self.assertEqual(cfg.french_number(val),'+33600000002')
        for val in ('+44 600000002','06abc00000002','+33','1234'):
            with self.assertRaises(ValueError):cfg.french_number(val)
    def test_save_email(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'contacts.csv'
            p.write_text('id;nom;telephone;email;reponse_sms;accord_contact\nowner;Owner;+33600000001;;non;proprietaire\n',encoding='utf-8-sig')
            with patch.object(a,'FILE',p),patch.object(cfg,'DB',Path(tmp)/'test.sqlite3'):
                i=cfg.save_contact(None,'Test','0600000002','test@example.org',True)
                row=next(x for x in cfg.contact_rows() if x['id']==i)
                self.assertEqual(row['telephone'],'+33600000002')
                self.assertEqual(row['email'],'test@example.org')
                self.assertIn('0600000002',a.guests())
    def test_small_layout(self):
        import tkinter as tk
        from tkinter import ttk
        r=tk.Tk();r.geometry('760x560+0+0');r.withdraw()
        pin.lock_session()
        try:
            with patch.object(pin,'authorize',return_value=True):
                app=ui.Center(r);r.geometry('760x560+0+0');app.unlock();app.tabs.select(1);r.deiconify();r.update()
                def descendants(w):
                    for c in w.winfo_children():
                        yield c;yield from descendants(c)
                entries=[x for x in descendants(app.tabs.nametowidget(app.tabs.tabs()[1])) if type(x) is ttk.Entry]
                self.assertEqual(len(entries),3)
                for x in entries:
                    self.assertTrue(x.winfo_ismapped())
                    self.assertGreater(x.winfo_width(),100)
                    self.assertLessEqual(x.winfo_rootx()+x.winfo_width(),r.winfo_rootx()+r.winfo_width())
                    self.assertLessEqual(x.winfo_rooty()+x.winfo_height(),r.winfo_rooty()+r.winfo_height())
                entries[2].insert(0,'test@example.org');self.assertEqual(entries[2].get(),'test@example.org')
        finally:app.close();pin.lock_session()
if __name__=='__main__':unittest.main(verbosity=2)
