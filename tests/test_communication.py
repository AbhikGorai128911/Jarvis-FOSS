import unittest
from capabilities.resolver import resolve, check_pending_confirmation

class TestCommunicationResolver(unittest.TestCase):
    def test_call_my_mom(self):
        res = resolve("communication", "call my Mom")
        self.assertTrue(res["success"])
        self.assertTrue(res.get("requires_confirmation"))
        conf = check_pending_confirmation("yes")
        self.assertIsNotNone(conf)
        self.assertTrue(conf["success"])
        self.assertEqual(conf["value"]["target"], "Mom")
        self.assertEqual(conf["value"]["action"], "call")

    def test_call_no_target(self):
        res = resolve("communication", "call")
        self.assertFalse(res["success"])

    def test_text_mom_saying_late(self):
        res = resolve("communication", "text mom saying I'm late")
        self.assertTrue(res["success"])
        self.assertTrue(res.get("requires_confirmation"))
        conf = check_pending_confirmation("yes")
        self.assertIsNotNone(conf)
        self.assertTrue(conf["success"])
        self.assertEqual(conf["value"]["target"], "mom")
        self.assertEqual(conf["value"]["body"], "I'm late")
        self.assertEqual(conf["value"]["action"], "text")

    def test_send_message_to_my_dad_colon(self):
        res = resolve("communication", "send a message to my Dad: Reached home")
        self.assertTrue(res["success"])
        self.assertTrue(res.get("requires_confirmation"))
        conf = check_pending_confirmation("yes")
        self.assertIsNotNone(conf)
        self.assertEqual(conf["value"]["target"], "Dad")
        self.assertEqual(conf["value"]["body"], "Reached home")

    def test_text_mom_no_separator(self):
        res = resolve("communication", "text mom I'm late")
        self.assertFalse(res["success"])

    def test_message_rahul_saying_call_me(self):
        res = resolve("communication", "message Rahul saying call me")
        self.assertTrue(res["success"])
        self.assertTrue(res.get("requires_confirmation"))
        conf = check_pending_confirmation("yes")
        self.assertIsNotNone(conf)
        self.assertEqual(conf["value"]["action"], "text")
        self.assertEqual(conf["value"]["body"], "call me")

if __name__ == "__main__":
    unittest.main()
