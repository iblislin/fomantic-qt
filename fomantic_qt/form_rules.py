# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Rules, prompts and settings ported from Fomantic-UI 2.9.4's form.js (MIT); see NOTICE.
"""The validation rules and prompt texts of Fomantic's form module, with no Qt in them.

``Validator`` holds the per-field rules and the module settings that matter to the
outcome (``on``, ``inline``, ``revalidate``, ``delay``, ``shouldTrim``, ``errorLimit``,
``errorFocus``) and answers the two questions form.js answers for a field: is each rule
met, and which prompt does a failed rule show. Every behaviour that is JavaScript-specific
is spelled out where it is ported (``String(value).trim()``, a rule's ancillary value read
from ``type[value]``, ``range`` accepting ``a..b`` bounds, ``match`` comparing the trimmed
value with the other field's raw one).

Not ported: the rules that need a checkbox, dropdown or calendar value (``checked``,
``minCount`` / ``exactCount`` / ``maxCount``, ``creditCard``), function-valued prompts and
the native browser validation message (the gallery's inputs carry no ``required`` or
``type`` constraint, so the browser reports none).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Protocol

__all__ = ["Validator", "Settings", "Rule", "FieldRules", "Context", "PROMPTS", "UNSPECIFIED_RULE",
           "UNSPECIFIED_FIELD", "RULES", "parse_fields", "rule_name", "ancillary_value"]

UNSPECIFIED_RULE = "Please enter a valid value"
UNSPECIFIED_FIELD = "This field"
AND = "and"

# `$.fn.form.settings.prompt` (form.js).
PROMPTS: dict[str, str] = {
    "range": "{name} must be in a range from {min} to {max}",
    "maxValue": "{name} must have a maximum value of {ruleValue}",
    "minValue": "{name} must have a minimum value of {ruleValue}",
    "empty": "{name} must have a value",
    "notEmpty": "{name} must have a value",
    "checked": "{name} must be checked",
    "email": "{name} must be a valid e-mail",
    "url": "{name} must be a valid url",
    "regExp": "{name} is not formatted correctly",
    "integer": "{name} must be an integer",
    "decimal": "{name} must be a decimal number",
    "number": "{name} must be set to a number",
    "is": '{name} must be "{ruleValue}"',
    "isExactly": '{name} must be exactly "{ruleValue}"',
    "not": '{name} cannot be set to "{ruleValue}"',
    "notExactly": '{name} cannot be set to exactly "{ruleValue}"',
    "contains": '{name} must contain "{ruleValue}"',
    "containsExactly": '{name} must contain exactly "{ruleValue}"',
    "doesntContain": '{name} cannot contain "{ruleValue}"',
    "doesntContainExactly": '{name} cannot contain exactly "{ruleValue}"',
    "minLength": "{name} must be at least {ruleValue} characters",
    "exactLength": "{name} must be exactly {ruleValue} characters",
    "maxLength": "{name} cannot be longer than {ruleValue} characters",
    "size": "{name} must have a length between {min} and {max} characters",
    "match": "{name} must match {ruleValue} field",
    "different": "{name} must have a different value than {ruleValue} field",
    "addErrors": "{name}: {error}",
}

# `$.fn.form.settings.regExp`; `\d` / `\w` are ASCII in JavaScript, `$` matches only at the end.
_FLAGS = re.ASCII
REGEX = {
    "decimal": re.compile(r"^\d+\.?\d*\Z", _FLAGS),
    "email": re.compile(r"^[\w!#$%&'*+./=?^`{|}~-]+@[\da-z]([\da-z-]*[\da-z])?"
                        r"(\.[\da-z]([\da-z-]*[\da-z])?)*\Z", _FLAGS | re.IGNORECASE),
    "integer": re.compile(r"^-?\d+\Z", _FLAGS),
    "number": re.compile(r"^-?\d*(\.\d+)?\Z", _FLAGS),
    "url": re.compile(r"(https?://(?:www\.|(?!www))[^\s.]+\.\S{2,}|www\.\S+\.\S{2,})",
                      re.IGNORECASE),
}
_BRACKET = re.compile(r"\[(.*)]", re.IGNORECASE)


@dataclass(frozen=True)
class Rule:
    """One rule of a field: ``type`` (``"minLength[6]"`` or ``"notEmpty"``), an optional
    ``value`` (the ancillary value, overriding the bracket) and a ``prompt`` override."""
    type: str
    prompt: str | None = None
    value: str | None = None
    should_trim: bool | None = None


@dataclass
class FieldRules:
    identifier: str
    rules: list[Rule] = field(default_factory=list)
    optional: bool = False
    depends: str | None = None
    error_limit: int = 0


@dataclass
class Settings:
    """The module settings that change what a form does (form.js `$.fn.form.settings`)."""
    on: str = "submit"            # 'submit' | 'blur' | 'change'
    inline: bool = False
    delay: int = 200              # ms, the `change` revalidation debounce
    revalidate: bool = True
    should_trim: bool = True
    error_limit: int = 0
    error_focus: bool = True
    prompts: dict[str, str] = field(default_factory=lambda: dict(PROMPTS))


class Context(Protocol):
    """What a rule and a prompt read from the form."""

    def value(self, identifier: str) -> str | None:
        """The field's raw value; ``None`` when the form has no such field."""

    def label(self, identifier: str) -> str:
        """The field group's first non-empty ``<label>`` text, or ''."""

    def placeholder(self, identifier: str) -> str: ...

    def disabled(self, identifier: str) -> bool: ...


