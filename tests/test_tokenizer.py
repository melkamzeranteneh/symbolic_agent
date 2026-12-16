import unittest

from baseline import extract_normalized_keywords
from tools.tokenizer import normalize_token, normalize_tokens, tokenize


class TokenizerTests(unittest.TestCase):
    def test_tokenize_splits_punctuation_and_normalizes_case(self) -> None:
        self.assertEqual(
            tokenize("The APP won't load!"),
            ["the", "app", "wo", "n't", "load", "!"],
        )

    def test_inflected_forms_reduce_to_the_same_base_token(self) -> None:
        forms = normalize_tokens(tokenize("freeze freezes freezing"))
        self.assertEqual(forms, ["freez", "freez", "freez"])
        self.assertEqual(normalize_token("charges"), "charg")

    def test_known_base_keyword_matches_inflections(self) -> None:
        self.assertEqual(
            extract_normalized_keywords("My screen keeps freezing"),
            ["freeze"],
        )
        self.assertIn("load", extract_normalized_keywords("The homepage is loading"))

    def test_tokenizer_does_not_infer_semantic_synonyms(self) -> None:
        self.assertEqual(extract_normalized_keywords("Please give my money back"), [])


if __name__ == "__main__":
    unittest.main()
