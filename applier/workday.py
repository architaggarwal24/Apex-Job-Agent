# applier/workday.py
"""
Workday, in the general filler (applier/universal.py). EXPERIMENTAL: written
against a replica of Workday's application pages (tests/forms), not live
tenants, so expect it to need fixes the first time it meets a real one.

Workday is a multi-step wizard (My Information, My Experience, Application
Questions, Voluntary Disclosures, Review) that the general filler already
walks page by page. What it could not do before:

  * its dropdowns are not <select>s but buttons that open a list
    (button[aria-haspopup=listbox]); they are now read as select questions and
    filled by opening the list and clicking the option that means the answer
    (applier/convert.py), never the first one;
  * its Apply button opens a choice ("Apply Manually", "Autofill with Resume");
    the manual one is picked so the agent fills the form itself;
  * its Next button is "Save and Continue" (data-automation-id
    bottom-navigation-next-button or pageFooterNextButton) and the same button
    says "Submit" on the last page: Next never clicks it then;
  * every tenant asks you to sign in or create an account. A sign-in form is
    never filled by the agent: it waits for you to sign in in the window (the
    same 90 seconds as any login wall), and the job goes to Needs you if you
    don't. This holds for every site, not only Workday: no password field is
    ever typed into.
"""

import logging
import time

logger = logging.getLogger(__name__)

APPLY_SELECTORS = ('[data-automation-id="adventureButton"]', '[data-automation-id="applyManually"]')
NEXT_SELECTORS = ('[data-automation-id="bottom-navigation-next-button"]', '[data-automation-id="pageFooterNextButton"]')
OPTION_SELECTOR = '[role="option"], [data-automation-id="promptOption"]'
OPEN_WAIT_S = 3.0

_SIGNIN_JS = r"""() => {
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  if (Array.from(document.querySelectorAll('input[type=password]')).some(vis)) return true;
  return !!document.querySelector('[data-automation-id="signInContent"], [data-automation-id="createAccountLink"],'
                                   + ' [data-automation-id="signInSubmitButton"], [data-automation-id="createAccountSubmitButton"]');
}"""

# Workday's list buttons, as fields for the analyser (same shape as form_analyzer.extract_fields).
_LISTBOX_JS = r"""() => {
  const out = [];
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const text = el => (el ? (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim() : '');
  for (const el of document.querySelectorAll('button[aria-haspopup="listbox"]')) {
    if (!vis(el)) continue;
    let label = el.getAttribute('aria-label') || '';
    const lby = el.getAttribute('aria-labelledby');
    if (!label && lby) label = lby.split(' ').map(id => text(document.getElementById(id))).filter(Boolean).join(' ');
    const box = el.closest('[data-automation-id^="formField-"]');
    if (!label && box) label = text(box.querySelector('label'));
    label = label.replace(/\s*\*\s*$/, '').replace(/\s*Select One\s*$/i, '').trim();
    const auto = el.getAttribute('data-automation-id') || (box ? box.getAttribute('data-automation-id') : '');
    let sel = el.id ? '#' + CSS.escape(el.id)
            : el.getAttribute('data-automation-id') ? 'button[data-automation-id="' + el.getAttribute('data-automation-id') + '"]'
            : box ? '[data-automation-id="' + box.getAttribute('data-automation-id') + '"] button[aria-haspopup="listbox"]'
            : '';
    if (!sel || !label) continue;
    const required = el.getAttribute('aria-required') === 'true' || !!(box && box.querySelector('[aria-required="true"], abbr[title*="required" i]'))
                     || /\*$/.test(text(box && box.querySelector('label')));
    const value = text(el);
    out.push({label, type: 'select', selector: sel, name: auto || '', required,
              value: /^select one$/i.test(value) ? '' : value, options: [], widget: 'listbox'});
  }
  return out;
}"""


def is_signin(page) -> bool:
    """A sign-in or create-account form (Workday's, or any page with a visible password field)."""
    try:
        return bool(page.evaluate(_SIGNIN_JS))
    except Exception:
        return False


def listbox_controls(page) -> list[dict]:
    try:
        return list(page.evaluate(_LISTBOX_JS) or [])
    except Exception:
        return []


def is_listbox(el) -> bool:
    try:
        return bool(el.evaluate("el => el.tagName === 'BUTTON' && el.getAttribute('aria-haspopup') === 'listbox'"))
    except Exception:
        return False


def fill_listbox(page, el, value: str, label: str = "") -> bool:
    """Open the list, pick the option that means `value`, and check the button now shows it."""
    from applier.answers import fit_to_options
    try:
        el.click()
    except Exception:
        return False
    deadline = time.monotonic() + OPEN_WAIT_S
    texts = []
    while time.monotonic() < deadline:
        try:
            opts = page.query_selector_all(OPTION_SELECTOR)
            texts = [(o.inner_text() or "").strip() for o in opts if o.is_visible()]
        except Exception:
            texts = []
        if texts:
            break
        time.sleep(0.1)
    pick = fit_to_options(value, [t for t in texts if t], label) if texts else None
    if pick is None:
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
        return False
    for o in page.query_selector_all(OPTION_SELECTOR):
        try:
            if o.is_visible() and (o.inner_text() or "").strip() == pick:
                o.click()
                break
        except Exception:
            continue
    else:
        return False
    time.sleep(0.15)
    try:
        shown = (el.inner_text() or "").strip()
    except Exception:
        return True
    return shown.casefold() == pick.casefold() or pick.casefold() in shown.casefold()


def click_apply_manually(page) -> bool:
    """After Apply, Workday asks how to apply: take "Apply Manually" when it is offered."""
    try:
        btn = page.query_selector('[data-automation-id="applyManually"]')
        if btn and btn.is_visible():
            btn.click()
            time.sleep(1.5)
            return True
    except Exception:
        pass
    return False


def next_button(page, want_submit: bool = False):
    """Workday's footer button: the Next one (want_submit=False, never when it says
    Submit) or the Submit one (want_submit=True)."""
    for sel in NEXT_SELECTORS:
        try:
            btn = page.query_selector(sel)
            if not btn or not btn.is_visible():
                continue
            says_submit = "submit" in (btn.inner_text() or "").strip().lower()
            if says_submit == want_submit:
                return btn
        except Exception:
            continue
    return None
