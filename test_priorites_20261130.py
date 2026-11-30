import tempfile, sqlite3, unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import catherine_voice_pin as pin
import catherine_sms_service as sms
import catherine_learning as learning
import catherine_voice as voice
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'test.sqlite3'
        self.dbpatch=patch.object(pin,'DB',self.path);self.dbpatch.start()
        self.smspatch=patch.object(sms,'DB',self.path);self.smspatch.start()
    def tearDown(self):
        self.dbpatch.stop();self.smspatch.stop();self.tmp.cleanup()
    def test_pin(self):
        with closing(pin.connect()) as c:
            self.assertFalse(pin.verify(c,'123456',100))
            self.assertFalse(pin.enroll(c,'123'))
            self.assertTrue(pin.enroll(c,'123456'))
            self.assertFalse(pin.enroll(c,'654321'))
            self.assertTrue(pin.verify(c,'123456',100))
            for _ in range(5):self.assertFalse(pin.verify(c,'654321',101))
            self.assertFalse(pin.verify(c,'123456',102))
            self.assertTrue(pin.verify(c,'123456',402))
            self.assertNotEqual(c.execute('SELECT digest FROM voice_pin').fetchone()[0],b'123456')
    def test_shared_instructions(self):
        self.assertEqual(pin.instruction_action('Catherine, retiens : Test local.')[0],'instructions_add')
        self.assertEqual(pin.instruction_action('Quelles sont tes consignes ?')[0],'instructions_list')
        pin.execute(pin.instruction_action('Retiens : Test local'))
        c=sms.db()
        self.assertIn('Test local',learning.preferences(c))
        id=c.execute("SELECT id FROM instructions WHERE text='Test local'").fetchone()[0]
        self.assertIn('Test local',pin.execute(('instructions_list',1)))
        pin.execute(('instructions_edit',id,'Test corrige'))
        self.assertIn('Test corrige',learning.preferences(c))
        pin.execute(('instructions_archive',id))
        self.assertNotIn('Test corrige',learning.preferences(c))
        learning.handle(c,('instructions_add','Depuis SMS'),lambda *x:None)
        self.assertIn('Depuis SMS',pin.execute(('instructions_list',1)))
        c.close()
    def test_unknown(self):
        self.assertEqual(sms.unknown_number('+33 6 00 00 00 01'),'0600000001')
        self.assertEqual(sms.unknown_number('0033600000001'),'0600000001')
        for n in ('BANQUE','12345','0800000000','+1234567890','foo0600000001'):self.assertFalse(sms.unknown_number(n))
        c=sms.db();sms.init_unknown(c)
        sms.setv(c,'unknown_rollout','100000000')
        base=100000100
        out=[]
        rows=[]
        def query(*args):
            self.assertEqual(args[1],'_id:address:date')
            return '\n'.join(rows)
        def send(c,contact,body,unknown=False):
            self.assertTrue(unknown);self.assertEqual(body,sms.UNKNOWN_REPLY)
            out.append(contact['telephone'])
        def add(i,n,t):rows.append(f'Row: {i} _id={i}, address={n}, date={t}')
        with patch.object(sms,'OWNER','0600000009'),patch.object(sms.access,'guests',return_value={'0600000008':{}}),patch.object(sms,'query',side_effect=query),patch.object(sms,'send',side_effect=send),patch.object(sms,'now',return_value=base) as clock:
            add(1,'+33600000001',base);add(2,'0600000001',base);add(3,'0600000002',base);add(4,'0600000008',base);add(5,'0600000009',base);add(6,'BANQUE',base)
            sms.process_unknown(c);sms.process_unknown(c)
            self.assertEqual(out,['0600000001','0600000002'])
            clock.return_value=base+86399999
            add(7,'0600000001',clock.return_value);sms.process_unknown(c)
            self.assertEqual(len(out),2)
            clock.return_value=base+86400000
            add(8,'0600000001',clock.return_value);sms.process_unknown(c)
            self.assertEqual(out,['0600000001','0600000002','0600000001'])
            sms.setv(c,'paused','1');add(9,'0600000003',clock.return_value);sms.process_unknown(c)
            self.assertEqual(len(out),3)
        c.close()
    def test_uncertain_attempt_not_repeated(self):
        c=sms.db();sms.init_unknown(c)
        self.assertTrue(sms.claim_unknown(c,'0600000001',100))
        self.assertFalse(sms.claim_unknown(c,'0600000001',100+86399999))
        self.assertTrue(sms.claim_unknown(c,'0600000001',100+86400000))
        c.close()
if __name__=='__main__':unittest.main(verbosity=2)