def rule_name(rule: Rule) -> str:
    """``minLength[6]`` -> ``minLength`` (form.js ``get.ruleName``)."""
    m = _BRACKET.search(rule.type)
    return rule.type.replace(m.group(0), "") if m else rule.type


def ancillary_value(rule: Rule):
    """The value a rule is given: ``rule.value`` or the text in its brackets; False if none
    (form.js ``get.ancillaryValue``: an empty ``value`` without brackets is also false)."""
    bracket = _BRACKET.search(rule.type) if rule.type else None
    if not rule.type or (not rule.value and bracket is None):
        return False
    return rule.value if rule.value is not None else bracket.group(1)


# -- the rules (form.js `$.fn.form.settings.rules`) ---------------------------------------

def _num(text: str) -> float:
    """JavaScript ``Number(text)`` for text a numeric regexp already accepted ('' is 0)."""
    return 0.0 if text == "" else float(text)


def _range(value: str, range_, regexp: str, test_length: bool = False) -> bool:
    rx = REGEX.get(regexp, REGEX["integer"])
    lo = hi = None
    if not range_ or range_ in ("", ".."):
        pass
    elif ".." not in range_:
        if rx.search(range_):
            lo = hi = _num(range_)
    else:
        parts = range_.split("..")[:2]
        if rx.search(parts[0]):
            lo = _num(parts[0])
        if rx.search(parts[1]):
            hi = _num(parts[1])
    text = str(len(value)) if test_length else value
    if not rx.search(text):
        return False
    n = _num(text)
    return (lo is None or n >= lo) and (hi is None or n <= hi)


def _contains(value: str, text, flags: int = 0) -> bool:
    return re.search(re.escape(str(text)), value, flags) is not None


def _reg_exp(value: str, expression) -> bool:
    # `/baz/gi` carries flags; a plain string is the pattern itself.
    m = re.match(r"^/(.*)/(.*)?$", str(expression))
    flags = 0
    if m:
        expression = m.group(1)
        flags = re.IGNORECASE if "i" in (m.group(2) or "") else 0
    return re.search(expression, value, flags) is not None


def _match(value: str, identifier, ctx: Context) -> bool:
    other = ctx.value(identifier)
    return other is not None and value == other


def _different(value: str, identifier, ctx: Context) -> bool:
    other = ctx.value(identifier)
    return other is not None and value != other


def _text(v) -> str:
    return "" if v is False else str(v)


RULES = {
    "notEmpty": lambda v, a, c: v != "",
    "empty": lambda v, a, c: v != "",                    # deprecated alias
    "email": lambda v, a, c: REGEX["email"].search(v) is not None,
    "url": lambda v, a, c: REGEX["url"].search(v) is not None,
    "regExp": lambda v, a, c: _reg_exp(v, a),
    "integer": lambda v, a, c: _range(v, a, "integer"),
    "decimal": lambda v, a, c: _range(v, a, "decimal"),
    "number": lambda v, a, c: _range(v, a, "number"),
    "minValue": lambda v, a, c: _range(v, f"{a}..", "number"),
    "maxValue": lambda v, a, c: _range(v, f"..{a}", "number"),
    "is": lambda v, a, c: v.lower() == _text(a).lower(),
    "isExactly": lambda v, a, c: v == _text(a),
    "not": lambda v, a, c: v.lower() != _text(a).lower(),
    "notExactly": lambda v, a, c: v != _text(a),
    "contains": lambda v, a, c: _contains(v, a, re.IGNORECASE),
    "containsExactly": lambda v, a, c: _contains(v, a),
    "doesntContain": lambda v, a, c: not _contains(v, a, re.IGNORECASE),
    "doesntContainExactly": lambda v, a, c: not _contains(v, a),
    "minLength": lambda v, a, c: _range(v, f"{a}..", "integer", True),
    "exactLength": lambda v, a, c: _range(v, f"{a}..{a}", "integer", True),
    "maxLength": lambda v, a, c: _range(v, f"..{a}", "integer", True),
    "size": lambda v, a, c: _range(v, a, "integer", True),
    "match": _match,
    "different": _different,
}


