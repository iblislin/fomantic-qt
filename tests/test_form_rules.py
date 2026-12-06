# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.form_rules: form.js's rules, prompts and per-field outcome, without Qt."""

import unittest

from fomantic_qt import form_rules as fr
from fomantic_qt.form_rules import Rule, Settings, Validator


class Ctx:
    """A form with ``values`` (raw), ``labels`` and the names that are ``disabled``."""

    def __init__(self, values, labels=None, disabled=(), placeholders=None):
        self.values, self.labels = values, labels or {}
        self._disabled, self.placeholders = set(disabled), placeholders or {}

    def value(self, name):
        return self.values.get(name)

    def label(self, name):
        return self.labels.get(name, "")

    def placeholder(self, name):
        return self.placeholders.get(name, "")

    def disabled(self, name):
        return name in self._disabled


def ok(rule, value, ctx=None, **settings):
    v = Validator(settings=Settings(**settings))
    return v.rule_ok(rule if isinstance(rule, Rule) else Rule(rule), value, ctx or Ctx({}))


class RuleParsingTest(unittest.TestCase):
    def test_bracketed_type_gives_name_and_ancillary_value(self):
        r = Rule("minLength[6]")
        self.assertEqual(fr.rule_name(r), "minLength")
        self.assertEqual(fr.ancillary_value(r), "6")

    def test_value_overrides_the_bracket_and_a_bare_type_has_none(self):
        self.assertEqual(fr.ancillary_value(Rule("is[a]", value="b")), "b")
        self.assertIs(fr.ancillary_value(Rule("notEmpty")), False)
        self.assertIs(fr.ancillary_value(Rule("is", value="")), False)

    def test_brackets_may_hold_a_range(self):
        self.assertEqual(fr.ancillary_value(Rule("integer[1..5]")), "1..5")


class RuleTest(unittest.TestCase):
    def test_table(self):
        cases = [
            ("notEmpty", "x", True), ("notEmpty", "", False), ("empty", "", False),
            ("email", "a@b.co", True), ("email", "a@b", True), ("email", "a@", False),
            ("email", "", False), ("email", "a b@c.co", False),
            ("url", "https://example.com", True), ("url", "example", False),
            ("integer", "12", True), ("integer", "-3", True), ("integer", "1.5", False),
            ("integer[1..5]", "3", True), ("integer[1..5]", "6", False),
            ("integer[..5]", "-9", True), ("integer[5..]", "4", False),
            ("integer[7]", "7", True), ("integer[7]", "8", False),
            ("decimal", "1.5", True), ("decimal", "1.", True), ("decimal", "-1.5", False),
            ("number", "-1.5", True), ("number", ".5", True), ("number", "x", False),
            # form.js 2.9.4 bug, ported as is (measured in the pinned form.js): the `number` regexp
            # accepts '', so `3..` reads its missing upper bound as `'' - 0` = 0 and minValue[n]
            # fails for every value
            ("minValue[3]", "3", False), ("minValue[3]", "9", False),
            ("maxValue[3]", "3", True), ("maxValue[3]", "4", False),
            ("is[Ada]", "ada", True), ("is[Ada]", "bob", False),
            ("isExactly[Ada]", "ada", False), ("isExactly[Ada]", "Ada", True),
            ("not[Ada]", "ADA", False), ("not[Ada]", "bob", True),
            ("notExactly[Ada]", "ADA", True),
            ("contains[ad]", "xADx", True), ("contains[ad]", "xyz", False),
            ("containsExactly[ad]", "xADx", False), ("containsExactly[ad]", "xadx", True),
            ("doesntContain[ad]", "xADx", False), ("doesntContain[ad]", "xyz", True),
            ("doesntContainExactly[ad]", "xADx", True),
            ("contains[a.b]", "a.b", True), ("contains[a.b]", "axb", False),
            ("minLength[3]", "abc", True), ("minLength[3]", "ab", False),
            ("maxLength[3]", "abc", True), ("maxLength[3]", "abcd", False),
            ("exactLength[3]", "abc", True), ("exactLength[3]", "ab", False),
            ("size[2..4]", "abc", True), ("size[2..4]", "a", False),
            ("regExp[/^a+$/]", "aaa", True), ("regExp[/^a+$/]", "aab", False),
            ("regExp[/^a+$/i]", "AAA", True),
        ]
        for rule, value, want in cases:
            with self.subTest(rule=rule, value=value):
                self.assertIs(ok(rule, value), want)

    def test_value_is_trimmed_unless_the_rule_or_the_settings_say_not(self):
        self.assertFalse(ok("notEmpty", "   "))
        self.assertTrue(ok(Rule("notEmpty", should_trim=False), "   "))
        self.assertTrue(ok("notEmpty", "   ", should_trim=False))
        self.assertTrue(ok("exactLength[1]", " a "), "the length is that of the trimmed value")

    def test_match_compares_with_the_other_fields_raw_value(self):
        ctx = Ctx({"pw": "secret", "again": "secret"})
        self.assertTrue(ok("match[pw]", "secret", ctx))
        self.assertFalse(ok("match[pw]", "other", ctx))
        self.assertTrue(ok("different[pw]", "other", ctx))
        self.assertFalse(ok("match[missing]", "x", ctx), "no such field: not a match")
        self.assertFalse(ok("different[missing]", "x", ctx))

    def test_unknown_rule_is_an_error(self):
        with self.assertRaises(KeyError):
            ok("noSuchRule", "x")


