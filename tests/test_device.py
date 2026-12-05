import unittest
from capabilities.resolver import _resolve_device

class TestDeviceResolver(unittest.TestCase):
    def test_turn_off_torch(self):
        res = _resolve_device("turn off torch")
        self.assertTrue(res["success"])
        self.assertEqual(res["value"], {"device": "torch", "state": "off"})

    def test_turn_on_flashlight(self):
        res = _resolve_device("turn on flashlight")
        self.assertTrue(res["success"])
        self.assertEqual(res["value"], {"device": "torch", "state": "on"})

    def test_torch_no_state(self):
        res = _resolve_device("torch")
        self.assertFalse(res["success"])

    def test_disable_wifi(self):
        res = _resolve_device("disable wifi")
        self.assertTrue(res["success"])
        self.assertEqual(res["value"], {"device": "wifi", "state": "off"})

    def test_bluetooth_status(self):
        res = _resolve_device("bluetooth")
        self.assertTrue(res["success"])
        self.assertEqual(res["value"], {"device": "bluetooth", "state": None})

    def test_flash_on(self):
        res = _resolve_device("flash on")
        self.assertTrue(res["success"])
        self.assertEqual(res["value"], {"device": "torch", "state": "on"})

if __name__ == "__main__":
    unittest.main()
