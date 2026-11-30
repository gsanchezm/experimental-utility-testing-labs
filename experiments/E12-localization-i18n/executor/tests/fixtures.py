"""Shared fixtures of the E12 executor tests (DRAFT, operation OP-PREP-E12).

Everything is built from the real conditions file and expected-outcomes file, so a test that passes on a "perfect" observation proves the
predicates agree with the pre-registered table, and a test that mutates one value proves the predicate that should notice does. No network, no
browser, no SUT code. The price renderer imitates, by hand, the shapes that ICU produces for the five locales (digit shapes, separators, the
glyph and its place); it is a fixture, not a claim about any browser build.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXEC_DIR = os.path.abspath(os.path.join(HERE, '..'))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
sys.path.insert(0, EXEC_DIR)
sys.path.insert(0, HERE)

from executor import config  # noqa: E402

CFG, EXP = config.load(EXEC_DIR)
PIDS = tuple(f'p{i:02d}' for i in range(1, 13))
ARABIC_INDIC = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')


def condition(cid):
    return config.condition(CFG, cid)


def conditions(surface):
    return [c for c in CFG['conditions'] if c['surface'] == surface]


def perfect_catalog(market, language, price_language='en'):
    m = EXP['markets'][market]
    text = EXP['api_text_by_language'][language]
    prices = m['api_catalog_no_language_header']['prices']
    return {'pizzas': [{'id': p, 'name': text[p]['name'], 'description': text[p]['description'], 'price': prices[p], 'currency': m['currency'],
                        'currency_symbol': m['currency_symbol']} for p in PIDS],
            'country_code': market, 'currency': m['currency']}


def perfect_countries():
    out = []
    for code, m in EXP['markets'].items():
        out.append({'code': code, 'currency': m['currency'], 'currency_symbol': m['currency_symbol'], 'required_fields': m['required_fields'],
                    'optional_fields': [], 'tip_field': m['tip_field'], 'tip_mode': 'percentage', 'tip_percentages': [0, 10, 15],
                    'tax_rate': m['tax_rate'], 'delivery_fee': 1.0, 'languages': m['languages'], 'decimal_places': m['decimal_places']})
    return out


def obs(status, body):
    return {'status': status, 'body': body, 'error': None, 'evidence': None}


def perfect_api_observations(c):
    m = EXP['markets'][c['market']]
    o = {'A0': obs(200, perfect_countries()),
         'A1': obs(200, perfect_catalog(c['market'], m['api_catalog_no_language_header']['language'])),
         'A2': obs(200, perfect_catalog(c['market'], m['api_catalog_default_language_header']['language']))}
    if 'A3' in c['predicates']:
        o['A3'] = obs(200, perfect_catalog(c['market'], 'fr'))
    return o


def render_price(market, value):
    """Imitation of the formatted price text of the web client for each market (digits, separators, glyph)."""
    if market in ('MX', 'US'):
        return f'${value:,.2f}'
    if market == 'CH':
        return "CHF " + f'{value:,.2f}'.replace(',', '’')
    if market == 'JP':
        return f'￥{value:,.0f}'
    s = f'{value:,.2f}'.translate(ARABIC_INDIC).replace('.', '٫').replace(',', '٬')
    return f'‏{s} ر.س.‏'


def perfect_web_facts(c):
    market = c['market']
    m = EXP['markets'][market]
    w = m['web_expected_default_language']
    prices = m['api_catalog_no_language_header']['prices']
    facts = {'html_lang': w['html_lang'], 'html_dir': w['html_dir'], 'nav_labels': dict(w['nav_labels']), 'item_names': dict(w['item_names']),
             'item_prices': {p: render_price(market, prices[p]) for p in PIDS},
             'checkout_labels': dict(w['checkout_labels_present']), 'toggle': None, 'errors': [], 'steps': {}}
    if market == 'CH':
        fr = m['web_expected_after_toggle_fr']
        facts['toggle'] = {'html_lang': fr['html_lang'], 'nav_labels': dict(fr['nav_labels']), 'checkout_labels': dict(fr['checkout_labels_present']),
                           'item_names': dict(fr['item_names'])}
    return facts
