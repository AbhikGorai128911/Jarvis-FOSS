import unittest
from reasoning.intent_classifier import classify

class TestIntentClassifier(unittest.TestCase):
    def test_classify_cases(self):
        self.assertEqual(classify("sometimes I like to watch youtube"), "browser")
        self.assertEqual(classify("show context"), "unknown")
        self.assertEqual(classify("open database"), "system")
        self.assertEqual(classify("set a timer"), "unknown")
        self.assertEqual(classify("remembering my password is hard"), "unknown")
        self.assertEqual(classify("list files"), "files")
        self.assertEqual(classify("call mom"), "communication")
        self.assertEqual(classify("turn on wifi"), "device")

if __name__ == "__main__":
    unittest.main()
