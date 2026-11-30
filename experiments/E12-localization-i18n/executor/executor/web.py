"""E12-localization-i18n executor: Playwright for Python helpers (the only module that imports Playwright).

DRAFT (operation OP-PREP-E12; the browser settings of the E09 and E10 executors). One headless Chromium per job; every web execution runs in
its own fresh browser context (no cache, no storage, no cookies; viewport 1280 x 800, locale en-US, time zone UTC: E12-D-13), so that no
execution can warm another and no browser default can explain a locale outcome. No instrumentation script is injected into the pages: the
helpers only read the page. No implicit retry beyond Playwright's own actionability waits, each with an explicit timeout. A wait is on
structure (an element attached, the network quiet), never on an expected value.
"""
import importlib.metadata
import time

from . import common, config


class Browser:
    def __init__(self, job):
        from playwright.sync_api import sync_playwright
        self.job = job
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(headless=True)
        job.tools['web_runner'] = {'tool': 'Playwright for Python', 'version': importlib.metadata.version('playwright')}
        job.tools['browser'] = {'tool': 'Chromium', 'version': self.browser.version}

    def alive(self):
        try:
            return self.browser.is_connected()
        except Exception:  # noqa: BLE001 - a dead driver answers with an exception
            return False

    def ensure(self, run):
        """A browser that is gone at the start of an execution is replaced and the event is noted (a tooling event)."""
        if not self.alive():
            self.browser = self._pw.chromium.launch(headless=True)
            self.job.tools['browser'] = {'tool': 'Chromium', 'version': self.browser.version}
            run.notes.append('tooling: the browser was gone at the start of the execution; a new browser was launched')
        run.log('browser', version=self.browser.version, viewport=config.VIEWPORT, locale=config.BROWSER_LOCALE, timezone=config.TIMEZONE)

    def session(self, run, label):
        return Session(self, run, label)

    def close(self):
        for closer in (self.browser.close, self._pw.stop):
            try:
                closer()
            except Exception:  # noqa: BLE001 - closing is best effort; the bundles are already written
                pass


class Session:
    """One web execution: a fresh context, the network and console logs of that execution."""

    def __init__(self, b, run, label):
        self.b, self.run, self.label = b, run, label
        self.net, self.console = [], []
        self.inflight = {}
        self.last_event = time.monotonic()
        self.flushed = False
        self.context = b.browser.new_context(viewport=config.VIEWPORT, locale=config.BROWSER_LOCALE, timezone_id=config.TIMEZONE)
        self.context.set_default_timeout(config.ACTION_TIMEOUT_MS)
        self.context.set_default_navigation_timeout(config.NAV_TIMEOUT_MS)
        self.page = self.context.new_page()
        self.page.on('request', self._on_request)
        self.page.on('response', self._on_response)
        self.page.on('requestfinished', self._on_done)
        self.page.on('requestfailed', self._on_failed)
        self.page.on('console', lambda m: self.console.append({'t': common.stamp(), 'type': m.type, 'text': m.text}))

    def _on_request(self, q):
        self.inflight[q] = True
        self.last_event = time.monotonic()

    def _on_done(self, q):
        self.inflight.pop(q, None)
        self.last_event = time.monotonic()

    def _on_failed(self, q):
        self.inflight.pop(q, None)
        self.last_event = time.monotonic()
        self.net.append({'t': common.stamp(), 'method': q.method, 'url': q.url, 'status': None, 'resource_type': q.resource_type, 'failure': q.failure})

    def _on_response(self, r):
        self.last_event = time.monotonic()
        self.net.append({'t': common.stamp(), 'method': r.request.method, 'url': r.url, 'status': r.status, 'resource_type': r.request.resource_type})

    def goto(self, url, wait_until='load'):
        r = self.page.goto(url, wait_until=wait_until)
        return r.status if r else None

    def settle(self):
        """Bounded network-quiet wait before a read (evidence, not a judgment): no request in flight and no event for QUIET_MS."""
        t0 = time.monotonic()
        try:
            while True:
                now = time.monotonic()
                if not self.inflight and now - max(self.last_event, t0) >= config.QUIET_MS / 1000:
                    return {'network_quiet': True, 'elapsed_s': round(now - t0, 3)}
                if now - t0 >= config.SETTLE_TIMEOUT_MS / 1000:
                    return {'network_quiet': False, 'elapsed_s': round(now - t0, 3), 'in_flight': len(self.inflight)}
                self.page.wait_for_timeout(50)
        except Exception as e:  # noqa: BLE001 - recorded; the read still happens once
            return {'network_quiet': False, 'elapsed_s': round(time.monotonic() - t0, 3), 'note': e.__class__.__name__}

    def attached(self, selector, timeout_ms=None):
        """Wait until an element is attached (structure, not content). Returns True or the exception class name."""
        try:
            self.page.locator(selector).first.wait_for(state='attached', timeout=timeout_ms or config.ACTION_TIMEOUT_MS)
            return True
        except Exception as e:  # noqa: BLE001 - a missing element is an observation
            return e.__class__.__name__

    def testids(self):
        """Every data-testid in the document (the evidence that explains a missing locator)."""
        return self.page.evaluate("() => Array.from(document.querySelectorAll('[data-testid]')).map(e => e.getAttribute('data-testid'))")

    def flush_logs(self):
        self.flushed = True
        self.run.jsonfile(f'{self.label}-network-log', self.net)
        self.run.jsonfile(f'{self.label}-console-log', self.console)

    def close(self):
        if not self.flushed:  # an execution that stopped on an exception still leaves its logs
            try:
                self.flush_logs()
            except Exception:  # noqa: BLE001 - evidence only
                pass
        try:
            self.context.close()
        except Exception:  # noqa: BLE001 - best effort
            pass
