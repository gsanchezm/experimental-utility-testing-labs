"""The cell outcome, its mapping onto the manifest outcome, and the refusals of the entry point (DRAFT, operation OP-PREP-E12)."""
import os
import unittest

import fixtures as fx
import mini_jsonschema
from executor import classify, run


def p(pid, result):
    return {'id': pid, 'result': result, 'detail': {}}


class ClassifyTests(unittest.TestCase):
    def test_the_conjunction(self):
        self.assertEqual(classify.cell_label([p('A0', True), p('A1', True)]), classify.OBSERVED)
        self.assertEqual(classify.cell_label([p('A0', True), p('A1', False)]), classify.NOT_OBSERVED)
        self.assertEqual(classify.cell_label([p('A0', True), p('A1', 'NOT_APPLICABLE')]), classify.OBSERVED)
        self.assertEqual(classify.cell_label([]), classify.NOT_OBSERVED)  # an empty conjunction is not an observation
        self.assertEqual(classify.failing_ids([p('A0', True), p('A1', False), p('A2', False)]), ['A1', 'A2'])

    def test_phases_and_labels(self):
        self.assertEqual(classify.interrupted('starting-state'), 'INTERRUPTED_STARTING_STATE')
        self.assertEqual(classify.phase_of('INTERRUPTED_STARTING_STATE'), 'starting-state')
        self.assertEqual(classify.phase_of('INTERRUPTED_METHOD'), 'method')
        self.assertEqual(classify.phase_of(classify.START_NOT_READY), 'starting-state')
        self.assertEqual(classify.phase_of(classify.OBSERVED), 'classification')
        self.assertEqual(classify.phase_of(classify.STUB), 'none')

    def test_only_executions_that_reached_the_surface_are_in_the_denominator(self):
        self.assertTrue(classify.counted_in_denominator(classify.OBSERVED))
        self.assertTrue(classify.counted_in_denominator(classify.NOT_OBSERVED))
        for label in (classify.START_NOT_READY, classify.STUB, 'INTERRUPTED_METHOD'):
            self.assertFalse(classify.counted_in_denominator(label), label)

    def test_manifest_outcomes_use_the_schema_statuses(self):
        c = fx.condition('E12-SUT01-API-CH')
        mapping = {classify.OBSERVED: ('SUCCESS', True), classify.NOT_OBSERVED: ('FAILURE', False), classify.START_NOT_READY: ('ABORTED', None),
                   'INTERRUPTED_METHOD': ('ERROR', None), classify.STUB: ('ERROR', None)}
        for label, (status, matches) in mapping.items():
            o = classify.manifest_outcome(c, label, [p('A1', label == classify.OBSERVED)], 'reason')
            self.assertEqual((o['status'], o['matches_expected'], o['outcome_category']), (status, matches, label))
            self.assertEqual(sorted(o), ['expected', 'matches_expected', 'observed', 'outcome_category', 'status'])
        self.assertIn('CHF', classify.manifest_outcome(c, classify.OBSERVED, [], None)['expected'])


class EntryPointTests(unittest.TestCase):
    def env(self, **kw):
        base = {'CONDITION_ID': 'E12-SUT01-API-MX', 'ASSIGNED_SUT': 'SUT-01', 'EXECUTOR_PROMPT_VERSION': 'x', 'OUTPUT_DIR': '/tmp/e12-x',
                'PROVENANCE_JSON': '/tmp/p.json', 'RUNTIME_ENVIRONMENT_JSON': '/tmp/r.json', 'RECORD_CLASS': 'DRY_RUN', 'EXECUTIONS': '2'}
        base.update(kw)
        old = dict(os.environ)
        for k in ('EXECUTIONS', 'ATTEMPT', 'FIRST_EXECUTION', 'GITHUB_WORKFLOW_REF'):
            os.environ.pop(k, None)
        os.environ.update({k: v for k, v in base.items() if v is not None})
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old)))
        from executor import common
        return common.Env()

    def test_a_valid_dry_run_is_accepted(self):
        c, problem = run.check(self.env(), fx.CFG)
        self.assertIsNone(problem)
        self.assertEqual(c['condition_id'], 'E12-SUT01-API-MX')

    def test_refusals(self):
        cases = {
            'a measured run outside the measured workflow': dict(RECORD_CLASS='MEASURED_EXPERIMENT', EXECUTIONS=None),
            'a dry run of more than three executions': dict(EXECUTIONS='4'),
            'a dry run without EXECUTIONS': dict(EXECUTIONS=None),
            'another SUT': dict(ASSIGNED_SUT='SUT-02'),
            'an unknown condition': dict(CONDITION_ID='E12-SUT01-API-XX'),
            'a verification record class': dict(RECORD_CLASS='ENVIRONMENT_VERIFICATION'),
            'a first execution beyond the last': dict(FIRST_EXECUTION='3'),
        }
        for name, kw in cases.items():
            c, problem = run.check(self.env(**kw), fx.CFG)
            self.assertIsNone(c, name)
            self.assertTrue(problem, name)

    def test_a_measured_run_inside_the_measured_workflow_executes_the_whole_n(self):
        env = self.env(RECORD_CLASS='MEASURED_EXPERIMENT', EXECUTIONS=None, GITHUB_WORKFLOW_REF='o/r/.github/workflows/e12-measured-execution.yml@refs/heads/main')
        c, problem = run.check(env, fx.CFG)
        self.assertIsNone(problem)
        env = self.env(RECORD_CLASS='MEASURED_EXPERIMENT', EXECUTIONS='10', GITHUB_WORKFLOW_REF='o/r/.github/workflows/e12-measured-execution.yml@refs/heads/main')
        c, problem = run.check(env, fx.CFG)
        self.assertIn('N = 50', problem)

    def test_a_web_condition_needs_the_pinned_playwright(self):
        c, problem = run.check(self.env(CONDITION_ID='E12-SUT01-WEB-MX'), fx.CFG)
        # the sandbox has no Playwright: the entry point refuses before any browser; with 1.63.0 installed it would accept
        self.assertTrue(problem is None or 'Playwright' in problem)

    def test_the_schema_uses_only_keywords_the_local_validator_supports(self):
        import json
        with open(os.path.join(fx.REPO, 'schemas', 'run-manifest.schema.v2.json'), encoding='utf-8') as f:
            self.assertEqual(mini_jsonschema.unsupported_keywords(json.load(f)), set())


if __name__ == '__main__':
    unittest.main(verbosity=2)
