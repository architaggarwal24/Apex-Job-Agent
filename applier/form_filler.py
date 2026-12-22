"""
applier/form_filler.py — Playwright form filling executor.

Executes a FormAnalysis fill plan on any live page.
Handles: text, email, tel, number, textarea, select, checkbox, radio, file, date.
Uses human-like typing delays and fallback selector chains.
"""

import logging
import random
import time
from pathlib import Path

from core.config import cfg
from applier.answers import fit_to_options
from applier.form_analyzer import FormAnalysis, FormField

logger = logging.getLogger(__name__)


def _delay(lo: float = 0.3, hi: float = 0.8):
    time.sleep(random.uniform(lo, hi))


def _resolve(page, f: FormField):
    """Try primary selector then fallbacks. Returns (element, selector) or (None, None)."""
    candidates = [f.selector] + _fallbacks(f)
    for sel in candidates:
        if not sel:
            continue
        try:
            el = page.query_selector(sel)
            if el and el.is_visible():
                return el, sel
        except Exception:
            continue
    return None, None


def _css_escape_attr(value: str) -> str | None:
    """
    Escape a value for safe use inside a CSS attribute selector's
    quoted string, e.g. [name='VALUE']. Returns None if the value
    is unsuitable for a selector (empty, contains newlines, or is
    too long to be a meaningful exact/substring match).

    Without this, a field label like "What's your notice period?"
    produced the selector [aria-label='What's your notice period?' i]
    — invalid CSS (unescaped apostrophe breaks the quoted string),
    which page.query_selector() raises on. That exception is caught
    by the broad `except Exception: continue` in _resolve(), so it
    didn't crash the apply flow, but it silently meant NO fallback
    selectors worked for any field whose label contains an apostrophe
    — extremely common in real-world forms ("What's", "you've", etc).
    """
    if not value:
        return None
    if "\n" in value or "\r" in value:
        return None
    if len(value) > 80:
        # Long sentences make poor/slow substring selectors and are
        # more likely to contain punctuation that needs escaping.
        return None
    # Escape backslashes first, then quotes, per CSS string escaping rules.
    escaped = value.replace("\\", "\\\\").replace("'", "\\'")
    return escaped


def _fallbacks(f: FormField) -> list[str]:
    key   = _css_escape_attr(f.field_key)
    alts: list[str] = []
    if key:
        for attr in ("name", "id", "data-field", "aria-label"):
            alts += [f"[{attr}='{key}']", f"[{attr}*='{key}' i]"]

    label = _css_escape_attr(f.label)
    if label:
        alts += [f"input[placeholder*='{label}' i]",
                 f"textarea[placeholder*='{label}' i]"]

    type_map = {
        "email":  ["input[type='email']"],
        "tel":    ["input[type='tel']", "input[name*='phone' i]", "input[name*='mobile' i]"],
        "file":   ["input[type='file']"],
        "date":   ["input[type='date']"],
        "number": ["input[type='number']"],
    }
    alts += type_map.get(f.field_type, [])
    return alts


