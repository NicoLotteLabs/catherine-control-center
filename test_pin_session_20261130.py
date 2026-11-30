import unittest
from unittest.mock import patch,MagicMock
import catherine_voice_pin as pin,catherine_tools as t,catherine_voice as v,catherine_sms_service as sms,catherine_sms_policy as policy,catherine_context as ctx
Q="quels message tu doits envoyer quand tu reçois un SMS d'un numéro non autorisé ?"
class Tests(unittest.TestCase):
    def setUp(self):pin.lock_session()
    def tearDown(self):pin.lock_session()
    def obj(self,q):
        o=MagicMock();o.busy=False;o.q.get.return_value=q
        o.protected_query.side_effect=lambda q:v.Voice.protected_query(o,q)
        return o
    def test_exact_public_question(self):
        for q in (Q,'Que réponds-tu aux SMS inconnus ?', 'Quel texte pour un numéro non autorisé ? SMS'):
            self.assertTrue(t.unknown_policy_intent(q),q)
            self.assertFalse(t.contact_intent(q))
            self.assertEqual(t.detect(q),('unknown_policy',))
            self.assertEqual(sms.parse(q),('shared',('unknown_policy',)))
            self.assertIn(sms.UNKNOWN_REPLY,t.execute(('unknown_policy',)))
        o=self.obj(Q)
        with patch.object(pin,'authorize',side_effect=AssertionError('PIN requested')),patch.object(ctx.requests,'post',side_effect=AssertionError('model called')):
            v.Voice.submit(o)
            self.assertIn(policy.UNKNOWN_REPLY,o.show.call_args.args[0])
            self.assertIn('24 heures',o.show.call_args.args[0])
            o.q.delete.assert_not_called()
            self.assertIn(policy.UNKNOWN_REPLY,ctx.answer(Q)[0])
    def test_session(self):
        with patch.object(pin.time,'monotonic',return_value=1000) as clock,patch.object(pin,'authorize',return_value=True) as auth:
            self.assertTrue(pin.authorize_session(None))
            self.assertEqual(pin.session_remaining(),900)
            clock.return_value=1899
            self.assertTrue(pin.authorize_session(None))
            auth.assert_called_once()
            clock.return_value=1900
            self.assertFalse(pin.session_active())
            self.assertTrue(pin.authorize_session(None))
            self.assertEqual(auth.call_count,2)
            pin.lock_session()
            self.assertFalse(pin.session_active())
    def test_cancel_keeps_question(self):
        o=self.obj('quels sont les numeros de telephone autorises ?')
        with patch.object(pin,'authorize',return_value=False):
            v.Voice.submit(o);o.q.delete.assert_not_called();o.work.assert_not_called()
            self.assertIn('conservee',o.show.call_args.args[0])
    def test_private_and_session(self):
        with patch.object(pin,'authorize',return_value=True) as auth,patch.object(t,'contact_report',return_value='LIVE'):
            o=self.obj('quels sont les numeros de telephone autorises ?')
            v.Voice.submit(o);self.assertEqual(o.work.call_args.args[1](),'LIVE')
            o2=self.obj('Consignes');v.Voice.submit(o2)
            o3=self.obj('Combien de mails non lus ?');v.Voice.submit(o3)
            auth.assert_called_once()
            self.assertEqual(o3.work.call_args.args[0],'instruction')
    def test_commands_not_public(self):
        for q in ('Retiens : répondre aux SMS inconnus', 'Envoie un SMS à Paul : numéro non autorisé ?', 'Corrige la consigne 2 : quel SMS pour un numéro non autorisé ?'):
            self.assertFalse(t.unknown_policy_intent(q),q)
if __name__=='__main__':unittest.main(verbosity=2)
