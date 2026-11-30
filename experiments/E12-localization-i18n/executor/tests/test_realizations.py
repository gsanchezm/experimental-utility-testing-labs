"""End-to-end tests of the E12 attempt loop with the two realizations against fakes (DRAFT, operation OP-PREP-E12).

The api realization runs against a fake SUT-01 api over real HTTP on 127.0.0.1; the web realization runs against a fake page that models the
pinned client. Both fakes derive their answers from the expected-outcomes file. What is tested is the executor: the order and the headers of the
requests, the START / OBSERVED / NOT_OBSERVED / INTERRUPTED / STUB outcomes, the bundles and the run manifests (against schema v2), and that no
secret reaches a kept file. The SUT itself is read only in a DRY_RUN on GitHub Actions.
"""
import json
import os
import unittest

import fixtures as fx
import harness as h
import mini_jsonschema
from executor import attempt, classify, sut01_api, sut01_web

with open(os.path.join(fx.REPO, 'schemas', 'run-manifest.schema.v2.json'), encoding='utf-8') as _f:
    SCHEMA = json.load(_f)


def run_api(condition_id, mode='correct', executions=1, patch=None):
    with h.FakeApi(mode) as api:
        job, tmp = h.make_job(condition_id, executions=executions, api_port=api.port)
        real = sut01_api.ApiRealization(job)
        if patch:
            patch(real)
        results = attempt.run_job(job, real)
    return job, real, results, api


class WebFixture(sut01_web.WebRealization):
    factory = None

    def open(self):
        self.job.tools['api_client'] = {'tool': 'python3 urllib.request', 'version': '3.12.0'}
        self.b = h.FakeBrowser(type(self).factory)


def run_web(condition_id, page_factory, executions=1, fake_session=None):
    cls = type('W', (WebFixture,), {'factory': staticmethod(page_factory)})
    with h.FakeApi('correct') as api:
        job, tmp = h.make_job(condition_id, executions=executions, api_port=api.port)
        real = cls(job)
        if fake_session:
            real.open = lambda: setattr(real, 'b', h.FakeBrowser(page_factory)) or setattr(real.b, 'session', lambda run, label: fake_session(page_factory(), run))
        results = attempt.run_job(job, real)
    return job, real, results


def attempt_record(job, index):
    with open(os.path.join(job.env.output_dir, 'executions', job.env.run_id(index), 'attempt-record.json'), encoding='utf-8') as f:
        return json.load(f)