def _fill_one(page, f: FormField, resume_path: Path | None = None) -> bool:
    value = f.fill_value()
    ftype = f.field_type.lower()

    if ftype in ("file", "upload"):
        target = resume_path or cfg.RESUME_PATH
        if "cover" in f.field_key.lower() or "cover" in f.label.lower():
            cl = cfg.ROOT_DIR / "cover_letter.pdf"
            if cl.exists():
                target = cl
        try:
            el, _ = _resolve(page, f)
            if el and Path(str(target)).exists():
                el.set_input_files(str(target))
                _delay(1.5, 2.5)
                return True
        except Exception as e:
            logger.debug(f"File upload error {f.label}: {e}")
        return False

    if not value:
        return False

    el, sel = _resolve(page, f)
    if not el:
        logger.debug(f"Element not found: {f.label} ({f.selector})")
        return False
    try:
        if (el.get_attribute("type") or "").lower() == "password":
            return False                       # never typed into: you sign in yourself (applier/workday.py)
    except Exception:
        pass
    from applier import workday
    if workday.is_listbox(el):
        try:
            el.scroll_into_view_if_needed()
        except Exception:
            pass
        return workday.fill_listbox(page, el, value, f.label)

    try:
        el.scroll_into_view_if_needed()
        _delay(0.1, 0.3)

        if ftype in ("text", "email", "tel", "number", "url", "search"):
            el.click()
            _delay(0.1, 0.2)
            el.fill("")
            _delay(0.05, 0.1)
            for ch in value:
                page.keyboard.type(ch, delay=random.randint(40, 100))
            _delay(0.2, 0.5)

        elif ftype == "textarea":
            el.click()
            _delay(0.2, 0.4)
            el.fill(value)
            _delay(0.3, 0.6)

        elif ftype == "select":
            filled = False
            for attempt in (lambda: el.select_option(value=value),
                            lambda: el.select_option(label=value)):
                try:
                    attempt()
                    filled = True
                    break
                except Exception:
                    pass
            if not filled and f.options:
                # The option that MEANS the answer ("30" -> "1 Month", "Yes" -> "Yes, I am
                # authorised"). Never the first option as a guess: a wrong pick looks filled
                # and nobody notices; an unmatched one comes back to you as a question.
                best = fit_to_options(value, f.options, f.label)
                if best is not None:
                    try:
                        el.select_option(label=best)
                        filled, value = True, best
                    except Exception:
                        pass
            if not filled:
                return False
            _delay(0.2, 0.4)

        elif ftype == "checkbox":
            want = value.lower() in ("yes", "true", "1", "on", "checked")
            if el.is_checked() != want:
                el.click()
            _delay(0.1, 0.3)
            return el.is_checked() == want

        elif ftype == "radio":
            radio = _radio_for(page, sel, value, f)
            if radio is None:
                return False
            radio.click()
            _delay(0.1, 0.3)
            try:
                return bool(radio.is_checked())
            except Exception:
                return True

        elif ftype == "date":
            el.click()
            _delay(0.1, 0.2)
            el.fill(value)
            _delay(0.1, 0.2)

        else:
            try:
                el.fill(value)
            except Exception:
                el.click()
                for ch in value:
                    page.keyboard.type(ch, delay=random.randint(40, 100))

        return holds(el, ftype, value)

    except Exception as e:
        logger.debug(f"Fill error {f.label} ({sel}): {e}")
        return False


def _radio_for(page, sel: str, value: str, f: FormField):
    """The radio button for `value`: by its value attribute, else by the option
    label that means the answer. None when there is none - never the first
    button of the group as a guess."""
    esc = _css_escape_attr(value)
    if esc:
        try:
            r = page.query_selector(f"{sel}[value='{esc}']")
            if r:
                return r
        except Exception:
            pass
    pick = fit_to_options(value, f.options, f.label) if f.options else None
    if pick is None:
        return None
    try:
        radios = page.query_selector_all(sel)
    except Exception:
        return None
    for r in radios:
        try:
            text = r.evaluate("""el => { const l = (el.id && document.querySelector('label[for="' + CSS.escape(el.id) + '"]'))
                                   || el.closest('label'); return ((l && l.textContent) || el.value || '').trim(); }""")
        except Exception:
            continue
        if text.casefold() == pick.casefold() or (r.get_attribute("value") or "").casefold() == pick.casefold():
            return r
    return None


def _current(el, ftype: str) -> str | None:
    """What the page holds now for a text-like field or a select (its chosen
    option's text); None when it can't be read."""
    try:
        if ftype == "select":
            return el.evaluate("el => el.tagName === 'BUTTON' ? (el.innerText || '').trim() + '\\u0000' : "
                               "el.selectedOptions && el.selectedOptions.length ? "
                               "el.selectedOptions[0].textContent.trim() + '\\u0000' + el.value : ''")
        return el.input_value()
    except Exception:
        return None


def holds(el, ftype: str, value: str) -> bool:
    """Whether the field still holds `value` (read back from the page). Spaces
    and case don't matter; a phone mask that only adds spaces, dashes or brackets
    is still the same number. A field that can't be read counts as holding it."""
    if ftype not in ("text", "email", "tel", "number", "url", "search", "textarea", "date", "select"):
        return True
    now = _current(el, ftype)
    if now is None:
        return True
    want = (value or "").strip().casefold()
    if ftype == "select":
        text, _, val = now.partition("\u0000")
        return bool(text or val) and (want in (text.strip().casefold(), val.strip().casefold())
                                      or want in text.strip().casefold())
    got = now.strip().casefold()
    if got == want or not want:
        return True
    if not got:
        return False                                  # emptied: the clearest sign something typed over it
    if ftype in ("tel", "number"):
        digits = lambda x: "".join(ch for ch in x if ch.isdigit())
        return bool(digits(want)) and digits(got).endswith(digits(want)[-10:])
    if " ".join(got.split()) == " ".join(want.split()):
        return True
    # A site that tidies what was typed ("bangalore" -> "Bangalore, Karnataka") still
    # holds the answer; one that replaced it shares no word with it.
    words = lambda x: {w for w in "".join(ch if ch.isalnum() else " " for ch in x).split() if len(w) > 1}
    return bool(words(want) & words(got))


