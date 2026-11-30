"""E12 predicates: pure functions from what an execution read to the pre-registered predicates of the conditions file.

DRAFT (operation OP-PREP-E12). No I/O, no clock, no SUT: every function takes observations and the expected values of the
expected-outcomes file and returns {'id', 'result', 'detail'} records. `result` is True or False; a predicate that a surface cannot show
would be 'NOT_APPLICABLE' (none is configured now). Nothing here waits on or adjusts an expected value: an observation that is missing
makes its predicate False with the reason in `detail` (an element that does not exist is an observation, not an exclusion).

PREDICATE_VERSION names this logic. The price normalizer (parse_price_text) is part of the predicate P-PRICE: its rules are fixed here
before the first run and are not changed after a DRY_RUN or a measured run.
"""
import math
import re
import unicodedata

from . import config

PREDICATE_VERSION = 'e12-predicates-1'
PRICE_TOLERANCE = 1e-9
MAX_LISTED = 12
ALL_PIDS = tuple(f'p{i:02d}' for i in range(1, 13))

# ---- the price normalizer --------------------------------------------------------------------------------------------------
# Rendered price text depends on the ICU data of the browser (digit shapes, separators, the glyph and its position). The predicate reads the
# numeric value and the number of fraction digits, and does not read the currency glyph. The decimal separator is decided from the shape of the
# number alone (never from the expected decimal places):
#   * U+066B (Arabic decimal separator) is always the decimal separator; U+066C (Arabic thousands separator), spaces of every kind and
#     apostrophes (the de-CH grouping) are always grouping;
#   * when both '.' and ',' occur, the one that occurs last is the decimal separator and the other one groups;
#   * when only one of them occurs more than once, it groups; when it occurs once, it is the decimal separator unless exactly three digits
#     follow it (then it groups: the SUT formats at most two fraction digits, so a three-digit tail is a thousands group).
_BIDI = dict.fromkeys(map(ord, '‎‏؜‪‫‬‭‮⁦⁧⁨⁩﻿'), None)
_GROUP_CHARS = '    \'’ʼ'
_NUMBER = re.compile('[0-9](?:[0-9.,٫٬    \'’ʼ]*[0-9])?')


def _ascii_digits(text):
    return ''.join(str(unicodedata.digit(ch)) if unicodedata.category(ch) == 'Nd' else ch for ch in text)


def parse_price_text(text):
    out = {'raw': text, 'ok': False, 'value': None, 'fraction_digits': None, 'number': None, 'reason': None}
    if not isinstance(text, str) or not text.strip():
        out['reason'] = 'no text'
        return out
    t = _ascii_digits(text.translate(_BIDI))
    numbers = _NUMBER.findall(t)
    if len(numbers) != 1:
        out['reason'] = f'{len(numbers)} numbers in the text (one is required)'
        return out
    number = numbers[0]
    out['number'] = number
    core = ''.join(ch for ch in number if ch not in _GROUP_CHARS).replace('٬', '')
    decimal = '٫' if '٫' in core else None
    marks = [ch for ch in core if ch in '.,٫']
    if decimal is None and marks:
        kinds = set(marks)
        if len(kinds) == 2:
            decimal = marks[-1]
        elif len(marks) == 1:
            decimal = marks[0] if len(core.split(marks[0])[1]) != 3 else None
    if decimal is not None and core.count(decimal) != 1:
        out['reason'] = 'more than one decimal separator'
        return out
    if decimal is not None:
        integer, fraction = core.split(decimal)
    else:
        integer, fraction = core, ''
    integer = re.sub('[.,٫]', '', integer)
    if not integer.isdigit() or (fraction and not fraction.isdigit()):
        out['reason'] = 'not a number after normalization'
        return out
    out.update(ok=True, value=float(f'{integer}.{fraction}' if fraction else integer), fraction_digits=len(fraction))
    return out


# ---- helpers ---------------------------------------------------------------------------------------------------------------
def _pred(pid, ok, **detail):
    return {'id': pid, 'result': bool(ok), 'detail': detail}


def _norm(text):
    return ' '.join(text.split()) if isinstance(text, str) else None


def _same_price(a, b):
    return isinstance(a, (int, float)) and not isinstance(a, bool) and math.isclose(float(a), float(b), rel_tol=0, abs_tol=PRICE_TOLERANCE)


def _cap(items):
    return items[:MAX_LISTED] + ([f'... {len(items) - MAX_LISTED} more'] if len(items) > MAX_LISTED else [])


def _json_body(resp):
    return resp.get('body') if isinstance(resp, dict) else None