class ApiRealizationTests(unittest.TestCase):
    def test_every_api_condition_is_observed_against_a_correct_api(self):
        for c in fx.conditions('api'):
            job, real, results, api = run_api(c['condition_id'])
            self.assertEqual([r['category'] for r in results], [classify.OBSERVED], c['condition_id'])
            m = h.read_manifest(job, 1)
            self.assertEqual(mini_jsonschema.validate(m, SCHEMA), [], c['condition_id'])
            self.assertEqual((m['platform'], m['modality'], m['sut_id']), ('api', 'Localization / i18n', 'SUT-01'))
            self.assertEqual((m['outcome']['status'], m['outcome']['matches_expected'], m['outcome']['outcome_category']), ('SUCCESS', True, 'OBSERVED'))
            self.assertEqual(m['behavior_class'], 'deterministic')
            self.assertEqual(m['prompt_version'], 'TEST-FIXTURE-PROMPT-v1')
            self.assertEqual(sorted(m['toolchain']), ['api_client', 'executor_runtime', 'scripting_runtime'])  # no browser entries for an api cell

    def test_requests_are_made_in_the_fixed_order_with_the_independent_variable_in_the_headers(self):
        job, real, results, api = run_api('E12-SUT01-API-CH')
        gets = [(m, p, hd) for m, p, hd in api.requests if m == 'GET']
        self.assertEqual([p for _m, p, _h in gets], ['/health', '/api/countries', '/api/pizzas', '/api/pizzas', '/api/pizzas'])
        a1, a2, a3 = gets[2][2], gets[3][2], gets[4][2]
        self.assertNotIn('X-Language', a1)
        self.assertEqual((a2['X-Language'], a3['X-Language']), ('de', 'fr'))
        self.assertTrue(all(x['X-Country-Code'] == 'CH' for x in (a1, a2, a3)))
        self.assertNotIn('X-Country-Code', gets[1][2])  # the country list is read with no market header and no token
        self.assertNotIn('Authorization', gets[1][2])
        # the request headers actually sent are evidence of the request
        ev = os.path.join(job.env.output_dir, 'executions', job.env.run_id(1), 'evidence')
        names = sorted(os.listdir(ev))
        a1_file = [n for n in names if 'A1-pizzas-no-language-header' in n][0]
        with open(os.path.join(ev, a1_file), encoding='utf-8') as f:
            sent = json.load(f)['request']['headers_sent']
        self.assertNotIn('X-Language', sent)
        self.assertEqual(sent['X-Country-Code'], 'CH')

    def test_the_token_and_the_password_never_reach_a_kept_file(self):
        job, real, results, api = run_api('E12-SUT01-API-MX')
        text = h.bundle_text(job)
        self.assertNotIn(h.FAKE_TOKEN, text)
        self.assertNotIn('pizza123', text)
        self.assertIn('<redacted-token', text)

    def test_an_api_that_ignores_the_language_header_is_not_observed_with_the_failing_predicates_named(self):
        job, real, results, api = run_api('E12-SUT01-API-CH', mode='english_only')
        self.assertEqual(results[0]['category'], classify.NOT_OBSERVED)
        rec = attempt_record(job, 1)
        self.assertEqual(rec['failing_predicates'], ['A2', 'A3'])
        m = h.read_manifest(job, 1)
        self.assertEqual((m['outcome']['status'], m['outcome']['matches_expected']), ('FAILURE', False))
        self.assertIn('failing: A2, A3', m['outcome']['observed'])
        self.assertEqual(mini_jsonschema.validate(m, SCHEMA), [])

    def test_a_japanese_cell_that_gets_english_without_a_header_is_still_observed(self):
        # A1 pre-registers English (E12-D-17): the E01 sentence about Japanese without a header is not the expectation
        job, real, results, api = run_api('E12-SUT01-API-JP')
        self.assertEqual(results[0]['category'], classify.OBSERVED)
        a1 = [p for p in attempt_record(job, 1)['predicates'] if p['id'] == 'A1'][0]
        self.assertEqual(a1['detail']['language'], 'en')

    def test_wrong_prices_are_not_observed(self):
        job, real, results, api = run_api('E12-SUT01-API-US', mode='broken_prices')
        self.assertEqual(results[0]['category'], classify.NOT_OBSERVED)
        self.assertEqual(attempt_record(job, 1)['failing_predicates'], ['A1', 'A2'])

    def test_a_health_failure_is_start_surface_not_ready_and_outside_the_denominator(self):
        job, real, results, api = run_api('E12-SUT01-API-MX', mode='health_down', executions=2)
        self.assertEqual([r['category'] for r in results], [classify.START_NOT_READY] * 2)
        m = h.read_manifest(job, 1)
        self.assertEqual((m['outcome']['status'], m['outcome']['matches_expected'], m['outcome']['outcome_category']), ('ABORTED', None, 'START_SURFACE_NOT_READY'))
        self.assertEqual(mini_jsonschema.validate(m, SCHEMA), [])
        summary = json.load(open(os.path.join(job.env.output_dir, 'condition-summary.json'), encoding='utf-8'))
        self.assertEqual((summary['executions_run'], summary['reached_the_surface']), (2, 0))
        self.assertFalse(classify.counted_in_denominator(classify.START_NOT_READY))

    def test_a_login_without_a_token_is_start_surface_not_ready(self):
        job, real, results, api = run_api('E12-SUT01-API-MX', mode='no_token')
        self.assertEqual(results[0]['category'], classify.START_NOT_READY)

    def test_an_exception_of_the_harness_is_an_interruption_of_its_phase_with_a_manifest(self):
        def boom(real):
            def method(run, rec):
                raise RuntimeError('fixture fault')
            real.method = method
        job, real, results, api = run_api('E12-SUT01-API-MX', patch=boom)
        self.assertEqual(results[0]['category'], 'INTERRUPTED_METHOD')
        m = h.read_manifest(job, 1)
        self.assertEqual((m['outcome']['status'], m['outcome']['matches_expected']), ('ERROR', None))
        self.assertEqual(mini_jsonschema.validate(m, SCHEMA), [])
        self.assertIn('fixture fault', attempt_record(job, 1)['reason'])

    def test_a_bundle_that_cannot_be_written_leaves_a_stub_that_stays_in_the_counts(self):
        real_write = attempt._write_bundle
        calls = {'n': 0}

        def flaky(job, real, run, label, predicates, reason):
            calls['n'] += 1
            if calls['n'] == 1:
                raise OSError('disk fixture failure')
            return real_write(job, real, run, label, predicates, reason)
        attempt._write_bundle = flaky
        try:
            job, real, results, api = run_api('E12-SUT01-API-US', executions=2)
        finally:
            attempt._write_bundle = real_write
        self.assertEqual([r['category'] for r in results], [classify.STUB, classify.OBSERVED])
        m = h.read_manifest(job, 1)
        self.assertEqual((m['outcome']['status'], m['outcome']['outcome_category']), ('ERROR', 'STUB_NO_BUNDLE'))

    def test_executions_are_numbered_and_bundles_are_per_execution(self):
        job, real, results, api = run_api('E12-SUT01-API-US', executions=3)
        self.assertEqual([r['run_id'] for r in results], [f'E12-SUT01-API-US__DR000{i}__A1' for i in (1, 2, 3)])
        for i in (1, 2, 3):
            self.assertEqual(h.read_manifest(job, i)['run_id'], job.env.run_id(i))
            paths = [a['path'] for a in h.read_manifest(job, i)['artifacts']]
            self.assertTrue(all(p.startswith(f'raw-data/E12-localization-i18n/SUT-01/{job.env.run_id(i)}/') for p in paths))
            self.assertTrue(paths[-1].endswith('run-manifest.json'))


