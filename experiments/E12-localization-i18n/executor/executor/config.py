"""E12-localization-i18n executor configuration: the conditions file and the expected-outcomes file, and the realization constants.

DRAFT (operation OP-PREP-E12). Not frozen, not locked. The two JSON files are read from experiments/E12-localization-i18n/ and are listed with
their digests in run-condition.sh, so a run cannot use a different file than the one that was locked. Every expected value comes from the
expected-outcomes file (produced from the pinned SUT-01 source by expected-outcomes/derive_expected.py); no value in this module is an
expectation.
"""
import json
import os

CONDITIONS_REL = 'conditions-draft.json'
EXPECTED_REL = os.path.join('expected-outcomes', 'expected-outcomes-draft.json')

# The documented SUT-01 test account of every E12 cell (E12-D-8): the account of the E03 SUT-01 realization (experiments/E03-resetability/executor/README.md,
# section 4.1); the login page of the pinned commit pre-fills the same pair (frontend/src/pages/Login.jsx, lines 30 and 31).
ACCOUNT = 'standard_user'
PASSWORD = 'pizza123'

MARKETS = ('MX', 'US', 'CH', 'JP', 'SA')
LANGS = ('en', 'es', 'de', 'fr', 'ja', 'ar')
NAV_KEYS = ('catalog', 'checkout', 'profile', 'logout')
# Test ids of the four checkout labels that depend on the market (frontend/src/pages/Checkout.jsx).
CHECKOUT_LABEL_TESTIDS = ('label-colonia', 'label-zip-code', 'label-prefectura', 'label-district')

# Browser context (E12-D-13): the same on every cell, so that no browser default can explain a locale outcome.
VIEWPORT = {'width': 1280, 'height': 800}
BROWSER_LOCALE = 'en-US'
TIMEZONE = 'UTC'

# Timeouts in milliseconds. Navigation and actions are bounded, never retried. A wait is on structure (an element attached, the network quiet),
# never on an expected value.
NAV_TIMEOUT_MS = 30000
ACTION_TIMEOUT_MS = 15000
SETTLE_TIMEOUT_MS = 15000
QUIET_MS = 500
HTTP_TIMEOUT_S = 30
BODY_LIMIT = 262144
# Per execution, in seconds; PROVISIONAL, set from the durations of the DRY_RUN rounds before the START and never tuned to an outcome.
WATCHDOG_S = {'api': 180, 'web': 600}


class ConfigError(Exception):
    """The conditions file or the expected-outcomes file is missing, unreadable, or inconsistent."""


def campaign_dir(executor_dir):
    """experiments/E12-localization-i18n/ (the executor directory is experiments/E12-localization-i18n/executor/)."""
    return os.path.abspath(os.path.join(executor_dir, '..'))


def _read(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise ConfigError(f'{path}: {e.__class__.__name__}: {e}') from e


def load(executor_dir):
    """Return (cfg, expected) after the structural checks below. Nothing is defaulted."""
    base = campaign_dir(executor_dir)
    cfg = _read(os.path.join(base, CONDITIONS_REL))
    expected = _read(os.path.join(base, EXPECTED_REL))
    check(cfg, expected)
    return cfg, expected


def check(cfg, expected):
    problems = []
    if cfg.get('campaign_id') != 'E12-localization-i18n':
        problems.append(f'campaign_id {cfg.get("campaign_id")!r}')
    if (cfg.get('sut_pin') or {}).get('commit') != expected.get('pin'):
        problems.append('the commit of the conditions file differs from the pin of the expected-outcomes file')
    if not isinstance(cfg.get('n_per_condition'), int) or cfg['n_per_condition'] < 1:
        problems.append('n_per_condition')
    conds = cfg.get('conditions')
    if not isinstance(conds, list) or not conds:
        problems.append('no conditions')
        conds = []
    seen = set()
    for c in conds:
        cid = c.get('condition_id')
        if cid in seen:
            problems.append(f'duplicate condition {cid}')
        seen.add(cid)
        if c.get('surface') not in ('api', 'web'):
            problems.append(f'{cid}: surface {c.get("surface")!r}')
        m = (expected.get('markets') or {}).get(c.get('market'))
        if m is None:
            problems.append(f'{cid}: market {c.get("market")!r} has no expected outcomes')
            continue
        if c.get('default_language') != m.get('default_language') or c.get('currency') != m.get('currency') \
                or c.get('decimal_places') != m.get('decimal_places'):
            problems.append(f'{cid}: language, currency or decimal places differ from the expected-outcomes file')
        wanted = ['A0', 'A1', 'A2'] + (['A3'] if c.get('market') == 'CH' else []) if c.get('surface') == 'api' else \
            ['P-LANG', 'P-DIR', 'P-NAV', 'P-NAMES', 'P-PRICE', 'P-CHECKOUT'] + (['P-TOGGLE'] if c.get('market') == 'CH' else [])
        if c.get('predicates') != wanted:
            problems.append(f'{cid}: predicates {c.get("predicates")!r} (expected {wanted!r})')
    if problems:
        raise ConfigError('; '.join(problems))


def condition(cfg, condition_id):
    for c in cfg['conditions']:
        if c['condition_id'] == condition_id:
            return c
    raise ConfigError(f'{condition_id} is not a condition of the conditions file')