class PromptTest(unittest.TestCase):
    def prompt(self, rule, ctx, name="a", **kw):
        return Validator(settings=Settings(**kw)).prompt(
            rule if isinstance(rule, Rule) else Rule(rule), name, ctx)

    def test_default_prompt_names_the_field_by_its_label(self):
        ctx = Ctx({"a": ""}, {"a": "Email"})
        self.assertEqual(self.prompt("email", ctx), "Email must be a valid e-mail")
        self.assertEqual(self.prompt("minLength[6]", ctx), "Email must be at least 6 characters")

    def test_field_without_label_falls_back_to_placeholder_then_this_field(self):
        self.assertEqual(self.prompt("notEmpty", Ctx({"a": ""}, placeholders={"a": "Your name"})),
                         "Your name must have a value")
        self.assertEqual(self.prompt("notEmpty", Ctx({"a": ""})), "This field must have a value")

    def test_rule_prompt_overrides_and_takes_placeholders(self):
        ctx = Ctx({"a": "zz"}, {"a": "Code"})
        self.assertEqual(self.prompt(Rule("notEmpty", prompt="Fill {name}!"), ctx), "Fill Code!")
        self.assertEqual(self.prompt(Rule("is[ab]", prompt="{value} is not {ruleValue}"), ctx),
                         "zz is not ab")
        self.assertEqual(self.prompt(Rule("notEmpty", prompt="{identifier}"), ctx), "a")

    def test_unknown_prompt_text_is_the_unspecified_rule(self):
        v = Validator(settings=Settings(prompts={}))
        self.assertEqual(v.prompt(Rule("notEmpty"), "a", Ctx({"a": ""})), fr.UNSPECIFIED_RULE)

    def test_range_prompts(self):
        ctx = Ctx({"a": "9"}, {"a": "Age"})
        self.assertEqual(self.prompt("integer[1..5]", ctx),
                         "Age must be an integer and must be in a range from 1 to 5")
        self.assertEqual(self.prompt("integer[..5]", ctx),
                         "Age must be an integer and must have a maximum value of 5")
        self.assertEqual(self.prompt("integer[5..]", ctx),
                         "Age must be an integer and must have a minimum value of 5")

    def test_match_prompt_names_the_other_field_by_label_or_id(self):
        ctx = Ctx({"a": "x", "pw": "y"}, {"a": "Again", "pw": "Password"})
        self.assertEqual(self.prompt("match[pw]", ctx), "Again must match Password field")
        self.assertEqual(self.prompt("match[nolabel]", ctx), "Again must match nolabel field")