def execute(page, analysis: FormAnalysis,
            resume_path: Path | None = None,
            only_missing: bool = False) -> tuple[list[FormField], list[FormField]]:
    """
    Execute a fill plan on the active page.

    Args:
        only_missing: If True, only fill fields with needs_manual=True (iteration 2)

    Returns:
        (filled, failed) lists of FormField
    """
    fields = analysis.missing if only_missing else analysis.fields
    filled, failed = [], []

    logger.info(f"  [FormFiller] Filling {len(fields)} fields "
                f"(only_missing={only_missing})")

    # Uploads first: many career sites read the resume the moment it is uploaded and
    # type what they found into the other fields. Uploading last let that overwrite
    # the answers we had just filled.
    fields = sorted(fields, key=lambda f: 0 if f.field_type in ("file", "upload") else 1)
    for f in fields:
        if not f.fill_value() and f.field_type not in ("file", "upload"):
            if f.needs_manual:
                failed.append(f)
            continue

        try:
            el = _resolve(page, f)[0]
            if el:
                el.scroll_into_view_if_needed()
                _delay(0.1, 0.2)
        except Exception:
            pass

        ok = _fill_one(page, f, resume_path)
        if ok:
            filled.append(f)
            logger.debug(f"    ✓ {f.label}")
        else:
            failed.append(f)
            logger.debug(f"    ✗ {f.label}")
        _delay(0.4, 1.0)

    filled, failed = verify(page, filled, failed, resume_path)
    logger.info(f"  [FormFiller] ✓ {len(filled)} filled  ✗ {len(failed)} failed")
    return filled, failed


def verify(page, filled: list, failed: list, resume_path=None, refill=None) -> tuple[list, list]:
    """The last look before anyone reviews: read every filled field back. One the
    page changed after we filled it (a script reformatting it, the resume parser
    typing over it) is filled once more; if it still doesn't hold the answer it
    moves to `failed`, so it is flagged instead of looking done."""
    refill = refill or (lambda f: _fill_one(page, f, resume_path))
    ok, bad = [], list(failed)
    for f in filled:
        ftype = (f.field_type or "").lower()
        if ftype in ("file", "upload", "checkbox", "radio"):
            ok.append(f)
            continue
        try:
            el = _resolve(page, f)[0]
        except Exception:
            el = None
        if el is None or holds(el, ftype, f.fill_value()):
            ok.append(f)
            continue
        logger.info(f"  [FormFiller] {f.label!r} changed after it was filled; filling it again")
        if refill(f):
            ok.append(f)
        else:
            f.needs_manual = True
            bad.append(f)
    return ok, bad


def click_next(page, analysis: FormAnalysis) -> bool:
    from applier import workday
    btn = workday.next_button(page)                # Workday's "Save and Continue" (never its Submit)
    if btn is not None:
        try:
            btn.click()
            _delay(2.0, 3.5)
            return True
        except Exception:
            pass
    candidates = [
        analysis.next_selector,
        "button:has-text('Next')",     "button:has-text('Continue')",
        "button:has-text('Proceed')",  "input[value*='Next' i]",
        "a:has-text('Next')",
    ]
    for sel in candidates:
        if not sel:
            continue
        try:
            btn = page.query_selector(sel)
            if btn and btn.is_visible():
                btn.click()
                _delay(2.0, 3.5)
                return True
        except Exception:
            pass
    return False


def click_submit(page, analysis: FormAnalysis) -> bool:
    from applier import workday
    btn = workday.next_button(page, want_submit=True)
    if btn is not None:
        try:
            btn.click()
            _delay(2.5, 4.0)
            return True
        except Exception:
            pass
    candidates = [
        analysis.submit_selector,
        "button[type='submit']",
        "button:has-text('Submit')",       "button:has-text('Apply')",
        "button:has-text('Submit Application')",
        "button:has-text('Submit your application')",
        "button:has-text('Send Application')",
        "input[type='submit']",
    ]
    for sel in candidates:
        if not sel:
            continue
        try:
            btn = page.query_selector(sel)
            if btn and btn.is_visible():
                btn.click()
                _delay(2.5, 4.0)
                return True
        except Exception:
            pass
    return False
