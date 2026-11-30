"""Test harness of the E12 executor (DRAFT, operation OP-PREP-E12): a temporary job directory, a fake SUT-01 api over HTTP, and a fake web page.

The fakes derive their answers from the expected-outcomes file, so a correct fake produces OBSERVED and a deliberately wrong fake produces the
NOT_OBSERVED that the predicate must notice. They test the plumbing of the executor (headers, order, bundles, manifests, scrubbing, outcome
mapping), not the SUT; the SUT is only read in a DRY_RUN on GitHub Actions.
"""
import base64
import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import fixtures as fx
from executor import common, instance



def _fake_token():
    """A JWT-shaped token built at run time, so that no token literal sits in a kept file."""
    enc = lambda text: base64.urlsafe_b64encode(text.encode()).decode().rstrip('=')  # noqa: E731
    return '.'.join([enc('{"alg":"HS256"}'), enc('{"sub":"fixture"}'), enc('fixture-signature')])


FAKE_TOKEN = _fake_token()


def make_job(condition_id, record_class='DRY_RUN', executions=2, api_port=1, attempt=1):
    tmp = tempfile.mkdtemp(prefix='e12-test-')
    out = os.path.join(tmp, 'out')
    inst = {'interface_version': 1, 'sut_id': 'SUT-01', 'record_class': record_class,
            'surfaces': {'web': {'base_url': 'http://127.0.0.1:1'}, 'api': {'base_url': f'http://127.0.0.1:{api_port}'}},
            'provisioning': {'route': 'fixture', 'repository': 'https://example.invalid/fixture', 'commit_sha': '9' * 40, 'release': None,
                             'asset': {'name': None, 'sha256': None}},
            'logs': []}
    with open(os.path.join(tmp, 'instance.json'), 'w', encoding='utf-8') as f:
        json.dump(inst, f)
    os.environ.update({'CONDITION_ID': condition_id, 'ASSIGNED_SUT': 'SUT-01', 'EXECUTOR_PROMPT_VERSION': 'TEST-FIXTURE-PROMPT-v1',
                       'OUTPUT_DIR': out, 'PROVENANCE_JSON': os.path.join(tmp, 'absent-provenance.json'),
                       'RUNTIME_ENVIRONMENT_JSON': os.path.join(tmp, 'absent-runtime.json'), 'RECORD_CLASS': record_class,
                       'INSTANCE_JSON': os.path.join(tmp, 'instance.json'), 'EXECUTIONS': str(executions), 'ATTEMPT': str(attempt),
                       'EXECUTOR_BASH_VERSION': '5.2.0', 'EXECUTOR_DIR': fx.EXEC_DIR})
    os.environ.pop('FIRST_EXECUTION', None)
    env = common.Env()
    job = common.Job(env, fx.CFG, fx.EXP, fx.condition(condition_id))
    os.makedirs(os.path.join(out, 'executions'), exist_ok=True)
    instance.load(job)
    job.tools.update({'executor_runtime': {'tool': 'python3', 'version': '3.12.0'}, 'scripting_runtime': {'tool': 'bash', 'version': '5.2.0'}})
    return job, tmp


def read_manifest(job, index):
    path = os.path.join(job.env.output_dir, 'executions', job.env.run_id(index), 'run-manifest.json')
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def bundle_text(job):
    """Every text file of the output tree, concatenated (for the 'a secret never appears' checks)."""
    parts = []
    for root, _d, files in os.walk(job.env.output_dir):
        for name in files:
            if name.endswith(('.json', '.log', '.txt', '.html')):
                with open(os.path.join(root, name), encoding='utf-8', errors='replace') as f:
                    parts.append(f.read())
    return '\n'.join(parts)


class FakeApi:
    """A minimal SUT-01 api. mode: correct | english_only | health_down | no_token | broken_prices."""

    def __init__(self, mode='correct'):
        self.mode = mode
        self.requests = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, status, body):
                data = json.dumps(body, ensure_ascii=False).encode('utf-8')
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                outer.requests.append(('GET', self.path, {k: v for k, v in self.headers.items()}))
                if self.path == '/health':
                    return self._send(503 if outer.mode == 'health_down' else 200, {'status': 'ok'})
                if self.path == '/api/countries':
                    return self._send(200, fx.perfect_countries())
                if self.path == '/api/pizzas':
                    if self.headers.get('Authorization') != f'Bearer {FAKE_TOKEN}':
                        return self._send(401, {'detail': 'not authenticated'})
                    market = self.headers.get('X-Country-Code')
                    lang = 'en' if outer.mode == 'english_only' else (self.headers.get('X-Language') or 'en')
                    body = fx.perfect_catalog(market, lang)
                    if outer.mode == 'broken_prices':
                        body['pizzas'][0]['price'] += 1
                    return self._send(200, body)
                return self._send(404, {'detail': 'not found'})

            def do_POST(self):
                n = int(self.headers.get('Content-Length') or 0)
                outer.requests.append(('POST', self.path, json.loads(self.rfile.read(n) or b'{}')))
                if self.path == '/api/auth/login':
                    if outer.mode == 'no_token':
                        return self._send(401, {'detail': 'bad credentials'})
                    return self._send(200, {'access_token': FAKE_TOKEN, 'username': 'standard_user', 'behavior': 'standard'})
                return self._send(404, {'detail': 'not found'})

        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.01), daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


