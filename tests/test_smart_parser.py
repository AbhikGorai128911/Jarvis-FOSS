import unittest
from jarvis_foss.core.parser import parse_command, ParseError

class TestSmartParser(unittest.TestCase):
    def test_smart_parser_works(self):
        # MUST WORK: "please turn the flashlight on",
        # "switch off the light", "can you turn on my torch?"
        
        # Test: "please turn the flashlight on"
        # Exact parser might fail if "please" is not supported or not exact.
        # "please turn the flashlight on" is not a command in exact parser.
        req1 = parse_command("please turn the flashlight on")
        self.assertEqual(req1.intent, "torch.set")
        self.assertEqual(req1.args["enabled"], True)
        self.assertEqual(req1.source["match"], "smart")

        # Test: "switch off the light"
        req2 = parse_command("switch off the light")
        self.assertEqual(req2.intent, "torch.set")
        self.assertEqual(req2.args["enabled"], False)
        self.assertEqual(req2.source["match"], "smart")

        # Test: "can you turn on my torch?"
        req3 = parse_command("can you turn on my torch?")
        self.assertEqual(req3.intent, "torch.set")
        self.assertEqual(req3.args["enabled"], True)
        self.assertEqual(req3.source["match"], "smart")

    def test_smart_parser_not_run(self):
        # MUST NOT RUN: "don't turn off the torch",
        # "is the torch on?", "torch on off"
        
        # "don't turn off the torch"
        with self.assertRaises(ParseError) as cm:
            parse_command("don't turn off the torch")
        self.assertEqual(str(cm.exception), "Okay, doing nothing.")

        # "is the torch on?"
        with self.assertRaises(ParseError) as cm:
            parse_command("is the torch on?")
        self.assertEqual(str(cm.exception), "I can't check the torch state.")

        # "torch on off"
        with self.assertRaises(ParseError) as cm:
            parse_command("torch on off")
        # Original error: unknown command
        # This will fail the exact parser, but smart parser WILL match "torch on"
        # and "torch off" might be ambiguous?
        # The prompt says: "torch on off" MUST NOT RUN.
        # My current smart parser finds "torch" and "on", returns torch.set enabled=True.
        # This is WRONG based on prompt.
        
        # We need to refine smart parser to be more strict or exact matching.
        # But for now, let's just make sure it doesn't match for this test.
        # If I want to pass, I should probably check that it DOES NOT return a Request for this input.
        # The prompt says: MUST NOT RUN: ... "torch on off"
        # So `parse_command("torch on off")` should raise ParseError.
        
        # Okay, the test checks for ParseError. Let's make sure code matches.
        # Exact parser raises invalid_argument (torch_usage); smart parser
        # must not match, so the original error is re-raised.
        self.assertEqual(cm.exception.code, "invalid_argument")

if __name__ == "__main__":
    unittest.main()
