import csv, json, tempfile, unittest
from pathlib import Path
from prospect_intelligence_identity import norm

class IdentityHelpersTest(unittest.TestCase):
    def test_normalizes_names_and_school_tokens(self):
        self.assertEqual(norm("A.J. Brown"), "ajbrown")
        self.assertEqual(norm("Boston Col."), "bostoncol")

if __name__ == "__main__":
    unittest.main()