class WebRealizationTests(unittest.TestCase):
    def test_every_web_condition_is_observed_against_a_correct_page(self):
        for c in fx.conditions('web'):
            job, real, results = run_web(c['condition_id'], lambda c=c: h.FakePage(c['market']))
            self.assertEqual([r['category'] for r in results], [classify.OBSERVED], (c['condition_id'], attempt_record(job, 1)['failing_predicates']))
            m = h.read_manifest(job, 1)
            self.assertEqual(mini_jsonschema.validate(m, SCHEMA), [], c['condition_id'])
            self.assertEqual((m['platform'], m['modality']), ('web', 'Localization / i18n'))

    def test_the_real_market_button_is_used_and_the_checkout_is_reached_without_placing_an_order(self):
        pages = []

        def factory():
            pages.append(h.FakePage('JP'))
            return pages[-1]
        run_web('E12-SUT01-WEB-JP', factory)
        clicks = pages[0].clicks
        self.assertEqual(clicks[:2], ['market-JP', 'login-button-desktop'])
        self.assertEqual(clicks[2:], ['add-to-cart-p01-desktop', 'confirm-add-to-cart', 'nav-checkout'])
        self.assertNotIn('place-order-btn-desktop', clicks)
        self.assertEqual(pages[0].shots, 1)

    def test_ch_toggles_to_french_and_comes_back_to_the_catalog(self):
        pages = []

        def factory():
            pages.append(h.FakePage('CH'))
            return pages[-1]
        job, real, results = run_web('E12-SUT01-WEB-CH', factory)
        self.assertEqual(pages[0].clicks[-2:], ['lang-fr', 'nav-catalog'])
        self.assertEqual(results[0]['category'], classify.OBSERVED)
        self.assertEqual(pages[0].shots, 2)

    def test_a_toggle_that_does_not_switch_the_language_fails_p_toggle_only(self):
        class NoToggle(h.FakePage):
            def click(self, tid):
                if tid == 'lang-fr':
                    self.clicks.append(tid)
                    return
                super().click(tid)
        job, real, results = run_web('E12-SUT01-WEB-CH', lambda: NoToggle('CH'))
        self.assertEqual(results[0]['category'], classify.NOT_OBSERVED)
        self.assertEqual(attempt_record(job, 1)['failing_predicates'], ['P-TOGGLE'])

    def test_a_missing_locator_fails_its_predicate_and_the_later_reads_still_run(self):
        job, real, results = run_web('E12-SUT01-WEB-MX', lambda: h.FakePage('MX', broken={'confirm-add-to-cart'}))
        self.assertEqual(results[0]['category'], classify.NOT_OBSERVED)
        rec = attempt_record(job, 1)
        self.assertEqual(rec['failing_predicates'], ['P-CHECKOUT'])  # the catalog predicates were read before the failure and still hold
        ev_dir = os.path.join(job.env.output_dir, 'executions', job.env.run_id(1), 'evidence')
        with open(os.path.join(ev_dir, [n for n in os.listdir(ev_dir) if n.endswith('web-facts.json')][0]), encoding='utf-8') as f:
            facts = json.load(f)
        self.assertEqual(facts['steps']['add-item'], 'failed')
        self.assertEqual(facts['steps']['checkout'], 'failed')
        self.assertTrue(any('add-item' in e for e in facts['errors']))
        evidence = os.listdir(os.path.join(job.env.output_dir, 'executions', job.env.run_id(1), 'evidence'))
        self.assertTrue(any(n.endswith('add-item-testids.json') for n in evidence), evidence)  # every data-testid of the page
        self.assertTrue(any(n.endswith('add-item-dom.html') for n in evidence), evidence)
        self.assertTrue(any(n.endswith('add-item-screenshot.png') for n in evidence), evidence)

    def test_a_login_screen_that_is_not_there_is_start_surface_not_ready(self):
        class NoLogin(h.FakeSession):
            def attached(self, selector, timeout_ms=None):
                return 'TimeoutError' if 'screen-login' in selector else super().attached(selector, timeout_ms)
        job, real, results = run_web('E12-SUT01-WEB-US', lambda: h.FakePage('US'), fake_session=NoLogin)
        self.assertEqual(results[0]['category'], classify.START_NOT_READY)

    def test_a_failed_login_leaves_the_catalog_predicates_false_except_the_direction_of_the_english_login_page(self):
        job, real, results = run_web('E12-SUT01-WEB-MX', lambda: h.FakePage('MX', broken={'login-button-desktop'}))
        self.assertEqual(results[0]['category'], classify.NOT_OBSERVED)  # the surface was reached: this is not an exclusion
        self.assertEqual(attempt_record(job, 1)['failing_predicates'], ['P-LANG', 'P-NAV', 'P-NAMES', 'P-PRICE', 'P-CHECKOUT'])

    def test_the_password_never_reaches_a_kept_file(self):
        job, real, results = run_web('E12-SUT01-WEB-US', lambda: h.FakePage('US'))
        self.assertNotIn('pizza123', h.bundle_text(job))

    def test_testid_suffix_parsing_accepts_desktop_and_responsive_and_ignores_others(self):
        class P:
            def evaluate(self, js, arg=None):
                return [['pizza-name-p01-desktop', 'A'], ['pizza-name-p02-responsive', 'B'], ['pizza-name-p03', 'C'], ['pizza-name-px', 'D'], ['pizza-name-p04-other', 'E']]
        facts = {}
        sut01_web.WebRealization._read_catalog_texts(P(), facts)
        self.assertEqual(facts['item_names'], {'p01': 'A', 'p02': 'B', 'p03': 'C'})
        self.assertEqual(facts['testid_suffixes']['item_names'], ['', '-desktop', '-responsive'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
