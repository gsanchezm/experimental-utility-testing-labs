"""E12-localization-i18n realization for the web cells of SUT-01 (E12-SUT01-WEB-<market>).

DRAFT (operation OP-PREP-E12). One execution, in a fresh browser context, with the documented account standard_user. The market is chosen with the
REAL market button of the login page (the E03 and E09 realizations inject client state instead, which would bypass the mechanism under test and is
not used here). The test ids below were read from the pinned source (source-reading-draft.md, section 2); at the configured 1280 x 800 viewport the
ids that pass through tid() carry the suffix -desktop (frontend/src/hooks/useResponsive.js).

  starting-state   GET /health of the api answers 200; the web root loads and the login screen is attached (otherwise START_SURFACE_NOT_READY)
  method           1. username and password, the market button, the login button; wait for the route /catalog
                   2. the catalog (structure wait: screen-catalog attached, then the network quiet): html@lang, html@dir, the four navigation labels
                      (before any item is added, so the cart count is not in the label), the 12 names, the 12 prices, the 12 descriptions (recorded
                      only), one screenshot
                   3. one item (p01) added through the customizer modal; the navigation link to /checkout; wait for label-address (a form-only
                      element: screen-checkout also exists in the empty-cart branch); the checkout labels present
                   4. CH only: the French toggle (lang-fr), then html@lang, the navigation labels and the checkout label, then the catalog again
                      for the names. No order is placed.
  classification   predicates.evaluate_web

A wait is on structure, never on an expected value. A step that fails is recorded (errors, and for a missing element every data-testid of the
page, the DOM and a screenshot), and the later reads still run: a missing element makes its predicate False, it is not an exclusion.
"""
import re

from . import attempt, config, instance, predicates, web
from .common import StartNotReady

HTML_JS = "() => ({lang: document.documentElement.getAttribute('lang'), dir: document.documentElement.getAttribute('dir')})"
# The text nodes that are direct children of the element (nav-checkout also holds the cart-count span once the cart is not empty).
OWN_TEXT_JS = """(id) => { const el = document.querySelector('[data-testid="' + id + '"]'); if (!el) return null;
  return Array.from(el.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim(); }"""
LIST_JS = """(prefix) => Array.from(document.querySelectorAll('[data-testid^="' + prefix + '"]')).map(e => [e.getAttribute('data-testid'), e.textContent])"""
LABELS_JS = """(ids) => Object.fromEntries(ids.map(id => { const el = document.querySelector('[data-testid="' + id + '"]'); return [id, el ? el.textContent : null]; }).filter(([k, v]) => v !== null))"""
NAV_TESTIDS = {'catalog': 'nav-catalog', 'checkout': 'nav-checkout', 'profile': 'nav-profile', 'logout': 'logout-btn'}
SEL = lambda tid: f'[data-testid="{tid}"]'  # noqa: E731
FIRST_ITEM = 'p01'