def parse_fields(fields: dict) -> dict[str, FieldRules]:
    """form.js ``get.fieldsFromShorthand``: ``{name: ["notEmpty", {"type": ...}]}``.

    A field maps to a list of rule strings, a single rule string, or a dict
    ``{"rules": [...], "identifier", "optional", "depends", "errorLimit"}`` whose rules are
    strings or dicts with ``type`` and the optional ``prompt`` / ``value`` (form.js turns every
    item of a *list* into ``{type: item}``, so a dict inside a list is not a rule).
    """
    out: dict[str, FieldRules] = {}
    for name, spec in fields.items():
        opts: dict = {}
        full = isinstance(spec, dict)
        if full:
            opts, spec = spec, spec.get("rules", [])
        if isinstance(spec, str):
            spec = [spec]
        rules = []
        for r in spec:
            if isinstance(r, str):
                rules.append(Rule(r))
            elif full:
                rules.append(Rule(r["type"], r.get("prompt"), r.get("value"), r.get("shouldTrim")))
            else:
                raise ValueError(f"field {name!r}: a rule in a list must be a string, got {r!r}")
        out[name] = FieldRules(opts.get("identifier", name), rules, bool(opts.get("optional")),
                               opts.get("depends"), int(opts.get("errorLimit", 0)))
    return out


class Validator:
    """The rules of a form and the settings that decide how a failure is reported."""

    def __init__(self, fields: dict | None = None, settings: Settings | None = None):
        self.settings = settings or Settings()
        self.fields = parse_fields(fields or {})

    def rule_ok(self, rule: Rule, value: str, ctx: Context) -> bool:
        """``validate.rule`` for one field value (form.js trims it unless the rule says not)."""
        fn = RULES.get(rule_name(rule))
        if fn is None:
            raise KeyError(f"There is no rule matching the one you specified: {rule.type!r}")
        trim = rule.should_trim if rule.should_trim is not None else self.settings.should_trim
        v = value.strip() if trim else value
        return bool(fn(v, ancillary_value(rule), ctx))

    def field_label(self, identifier: str, ctx: Context, use_id_as_fallback: bool = False) -> str:
        label = ctx.label(identifier)
        if label:
            return label
        return ctx.placeholder(identifier) or (identifier if use_id_as_fallback
                                               else UNSPECIFIED_FIELD)

    def prompt(self, rule: Rule, identifier: str, ctx: Context) -> str:
        """The text a failed rule shows (form.js ``get.prompt``)."""
        name = rule_name(rule)
        ancillary = ancillary_value(rule)
        value = ctx.value(identifier) or ""
        prompt = rule.prompt or self.settings.prompts.get(name) or UNSPECIFIED_RULE
        requires_value, requires_name = "{value}" in prompt, "{name}" in prompt
        if (ancillary and name in ("integer", "decimal", "number", "size")
                and ".." in str(ancillary)):
            parts = str(ancillary).split("..")[:2]
            if not rule.prompt and name != "size":
                if parts[0] == "":
                    suffix = self.settings.prompts["maxValue"].replace("{ruleValue}", "{max}")
                elif parts[1] == "":
                    suffix = self.settings.prompts["minValue"].replace("{ruleValue}", "{min}")
                else:
                    suffix = self.settings.prompts["range"]
                prompt += suffix.replace("{name}", " " + AND)
            prompt = prompt.replace("{min}", parts[0]).replace("{max}", parts[1])
        if ancillary and name in ("match", "different"):
            prompt = prompt.replace("{ruleValue}",
                                    self.field_label(str(ancillary), ctx, True))
        if requires_value:
            prompt = prompt.replace("{value}", value)
        if requires_name:
            prompt = prompt.replace("{name}", self.field_label(identifier, ctx))
        prompt = prompt.replace("{identifier}", identifier)
        return prompt.replace("{ruleValue}", "false" if ancillary is False else str(ancillary))

    def check_field(self, identifier: str, ctx: Context,
                    tracker: dict[str, list[str]] | None = None) -> tuple[bool, list[str]]:
        """``(valid, prompts)`` of one field (form.js ``validate.field``): whether every rule
        is met and the prompt of each failed rule. A field with no rules, a disabled one, an
        optional blank one and one whose ``depends`` field is blank are valid with no prompts.

        ``tracker`` is the form-wide ``formErrorsTracker``: in the message-list mode a prompt
        already listed for the field is not listed twice (so a field can be invalid with fewer
        prompts than failed rules, even none).
        """
        spec = self.fields.get(identifier)
        raw = ctx.value(identifier)
        if spec is None or not spec.rules or raw is None or ctx.disabled(identifier):
            return True, []
        if spec.optional and raw.strip() == "":
            return True, []
        if spec.depends is not None:
            dep = ctx.value(spec.depends)
            if dep is None or dep.strip() == "":
                return True, []
        limit = spec.error_limit or self.settings.error_limit
        tracker = {} if tracker is None else tracker
        errors: list[str] = []
        valid = True
        for rule in spec.rules:
            if limit and len(errors) >= limit:
                break
            if self.rule_ok(rule, raw, ctx):
                continue
            valid = False
            text = self.prompt(rule, identifier, ctx)
            if not self.settings.inline:
                seen = tracker.get(identifier)
                if ((seen is None or text not in seen)
                        and (not limit or len(seen or []) < limit)):
                    errors.append(text)
                    tracker.setdefault(identifier, []).append(text)
            else:
                errors.append(text)
        return valid, errors