class CheckFieldTest(unittest.TestCase):
    def v(self, fields, **settings):
        return Validator(fields, Settings(**settings))

    def test_no_rules_unknown_disabled_and_missing_fields_are_valid(self):
        v = self.v({"a": ["notEmpty"], "b": []})
        ctx = Ctx({"a": "", "b": ""}, disabled=["a"])
        self.assertEqual(v.check_field("a", ctx), (True, []))          # disabled
        self.assertEqual(v.check_field("b", ctx), (True, []))          # no rules
        self.assertEqual(v.check_field("zz", ctx), (True, []))         # not validated
        self.assertEqual(v.check_field("a", Ctx({})), (True, []))      # not in the form

    def test_failed_rules_give_their_prompts_in_order(self):
        v = self.v({"a": ["notEmpty", "email"]})
        valid, errors = v.check_field("a", Ctx({"a": ""}, {"a": "Mail"}))
        self.assertFalse(valid)
        self.assertEqual(errors, ["Mail must have a value", "Mail must be a valid e-mail"])

    def test_error_limit_stops_after_that_many_prompts(self):
        v = self.v({"a": ["notEmpty", "email", "minLength[3]"]}, error_limit=2)
        self.assertEqual(len(v.check_field("a", Ctx({"a": ""}))[1]), 2)
        v = self.v({"a": {"rules": ["notEmpty", "email"], "errorLimit": 1}})
        self.assertEqual(len(v.check_field("a", Ctx({"a": ""}))[1]), 1)

    def test_optional_blank_and_depends_blank_are_skipped(self):
        v = self.v({"a": {"rules": ["email"], "optional": True},
                    "b": {"rules": ["notEmpty"], "depends": "a"}})
        self.assertEqual(v.check_field("a", Ctx({"a": "  "})), (True, []))
        self.assertFalse(v.check_field("a", Ctx({"a": "x"}))[0])
        self.assertEqual(v.check_field("b", Ctx({"a": "", "b": ""})), (True, []))
        self.assertFalse(v.check_field("b", Ctx({"a": "x", "b": ""}))[0])

    def test_message_list_mode_lists_a_prompt_once_but_inline_does_not_dedupe(self):
        rules = {"a": [Rule("notEmpty").type, Rule("notEmpty").type]}
        ctx = Ctx({"a": ""}, {"a": "A"})
        tracker: dict = {}
        valid, errors = self.v(rules).check_field("a", ctx, tracker)
        self.assertFalse(valid)
        self.assertEqual(errors, ["A must have a value"])
        # a second check of the same field with the same tracker lists nothing new, yet the
        # field is still invalid
        self.assertEqual(self.v(rules).check_field("a", ctx, tracker), (False, []))
        valid, errors = self.v(rules, inline=True).check_field("a", ctx)
        self.assertEqual(errors, ["A must have a value", "A must have a value"])


class ParseFieldsTest(unittest.TestCase):
    def test_shorthands(self):
        out = fr.parse_fields({"a": "email", "b": ["notEmpty", "minLength[2]"],
                               "c": {"identifier": "cc", "optional": True,
                                     "rules": [{"type": "is[x]", "prompt": "no"}, "email"]}})
        self.assertEqual([r.type for r in out["a"].rules], ["email"])
        self.assertEqual([r.type for r in out["b"].rules], ["notEmpty", "minLength[2]"])
        self.assertEqual((out["c"].identifier, out["c"].optional), ("cc", True))
        self.assertEqual(out["c"].rules[0].prompt, "no")

    def test_a_dict_inside_a_list_is_not_a_rule(self):
        with self.assertRaises(ValueError):
            fr.parse_fields({"a": [{"type": "email"}]})


if __name__ == "__main__":
    unittest.main()
