import unittest
from paperless_core.text_features import english_features, Term, MAX_CHARACTERS
from engines.paperless_ngx._snowball_stopwords import ENGLISH

class TextFeatureTests(unittest.TestCase):
    def test_upstream_data(self):
        self.assertEqual(len(ENGLISH),174)
        self.assertEqual(len(set(ENGLISH)),174)
        self.assertIn("the",ENGLISH)

    def test_stopwords(self):
        self.assertEqual(english_features("the and of invoice"),(Term("invoice",1),))

    def test_counts_and_order(self):
        self.assertEqual(english_features("Invoice invoice receipt claim"),
                         (Term("invoice",2),Term("claim",1),Term("receipt",1)))

    def test_case_normalization(self):
        self.assertEqual(english_features("ＩＮＶＯＩＣＥ Invoice"),(Term("invoice",2),))

    def test_unicode_apostrophe(self):
        self.assertEqual(english_features("I’m I'm invoice"),(Term("invoice",1),))

    def test_unicode_normalization(self):
        self.assertEqual(english_features("Café Cafe\u0301"),(Term("café",2),))

    def test_empty(self):
        self.assertEqual(english_features(""),())

    def test_numeric_only(self):
        self.assertEqual(english_features("123 456"),())

    def test_bounded_token(self):
        self.assertEqual(english_features("x"*65+" invoice"),(Term("invoice",1),))

    def test_input_bound(self):
        with self.assertRaises(ValueError): english_features("x"*(MAX_CHARACTERS+1))

    def test_expansion_bound(self):
        with self.assertRaises(ValueError): english_features("ﬃ"*MAX_CHARACTERS)

    def test_feature_limit(self):
        self.assertEqual(english_features("receipt invoice claim",max_features=1),(Term("claim",1),))

    def test_bad_inputs(self):
        for bad in (None,b"invoice",12):
            with self.assertRaises(ValueError): english_features(bad)
        for bad in (0,257,True,1.5):
            with self.assertRaises(ValueError): english_features("invoice",max_features=bad)

    def test_stable_tie_order(self):
        self.assertEqual(english_features("receipt claim"),english_features("claim receipt"))