# ---- api predicates --------------------------------------------------------------------------------------------------------
def a0(resp, market, exp_m):
    """GET /api/countries (no token): the entry of the market equals the expected configuration on six fields."""
    fields = ('currency', 'currency_symbol', 'required_fields', 'tip_field', 'decimal_places', 'languages')
    body = _json_body(resp)
    status = (resp or {}).get('status')
    if status != 200 or not isinstance(body, list):
        return _pred('A0', False, reason=f'status {status}, body {type(body).__name__}')
    entries = [e for e in body if isinstance(e, dict) and e.get('code') == market]
    if len(entries) != 1:
        return _pred('A0', False, reason=f'{len(entries)} entries with code {market}', codes=[e.get('code') for e in body if isinstance(e, dict)])
    e = entries[0]
    bad = {f: {'observed': e.get(f), 'expected': exp_m[f]} for f in fields if e.get(f) != exp_m[f]}
    return _pred('A0', not bad, mismatches=bad, entries_in_list=len(body))


def _catalog_items(resp):
    body = _json_body(resp)
    if (resp or {}).get('status') != 200 or not isinstance(body, dict) or not isinstance(body.get('pizzas'), list):
        return None, f'status {(resp or {}).get("status")}, body {type(body).__name__}'
    return {p.get('id'): p for p in body['pizzas'] if isinstance(p, dict)}, None


def catalog_predicate(pid, resp, market, language, exp):
    """A1 (no language header, expected language en), A2 (the market's default language) and A3 (CH, French) share the reading of
    GET /api/pizzas. A1 and A2 read currency, price, name and description of all 12 items; A3 reads the currency fields, the names of the items
    whose French name differs from the German one, and the description of all 12 items (campaign-configuration-draft.md, section 3e)."""
    exp_m = exp['markets'][market]
    items, problem = _catalog_items(resp)
    if items is None:
        return _pred(pid, False, reason=problem, language=language)
    body = _json_body(resp)
    mism = []
    if body.get('currency') != exp_m['currency']:
        mism.append(f'response currency {body.get("currency")!r} (expected {exp_m["currency"]!r})')
    if sorted(k for k in items if isinstance(k, str)) != list(ALL_PIDS) or len(body['pizzas']) != len(ALL_PIDS):
        mism.append(f'item ids {sorted(str(k) for k in items)} ({len(body["pizzas"])} entries)')
    text = exp['api_text_by_language'][language]
    differing = [p for p, v in exp['ch_de_fr_differing_items'].items() if v['name_differs']]
    prices = exp_m['api_catalog_no_language_header']['prices']
    for p in ALL_PIDS:
        it = items.get(p)
        if it is None:
            continue
        if it.get('currency') != exp_m['currency'] or it.get('currency_symbol') != exp_m['currency_symbol']:
            mism.append(f'{p}: currency {it.get("currency")!r} symbol {it.get("currency_symbol")!r}')
        if pid in ('A1', 'A2') and not _same_price(it.get('price'), prices[p]):
            mism.append(f'{p}: price {it.get("price")!r} (expected {prices[p]!r})')
        if pid in ('A1', 'A2') or p in differing:
            if it.get('name') != text[p]['name']:
                mism.append(f'{p}: name {it.get("name")!r} (expected {text[p]["name"]!r})')
        if it.get('description') != text[p]['description']:
            mism.append(f'{p}: description {it.get("description")!r} (expected {text[p]["description"]!r})')
    return _pred(pid, not mism, language=language, items=len(items), mismatches=_cap(mism))


# ---- web predicates --------------------------------------------------------------------------------------------------------
def p_lang(facts, exp_w):
    return _pred('P-LANG', facts.get('html_lang') == exp_w['html_lang'], observed=facts.get('html_lang'), expected=exp_w['html_lang'])


def p_dir(facts, exp_w):
    return _pred('P-DIR', facts.get('html_dir') == exp_w['html_dir'], observed=facts.get('html_dir'), expected=exp_w['html_dir'])


def p_nav(facts, exp_w):
    obs = facts.get('nav_labels') or {}
    bad = {k: {'observed': _norm(obs.get(k)), 'expected': exp_w['nav_labels'][k]} for k in config.NAV_KEYS if _norm(obs.get(k)) != exp_w['nav_labels'][k]}
    return _pred('P-NAV', not bad, mismatches=bad)


def p_names(facts, exp_w):
    obs = facts.get('item_names') or {}
    bad = [f'{p}: {_norm(obs.get(p))!r} (expected {exp_w["item_names"][p]!r})' for p in ALL_PIDS if _norm(obs.get(p)) != exp_w['item_names'][p]]
    return _pred('P-NAMES', not bad, items_read=len(obs), mismatches=_cap(bad))


