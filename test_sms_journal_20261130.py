import unittest,datetime
from unittest.mock import patch,MagicMock
import catherine_tools as t,catherine_sms_service as s,catherine_voice as v,catherine_voice_pin as pin,catherine_context as ctx,catherine_access as a
Q="Qui a envoyé des sms aujourd'hui ?"
class Tests(unittest.TestCase):
    def test_routes(self):
        for q,span in [(Q,'today'),('Qui a envoye des SMS hier ?','yesterday'),('Combien de SMS recus dans les 24 heures ?','24h'),('Liste des SMS recus ce matin','morning')]:
            route=t.detect(q)
            self.assertEqual(route[:2],('sms_history',span),q)
            self.assertEqual(s.parse(q),('shared',route))
            self.assertFalse(t.contact_intent(q))
        self.assertEqual(t.detect('Quels sont les numeros de telephone autorises ?')[0],'contacts')
        self.assertEqual(t.detect("Quel message dois-tu envoyer quand tu recois un SMS d'un numero non autorise ?"),('unknown_policy',))
        self.assertIsNone(t.sms_history_intent("Envoie un SMS a Paul : qui a envoye des SMS aujourd'hui ?"))
    def test_real_data_mock(self):
        rows=[{'id':'owner','nom':'Owner','telephone':'0600000001'},{'id':'guest','nom':'Guest','telephone':'0600000002'},{'id':'silent','nom':'Silent','telephone':'0600000003'}]
        raw='Row: 0 _id=1, address=+33600000001, date=100\nRow: 1 _id=2, address=0600000001, date=200\nRow: 2 _id=3, address=0600000002, date=300\nRow: 3 _id=4, address=0600000004, date=400'
        with patch.object(t,'adb',return_value=raw) as adb,patch.object(a,'contacts',return_value=rows),patch.object(a,'guests',return_value={'0600000002':rows[1]}):
            out=t.sms_history()
            self.assertIn('4 SMS',out);self.assertIn('3 expediteur',out)
            self.assertIn('Owner (2)',out);self.assertIn('Guest (1)',out);self.assertNotIn('Silent',out)
            self.assertIn('0600000004 (1)',out)
            self.assertIn('1 SMS',t.sms_history(only_unknown=True))
            self.assertIn('content://sms/inbox',adb.call_args.args[1])
            self.assertNotIn('body',adb.call_args.args[1])
    def test_empty_failure(self):
        with patch.object(t,'adb',return_value='No result found.'):
            self.assertIn('aucun SMS',t.sms_history())
        with patch.object(t,'adb',return_value='Permission Denial'):
            with self.assertRaises(RuntimeError):t.sms_history()
    def test_voice_gate(self):
        pin.lock_session()
        o=MagicMock();o.busy=False;o.q.get.return_value=Q
        o.protected_query.side_effect=lambda q:v.Voice.protected_query(o,q)
        self.assertTrue(v.Voice.protected_query(o,Q))
        with patch.object(pin,'authorize',return_value=False):
            v.Voice.submit(o);o.work.assert_not_called()
        with patch.object(pin,'authorize',return_value=True),patch.object(t,'sms_history',return_value='LIVE'):
            v.Voice.submit(o);self.assertEqual(o.work.call_args.args[1](),'LIVE')
        pin.lock_session()
    def test_no_model(self):
        with patch.object(ctx.requests,'post',side_effect=AssertionError('model called')):
            self.assertIn('journal SMS',ctx.answer(Q)[0])
if __name__=='__main__':unittest.main(verbosity=2)