# ---- a fake browser page for the web realization -----------------------------------------------------------------------------
class FakeLocator:
    def __init__(self, page, selector):
        self.page, self.selector = page, selector

    @property
    def first(self):
        return self

    def _tid(self):
        return self.selector.split('data-testid="')[1].split('"')[0] if 'data-testid="' in self.selector else None

    def fill(self, value):
        self.page.require(self._tid())

    def click(self):
        self.page.click(self._tid())

    def get_attribute(self, name):
        return 'true' if name == 'aria-pressed' else None

    def wait_for(self, state='attached', timeout=None):
        self.page.wait(self.selector, state)


class FakePage:
    """A tiny model of the pinned SUT-01 web client: login page, catalog, customizer modal, checkout, and the CH language toggle.
    `broken` is a set of test ids whose click raises (a missing locator)."""

    def __init__(self, market, broken=()):
        self.market = market
        self.broken = set(broken)
        self.where = 'login'
        self.selected = None
        self.logged_in = False
        self.lang = fx.EXP['markets'][market]['default_language']
        self.modal = False
        self.cart = 0
        self.url = 'http://127.0.0.1:3000/'
        self.clicks = []
        self.shots = 0

    def locator(self, selector):
        return FakeLocator(self, selector)

    def require(self, tid):
        if tid in self.broken:
            raise RuntimeError(f'Locator not found: {tid}')

    def click(self, tid):
        self.require(tid)
        self.clicks.append(tid)
        if tid.startswith('market-'):
            self.selected = tid.split('-')[1]
        elif tid == 'login-button-desktop':
            self.logged_in = True
            self.where, self.url = 'catalog', 'http://127.0.0.1:3000/catalog'
        elif tid == 'add-to-cart-p01-desktop':
            self.modal = True
        elif tid == 'confirm-add-to-cart':
            self.modal, self.cart = False, self.cart + 1
        elif tid == 'nav-checkout' and self.logged_in:
            self.where, self.url = 'checkout', 'http://127.0.0.1:3000/checkout'
        elif tid == 'nav-catalog' and self.logged_in:
            self.where, self.url = 'catalog', 'http://127.0.0.1:3000/catalog'
        elif tid == 'lang-fr':
            self.lang = 'fr'

    def wait(self, selector, state):
        if 'confirm-add-to-cart' in selector and state == 'detached' and self.modal:
            raise RuntimeError('Timeout waiting for detached')

    def wait_for_url(self, pattern, timeout=None):
        if self.where != 'catalog':
            raise RuntimeError('Timeout waiting for the catalog route')

    def title(self):
        return 'OmniPizza (fake)'

    def content(self):
        return '<html><body>fake</body></html>'

    def screenshot(self, **kw):
        self.shots += 1
        return b'\x89PNG fake'

    def evaluate(self, js, arg=None):
        from executor import sut01_web as w
        m = fx.EXP['markets'][self.market]
        lang = self.lang
        if self.where == 'login':  # the login page is English, left-to-right, and has none of the catalog texts
            if js == w.HTML_JS:
                return {'lang': 'en', 'dir': 'ltr'}
            return None if js == w.OWN_TEXT_JS else ([] if js == w.LIST_JS else {})
        if js == w.HTML_JS:
            return {'lang': lang, 'dir': 'rtl' if lang == 'ar' else 'ltr'}
        if js == w.OWN_TEXT_JS:
            labels = {'nav-catalog': 'catalog', 'nav-checkout': 'checkout', 'nav-profile': 'profile', 'logout-btn': 'logout'}
            exp = m['web_expected_after_toggle_fr'] if lang == 'fr' and self.market == 'CH' else m['web_expected_default_language']
            return exp['nav_labels'][labels[arg]]
        if js == w.LIST_JS:
            prices = m['api_catalog_no_language_header']['prices']
            text = fx.EXP['api_text_by_language'][lang]
            rows = {'pizza-name-': lambda p: text[p]['name'], 'pizza-price-': lambda p: fx.render_price(self.market, prices[p]),
                    'pizza-description-': lambda p: text[p]['description']}
            return [[f'{arg}{p}' + ('-desktop' if arg == 'pizza-name-' else ''), rows[arg](p)] for p in fx.PIDS]
        if js == w.LABELS_JS:
            exp = m['web_expected_after_toggle_fr'] if lang == 'fr' and self.market == 'CH' else m['web_expected_default_language']
            return dict(exp['checkout_labels_present']) if self.where == 'checkout' and self.cart > 0 else {}  # an empty cart shows no form
        raise AssertionError('unexpected evaluate call')


class FakeSession:
    def __init__(self, page, run):
        self.page, self.run = page, run
        self.closed = self.flushed = False

    def goto(self, url, wait_until='load'):
        return 200

    def attached(self, selector, timeout_ms=None):
        if 'label-address' in selector and (self.page.where != 'checkout' or self.page.cart == 0):
            return 'TimeoutError'
        if self.page.where == 'login' and ('screen-catalog' in selector or 'pizza-name-' in selector):
            return 'TimeoutError'
        return True

    def settle(self):
        return {'network_quiet': True, 'elapsed_s': 0.0}

    def testids(self):
        return ['screen-login']

    def flush_logs(self):
        self.flushed = True
        self.run.jsonfile('web-network-log', [])
        self.run.jsonfile('web-console-log', [])

    def close(self):
        if not self.flushed:
            self.flush_logs()
        self.closed = True


class FakeBrowser:
    def __init__(self, page_factory):
        self.page_factory = page_factory
        self.sessions = []

    def ensure(self, run):
        pass

    def session(self, run, label):
        s = FakeSession(self.page_factory(), run)
        self.sessions.append(s)
        return s

    def close(self):
        pass