def p_price(facts, market, exp_m):
    """Numeric value and fraction digits of the 12 rendered prices against the table. The glyph and the formatted string are recorded
    (facts['item_prices'], `parsed` below), never asserted."""
    obs = facts.get('item_prices') or {}
    prices = exp_m['api_catalog_no_language_header']['prices']
    dp = exp_m['decimal_places']
    bad, parsed = [], {}
    for p in ALL_PIDS:
        r = parse_price_text(obs.get(p))
        parsed[p] = {k: r[k] for k in ('raw', 'value', 'fraction_digits', 'reason')}
        if not r['ok']:
            bad.append(f'{p}: {r["reason"]} ({obs.get(p)!r})')
        elif not _same_price(r['value'], prices[p]) or r['fraction_digits'] != dp:
            bad.append(f'{p}: value {r["value"]} with {r["fraction_digits"]} fraction digits from {obs.get(p)!r} (expected {prices[p]} with {dp})')
    return _pred('P-PRICE', not bad, mismatches=_cap(bad), parsed=parsed)


def p_checkout(facts, exp_w):
    """Exactly the label test ids of the market are present with the locale-file text; the other market label ids are absent."""
    present = {k: _norm(v) for k, v in (facts.get('checkout_labels') or {}).items()}
    want = exp_w['checkout_labels_present']
    absent = exp_w['checkout_label_testids_absent']
    bad = []
    for k, v in want.items():
        if k not in present:
            bad.append(f'{k} absent (expected {v!r})')
        elif present[k] != v:
            bad.append(f'{k}: {present[k]!r} (expected {v!r})')
    bad += [f'{k} present but expected absent' for k in absent if k in present]
    bad += [f'{k} present but not expected' for k in present if k not in want and k not in absent]
    return _pred('P-CHECKOUT', not bad, present=present, mismatches=bad)


def p_toggle(facts, exp_fr):
    """CH only: after the French toggle, html@lang is fr and the navigation labels, the item names and the checkout label equal the French values."""
    t = facts.get('toggle') or {}
    bad = []
    if t.get('html_lang') != exp_fr['html_lang']:
        bad.append(f'html@lang {t.get("html_lang")!r} (expected {exp_fr["html_lang"]!r})')
    nav = t.get('nav_labels') or {}
    bad += [f'nav {k}: {_norm(nav.get(k))!r} (expected {exp_fr["nav_labels"][k]!r})' for k in config.NAV_KEYS if _norm(nav.get(k)) != exp_fr['nav_labels'][k]]
    names = t.get('item_names') or {}
    bad += [f'{p}: {_norm(names.get(p))!r} (expected {exp_fr["item_names"][p]!r})' for p in ALL_PIDS if _norm(names.get(p)) != exp_fr['item_names'][p]]
    labels = {k: _norm(v) for k, v in (t.get('checkout_labels') or {}).items()}
    want = exp_fr['checkout_labels_present']
    bad += [f'{k}: {labels.get(k)!r} (expected {v!r})' for k, v in want.items() if labels.get(k) != v]
    bad += [f'{k} present but expected absent' for k in exp_fr['checkout_label_testids_absent'] if k in labels]
    return _pred('P-TOGGLE', not bad, mismatches=_cap(bad))


# ---- the conjunction -------------------------------------------------------------------------------------------------------
def evaluate_api(c, observations, exp):
    """c: the condition; observations: {'A0': resp, 'A1': resp, 'A2': resp, 'A3': resp (CH only)}. Returns the predicates in the configured order."""
    market = c['market']
    exp_m = exp['markets'][market]
    out = []
    for pid in c['predicates']:
        resp = observations.get(pid)
        if pid == 'A0':
            out.append(a0(resp, market, exp_m))
        elif pid == 'A1':
            out.append(catalog_predicate('A1', resp, market, exp_m['api_catalog_no_language_header']['language'], exp))
        elif pid == 'A2':
            out.append(catalog_predicate('A2', resp, market, exp_m['api_catalog_default_language_header']['language'], exp))
        elif pid == 'A3':
            out.append(catalog_predicate('A3', resp, market, 'fr', exp))
        else:
            raise ValueError(f'unknown api predicate {pid}')
    return out


def evaluate_web(c, facts, exp):
    market = c['market']
    exp_m = exp['markets'][market]
    exp_w = exp_m['web_expected_default_language']
    fns = {'P-LANG': lambda: p_lang(facts, exp_w), 'P-DIR': lambda: p_dir(facts, exp_w), 'P-NAV': lambda: p_nav(facts, exp_w),
           'P-NAMES': lambda: p_names(facts, exp_w), 'P-PRICE': lambda: p_price(facts, market, exp_m),
           'P-CHECKOUT': lambda: p_checkout(facts, exp_w),
           'P-TOGGLE': lambda: p_toggle(facts, exp_m['web_expected_after_toggle_fr'])}
    out = []
    for pid in c['predicates']:
        if pid not in fns:
            raise ValueError(f'unknown web predicate {pid}')
        out.append(fns[pid]())
    return out