class WebRealization(attempt.Realization):
    PLATFORM = 'web'
    SURFACE = 'web'
    PAIRS = (('web', 'web'), ('api', 'api'))

    def __init__(self, job):
        super().__init__(job)
        self.b = None
        self.s = None

    @property
    def site(self):
        return instance.base(self.job.instance, 'web')

    def open(self):
        self.job.tools['api_client'] = {'tool': 'python3 urllib.request', 'version': _py()}
        self.b = web.Browser(self.job)

    def bind(self, run):
        self.b.ensure(run)
        self.s = None

    # ---- starting-state ------------------------------------------------------------------------------------------
    def starting_state(self, run, rec):
        api = instance.base(self.job.instance, 'api')
        health = run.http('GET', f'{api}/health', label='start-health')
        rec['observation'] = {'api_health_status': health.status, 'api_health_error': health.error}
        if health.status != 200:
            raise StartNotReady(f'GET {api}/health answered {health.status} {health.error or ""}'.strip())
        run.scrub.secret(config.PASSWORD)
        self.s = self.b.session(run, 'web')
        try:
            status = self.s.goto(self.site + '/')
        except Exception as e:  # noqa: BLE001 - the web root does not load: the surface is not reached
            raise StartNotReady(f'the web root did not load: {e.__class__.__name__}') from e
        rec['observation']['root_status'] = status
        shown = self.s.attached(SEL('screen-login'))
        rec['observation']['screen_login'] = shown
        if shown is not True:
            raise StartNotReady(f'the login screen is not attached (root status {status}; {shown})')

    # ---- method --------------------------------------------------------------------------------------------------
    def method(self, run, rec):
        c = self.job.c
        market = c['market']
        s, p = self.s, self.s.page
        facts = {'errors': [], 'steps': {}, 'html_lang': None, 'html_dir': None, 'nav_labels': {}, 'item_names': {}, 'item_prices': {},
                 'item_descriptions': {}, 'checkout_labels': {}, 'toggle': None}
        try:
            self._step(run, facts, 'login', lambda: self._login(run, facts, market))
            self._step(run, facts, 'catalog', lambda: self._read_catalog(run, facts))
            self._step(run, facts, 'add-item', lambda: self._add_item(facts))
            self._step(run, facts, 'checkout', lambda: self._read_checkout(run, facts))
            if 'P-TOGGLE' in c['predicates']:
                self._step(run, facts, 'toggle-fr', lambda: self._toggle_fr(run, facts))
        finally:
            facts['final_url'] = self._safe(lambda: p.url)
            run.jsonfile('web-facts', facts)
        rec['observation'] = {'errors': len(facts['errors']), 'steps': facts['steps']}
        return facts

    def _safe(self, fn, default=None):
        try:
            return fn()
        except Exception:  # noqa: BLE001 - evidence only
            return default

    def _step(self, run, facts, name, fn):
        try:
            fn()
            facts['steps'][name] = 'done'
        except Exception as e:  # noqa: BLE001 - a step that fails is an observation; the later reads still run
            facts['steps'][name] = 'failed'
            facts['errors'].append(f'{name}: {e.__class__.__name__}: {str(e).splitlines()[0] if str(e) else ""}')
            run.log('step-error', step=name, error=facts['errors'][-1])
            self._dump(run, name)

    def _dump(self, run, tag):
        """What explains a missing locator: every data-testid, the DOM, a screenshot."""
        s = self.s
        run.evidence(lambda: run.jsonfile(f'{tag}-testids', {'url': s.page.url, 'title': s.page.title(), 'testids': s.testids()}))
        run.evidence(lambda: run.text(f'{tag}-dom', s.page.content(), 'html'))
        run.evidence(lambda: run.binary(f'{tag}-screenshot', s.page.screenshot(), 'png'))

    def _login(self, run, facts, market):
        p = self.s.page
        p.locator(SEL('username-desktop')).fill(config.ACCOUNT)
        p.locator(SEL('password-desktop')).fill(config.PASSWORD)
        p.locator(SEL(f'market-{market}')).click()
        facts['market_pressed'] = p.locator(SEL(f'market-{market}')).get_attribute('aria-pressed')
        p.locator(SEL('login-button-desktop')).click()
        p.wait_for_url('**/catalog', timeout=config.NAV_TIMEOUT_MS)

    def _read_catalog(self, run, facts):
        s, p = self.s, self.s.page
        facts['catalog_ready'] = {'screen_catalog': s.attached(SEL('screen-catalog')), 'first_name': s.attached('h2[data-testid^="pizza-name-"]')}
        facts['catalog_settle'] = s.settle()
        self._read_catalog_texts(p, facts)
        facts['html'] = p.evaluate(HTML_JS)
        facts['html_lang'], facts['html_dir'] = facts['html']['lang'], facts['html']['dir']
        facts['nav_labels'] = {k: p.evaluate(OWN_TEXT_JS, tid) for k, tid in NAV_TESTIDS.items()}
        run.evidence(lambda: run.binary('catalog-screenshot', p.screenshot(), 'png'))
        if facts['catalog_ready']['first_name'] is not True:
            raise RuntimeError('no item name was attached on the catalog')

    @staticmethod
    def _read_catalog_texts(p, facts):
        for key, prefix in (('item_names', 'pizza-name-'), ('item_prices', 'pizza-price-'), ('item_descriptions', 'pizza-description-')):
            found, suffixes = {}, set()
            for tid, text in p.evaluate(LIST_JS, prefix):
                m = re.fullmatch(re.escape(prefix) + r'(p\d{2})(-desktop|-responsive)?', tid or '')
                if m:
                    found[m.group(1)] = text
                    suffixes.add(m.group(2) or '')
            facts[key] = found
            facts.setdefault('testid_suffixes', {})[key] = sorted(suffixes)

    def _add_item(self, facts):
        p = self.s.page
        p.locator(SEL(f'add-to-cart-{FIRST_ITEM}-desktop')).click()
        p.locator(SEL('confirm-add-to-cart')).click()
        p.locator(SEL('confirm-add-to-cart')).wait_for(state='detached', timeout=config.ACTION_TIMEOUT_MS)
        facts['added_item'] = FIRST_ITEM

    def _read_checkout(self, run, facts):
        s, p = self.s, self.s.page
        p.locator(SEL('nav-checkout')).click()
        facts['checkout_ready'] = s.attached(SEL('label-address'))
        facts['checkout_settle'] = s.settle()
        facts['checkout_labels'] = p.evaluate(LABELS_JS, list(config.CHECKOUT_LABEL_TESTIDS))
        facts['checkout_url'] = p.url
        if facts['checkout_ready'] is not True:
            raise RuntimeError('label-address (a form-only element of the checkout page) was not attached')

    def _toggle_fr(self, run, facts):
        s, p = self.s, self.s.page
        t = {'de_pressed_before': p.locator(SEL('lang-de')).get_attribute('aria-pressed'),
             'fr_pressed_before': p.locator(SEL('lang-fr')).get_attribute('aria-pressed')}
        facts['toggle'] = t
        p.locator(SEL('lang-fr')).click()
        t['fr_pressed_after'] = s.attached('[data-testid="lang-fr"][aria-pressed="true"]')
        t['settle'] = s.settle()
        t['html_lang'] = p.evaluate(HTML_JS)['lang']
        t['nav_labels'] = {k: p.evaluate(OWN_TEXT_JS, tid) for k, tid in NAV_TESTIDS.items()}
        t['checkout_labels'] = p.evaluate(LABELS_JS, list(config.CHECKOUT_LABEL_TESTIDS))
        p.locator(SEL('nav-catalog')).click()
        t['catalog_ready'] = {'screen_catalog': s.attached(SEL('screen-catalog')), 'first_name': s.attached('h2[data-testid^="pizza-name-"]')}
        t['catalog_settle'] = s.settle()
        scratch = {}
        self._read_catalog_texts(p, scratch)
        t['item_names'] = scratch['item_names']
        run.evidence(lambda: run.binary('catalog-after-toggle-screenshot', p.screenshot(), 'png'))

    # ---- classification --------------------------------------------------------------------------------------------
    def evaluate(self, observations):
        return predicates.evaluate_web(self.job.c, observations, self.job.expected)

    def end(self, run):
        if self.s is not None:
            self.s.close()
            self.s = None

    def close(self):
        if self.b is not None:
            self.b.close()


def _py():
    import platform
    return platform.python_version()


REALIZATION = WebRealization
