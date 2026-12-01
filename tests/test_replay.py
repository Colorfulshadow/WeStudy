import unittest

from markdownify import markdownify

from replay import ROOT, read_case, read_json, validate
from westudy.lesson_cases import CRITERIA, reference_cases
from westudy.ocr import normalize


class EvidenceTests(unittest.TestCase):
    def test_recorded_responses_pass_product_contract(self):
        for name in ("complete", "obscured"):
            with self.subTest(name=name):
                case, _ = read_case(name)
                validate(name, case, read_json(ROOT / "cases" / name / "response.json"), strict=True)

    def test_changed_image_reference_is_rejected(self):
        case, _ = read_case("complete")
        result = read_json(ROOT / "cases/complete/response.json")
        result["observations"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "checksums"):
            validate("complete", case, result, strict=True)

    def test_ready_problem_must_keep_domain_required_by_rubric(self):
        case, _ = read_case("complete")
        result = read_json(ROOT / "cases/complete/response.json")
        result["exercise"]["public_problem_md"] = "求给定函数的最小值。"
        with self.assertRaisesRegex(ValueError, "missing_public_condition"):
            validate("complete", case, result, strict=True)

    def test_obscured_case_must_not_emit_an_exercise(self):
        case, _ = read_case("obscured")
        result = read_json(ROOT / "cases/obscured/response.json")
        result["exercise"] = read_json(ROOT / "cases/complete/response.json")["exercise"]
        with self.assertRaisesRegex(ValueError, "must block"):
            validate("obscured", case, result, strict=True)

    def test_reference_set_contains_long_full_context_case(self):
        full = reference_cases()
        self.assertEqual((len(full), len(reference_cases("segmented")), len(CRITERIA)), (6, 4, 9))
        distant = next(c for c in full if c["id"] == "distant-reference")
        self.assertEqual(len(distant["lines"]), 4203)

    def test_ocr_conversion_preserves_math_subscript(self):
        block = {"id": "sample", "block_type": "Text", "bbox": [5, 5, 100, 40],
                 "html": "<p>Sequence <math>a_{n+1}=a_n+1</math> continues.</p>"}
        page = {"bbox": [0, 0, 160, 90], "children": [block]}
        converted = normalize({"children": [page]}, markdownify)[0]
        self.assertIn("$a_{n+1}=a_n+1$", converted["content_md"])
        self.assertIn("formula", converted["quality_flags"])


if __name__ == "__main__":
    unittest.main()
