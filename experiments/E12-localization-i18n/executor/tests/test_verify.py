"""The environment verification entry point executor.verify against the fake api and the fake page (DRAFT, operation OP-PREP-E12).

The verification workflow runs executor.verify first in every job, with its own record class (ENVIRONMENT_VERIFICATION) and its own instance
file, before the DRY_RUN executions. These tests exercise its plumbing offline: the checks it records, its exit status, and its refusals. The
browser is the fake of the harness (no Chromium), so what is checked here is the logic, not the rendering."""
import contextlib
import io
import json
import os
import unittest
from unittest import mock

import harness as h
from executor import verify


def run_verify(mode='correct', record_class='ENVIRONMENT_VERIFICATION', market='MX', login_screen=True):
    with h.FakeApi(mode) as api:
        job, tmp = h.make_job(f'E12-SUT01-WEB-{market}', record_class=record_class, api_port=api.port)

        class Page(h.FakePage):
            pass

        class Session(h.FakeSession):
            def attached(self, selector, timeout_ms=None):
                if not login_screen and 'screen-login' in selector:
                    return 'TimeoutError'
                return True

        class Browser(h.FakeBrowser):
            def session(self, run, label):
                return Session(self.page_factory(), run)

        out = io.StringIO()
        with mock.patch.object(verify.web, 'Browser', lambda j: Browser(lambda: Page(market))), contextlib.redirect_stdout(out):
            rc = verify.main()
        path = os.path.join(job.env.output_dir, 'verification.json')
        record = None
        if os.path.isfile(path):
            with open(path, encoding='utf-8') as f:
                record = json.load(f)
        return rc, record, job, api


class VerifyTests(unittest.TestCase):
    def test_a_correct_instance_verifies_with_every_check_passing_and_exits_zero(self):
        rc, record, job, api = run_verify()
        self.assertEqual(rc, 0, record)
        self.assertIs(record['verified'], True)
        self.assertEqual(record['record_class'], 'ENVIRONMENT_VERIFICATION')
        self.assertEqual([c['result'] for c in record['checks']], ['PASS'] * len(record['checks']))
        names = [c['check'] for c in record['checks']]
        for needle in ('conditions file and expected-outcomes file load and agree', 'instance interface and record class', 'api health endpoint answers 200',
                       'GET /api/countries (no token) lists the five markets', 'login of the documented account standard_user',
                       'GET /api/pizzas with token and market header returns 12 items', 'Chromium starts',
                       'web root loads and shows the login screen with the five market buttons'):
            self.assertTrue(any(n.startswith(needle) for n in names), needle)
        self.assertEqual(len(record['checks']), 8)

    def test_it_writes_no_run_manifest_and_no_execution_bundle(self):
        rc, record, job, api = run_verify()
        out = job.env.output_dir
        manifests = [os.path.join(r, f) for r, _d, fs in os.walk(out) for f in fs if f == 'run-manifest.json']
        self.assertEqual(manifests, [])

    def test_the_token_and_the_password_never_reach_the_record(self):
        rc, record, job, api = run_verify()
        text = json.dumps(record)
        self.assertNotIn(h.FAKE_TOKEN, text)
        self.assertNotIn('pizza123', text)

    def test_an_api_whose_health_is_down_does_not_verify_and_exits_one(self):
        rc, record, job, api = run_verify(mode='health_down')
        self.assertEqual(rc, 1)
        self.assertIs(record['verified'], False)
        self.assertIn('FAIL', [c['result'] for c in record['checks']])

    def test_a_login_without_a_token_does_not_verify(self):
        rc, record, job, api = run_verify(mode='no_token')
        self.assertEqual(rc, 1)
        self.assertIs(record['verified'], False)
        self.assertEqual([c['result'] for c in record['checks'] if c['check'].startswith('login of the documented account')], ['FAIL'])

    def test_a_missing_login_screen_does_not_verify(self):
        rc, record, job, api = run_verify(login_screen=False)
        self.assertEqual(rc, 1)
        self.assertIs(record['verified'], False)
        self.assertEqual([c['result'] for c in record['checks'] if c['check'].startswith('web root loads')], ['FAIL'])

    def test_any_other_record_class_is_refused_with_status_two_and_no_record(self):
        for record_class in ('DRY_RUN', 'MEASURED_EXPERIMENT'):
            rc, record, job, api = run_verify(record_class=record_class)
            self.assertEqual(rc, 2, record_class)
            self.assertIsNone(record, record_class)


if __name__ == '__main__':
    unittest.main(verbosity=2)
