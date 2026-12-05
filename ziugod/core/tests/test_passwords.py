from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from core import config
from core.passwords import ComplexityValidator

# A password that exists only in these tests.
LONG_AND_MIXED = "Vq7#mLz2!tRw9@pXe4&kBn6Wx3?Jm8!Ts5&Hd2^"


def codes(check, password):
    try:
        check(password)
    except ValidationError as error:
        return {item.code for item in error.error_list}
    return set()


class ComplexityValidatorTests(SimpleTestCase):
    def test_each_missing_kind_is_reported(self):
        check = ComplexityValidator(
            lowercase=1, uppercase=1, digits=1, symbols=1
        ).validate
        self.assertEqual(
            codes(check, " "),
            {
                "password_few_lowercase",
                "password_few_uppercase",
                "password_few_digit",
                "password_few_symbol",
            },
        )
        self.assertEqual(codes(check, "aB3?"), set())

    def test_accented_letters_count_as_letters(self):
        check = ComplexityValidator(lowercase=1, uppercase=1, symbols=1).validate
        self.assertEqual(codes(check, "çÃ"), {"password_few_symbol"})

    def test_different_characters(self):
        check = ComplexityValidator(unique=4).validate
        self.assertEqual(codes(check, "abcabcabc"), {"password_few_unique"})
        self.assertEqual(codes(check, "abcd"), set())

    def test_zero_asks_for_nothing(self):
        validator = ComplexityValidator()
        self.assertEqual(codes(validator.validate, "a"), set())
        self.assertEqual(validator.get_help_text(), "")

    def test_help_text(self):
        self.assertEqual(
            ComplexityValidator(digits=2, unique=1).get_help_text(),
            "Your password needs at least: 2 digits, 1 different character.",
        )


class ConfiguredRulesTests(SimpleTestCase):
    """The rules Django applies, with whatever core/config.py holds."""

    def test_short_password_is_refused(self):
        short = LONG_AND_MIXED[:7]
        self.assertIn("password_too_short", codes(validate_password, short))

    def test_long_mixed_password_is_accepted(self):
        length = max(len(LONG_AND_MIXED), config.PASSWORD_MIN_LENGTH)
        validate_password((LONG_AND_MIXED * 4)[:length])
