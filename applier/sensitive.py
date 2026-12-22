# applier/sensitive.py
"""
Questions the AI must never answer on its own, checked on every analysed page
before anything is filled (applier/universal.py).

  demographic     gender, race / ethnicity, sexual orientation, pronouns,
                  religion, caste, disability, veteran status, marital status
  legal record    criminal record, convictions, arrests
  declaration     "I certify / declare / confirm the above is true", consent
                  to a background check

A demographic or legal-record answer may come from your profile, your saved
answers or you - never from the model's guess (the analyser's "most neutral
option" placeholder, or a value it made up). When the value would be the
model's:
  * an optional question is left blank;
  * a mandatory one gets the form's own "Prefer not to say" / "Decline to
    answer" option when it has one, else it becomes a question for you.
A value that already declines ("Prefer not to say") is left as it is.
A declaration is filled as usual (a form can't be sent without it) but is
always flagged in the review packet, so you tick it knowingly.

guard(fields, flat, hits) mutates the FormFields and returns one note per
field it touched: {label, kind, action} with action blank | declined | asked |
flag.
"""

import re

DEMOGRAPHIC_RX = re.compile(
    r"\b(gender|sex|race|racial|ethnic\w*|hispanic|latin[oax]|sexual orientation|lgbt\w*|transgender|"
    r"pronouns?|religio\w*|caste|disabilit\w*|disabled|handicap\w*|veteran|military status|protected veteran|"
    r"marital|self[- ]identif\w*)\b", re.I)
LEGAL_RX = re.compile(r"\b(criminal|convicted|conviction|felony|misdemeanou?r|arrested|arrest record|offen[cs]e)\b", re.I)
DECLARATION_RX = re.compile(
    r"\b(i (hereby )?(certify|declare|confirm|attest|affirm|acknowledge|understand and agree)|"
    r"(true|accurate),? (and )?(complete|correct)|to the best of my knowledge|background (check|verification)|"
    r"consent to (a |the )?(background|reference))", re.I)
DECLINE_RX = re.compile(
    r"(prefer not|decline|don'?t wish|do not wish|choose not|rather not|not to (say|answer|disclose|specify)|"
    r"wish not|i don'?t want to answer|not specified|undisclosed)", re.I)

# profile keys whose value may answer a demographic question
PROFILE_KEYS = ("gender", "ethnicity", "veteran_status", "disability_status")


def kind_of(label: str) -> str | None:
    """'demographic' | 'legal' | 'declaration' | None for a question's label."""
    text = label or ""
    if DEMOGRAPHIC_RX.search(text):
        return "demographic"
    if LEGAL_RX.search(text):
        return "legal"
    if DECLARATION_RX.search(text):
        return "declaration"
    return None


def decline_option(options) -> str | None:
    for o in options or []:
        if DECLINE_RX.search(str(o)):
            return str(o)
    return None


def _from_you(f, flat: dict, by_label: dict) -> bool:
    """Whether the field's value came from your profile, your answers or you."""
    hit = by_label.get(f.label)
    if hit and hit.get("source") in ("application", "user", "profile", "answer_bank"):
        return True
    value = (f.db_value or "").strip()
    if not value:
        return False
    key = (f.field_key or "").strip()
    known = str(flat.get(key, "") or "").strip()
    if known and known.casefold() in value.casefold():
        return True
    return any(str(flat.get(k, "") or "").strip().casefold() == value.casefold()
               for k in PROFILE_KEYS if str(flat.get(k, "") or "").strip())


def guard(fields, flat: dict | None, hits: list[dict] | None = None) -> list[dict]:
    flat = flat or {}
    by_label = {h.get("label"): h for h in (hits or [])}
    notes = []
    for f in fields:
        if (f.field_type or "").lower() in ("file", "upload"):
            continue
        kind = kind_of(f.label)
        if kind is None:
            continue
        if kind == "declaration":
            notes.append({"label": f.label, "kind": kind, "action": "flag"})
            continue
        if _from_you(f, flat, by_label):
            continue
        current = (f.db_value or f.placeholder or "").strip()
        if current and DECLINE_RX.search(current):
            continue                                      # "Prefer not to say" is no guess about you
        decline = decline_option(f.options) if (f.field_type or "").lower() in ("select", "radio") else None
        if f.is_required and decline:
            f.db_value, f.placeholder, f.needs_manual = decline, "", False
            notes.append({"label": f.label, "kind": kind, "action": "declined"})
        elif f.is_required:
            f.db_value, f.placeholder, f.needs_manual = "", "", True
            notes.append({"label": f.label, "kind": kind, "action": "asked"})
        else:
            f.db_value, f.placeholder, f.needs_manual = "", "", False
            notes.append({"label": f.label, "kind": kind, "action": "blank"})
    return notes
