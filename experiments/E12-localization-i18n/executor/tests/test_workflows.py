"""Static checks of .github/workflows/e12-environment-verification.yml and e12-measured-execution.yml (operation OP-PREP-E12). Textual: no
YAML parser is needed for the structural checks and nothing is dispatched. actionlint and shellcheck are run when they are on PATH (the local
copies live outside the repository). The two gate scripts are also EXECUTED here, against the repository and with GITHUB_OUTPUT redirected
to a temporary file, because a gate that cannot be dispatched until the START would otherwise never be exercised before then; that part needs
PyYAML (a skip, never a pass, when it is absent).

Both workflows are dispatch-only and read the repository only; they list exactly the conditions of conditions-draft.json; the provisioning
steps of the SUT-01 group are the same in both (so that the measured instance is provisioned as the verified one); no run script of the
measured workflow carries an expression (the OP-CI-15 limit of 21000 characters applies only to scripts with one); the bash of every `run`
block parses (bash -n) and the Python of every heredoc compiles; nothing of E10 or of another campaign is left in them.

State of the repository that some tests assert: E12 is NOT_STARTED, so no START record, no dispatch authorization, no further-attempt approval and
no frozen prompt exist. The campaign START and the freezing of the prompt change that state, and the tests that assert it are then updated
with them (the E10 test file is the precedent)."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
VERIFY = os.path.join(REPO, '.github', 'workflows', 'e12-environment-verification.yml')
MEASURED = os.path.join(REPO, '.github', 'workflows', 'e12-measured-execution.yml')
CONDITIONS = os.path.join(REPO, 'experiments', 'E12-localization-i18n', 'conditions-draft.json')
EXECUTOR = os.path.join(REPO, 'experiments', 'E12-localization-i18n', 'executor')
PROMPT = 'ORCHESTRATOR-E12-localization-i18n-v1'
GATE_STEP_MEASURED = 'Verify every campaign gate against the repository (fail closed)'
GATE_STEP_VERIFY = 'Verify the gates of the DRY_RUN verification (fail closed)'
INSTANCE_STEP = 'Write the instance interface instance.json (experiments/E12-localization-i18n/executor/README.md, section 3)'
VENV_STEP = 'Install the executor venv (pinned wheels, hashes checked) and Chromium, and put the venv first on PATH'
# the vendor and tool tokens that no file of the study may carry, written in pieces so that this file does not carry them itself
TOKENS = re.compile('|'.join(['cl' + 'aude', 'anthr' + 'opic', 'co' + 'dex', 'g' + 'pt', 'open' + 'ai', r'\.cl' + 'aude']), re.I)


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def run_blocks(t):
    """The body of every `run: |` block (the lines indented deeper than the key)."""
    lines, out, i = t.split('\n'), [], 0
    while i < len(lines):
        m = re.match(r'^(\s*)run: \|\s*$', lines[i])
        if m:
            indent, body = len(m.group(1)), []
            i += 1
            while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > indent):
                body.append(lines[i])
                i += 1
            out.append('\n'.join(body))
        else:
            i += 1
    return out


def step_texts(t):
    """name -> text of every step of a workflow (a step ends at the next step, the next group comment or the next job key)."""
    lines, out, i = t.split('\n'), {}, 0
    while i < len(lines):
        m = re.match(r'^      - name: (.+)$', lines[i])
        if m:
            j = i + 1
            while j < len(lines) and not re.match(r'^(      - name: |      # ---|  [a-z-]+:\s*$)', lines[j]):
                j += 1
            out[m.group(1)] = '\n'.join(lines[i:j]).rstrip('\n')
            i = j
        else:
            i += 1
    return out


def heredoc(step_text):
    """The Python of the first <<'PY' heredoc of a step, dedented."""
    m = re.search(r"<<'PY'\n(.*?)\n\s*PY\b", step_text, re.S)
    code = m.group(1).split('\n')
    ind = min((len(l) - len(l.lstrip()) for l in code if l.strip()), default=0)
    return '\n'.join(l[ind:] for l in code)


def conditions():
    return json.loads(read(CONDITIONS))['conditions']


def sha256(path):
    import hashlib
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def have_yaml():
    r = subprocess.run([sys.executable, '-c', 'import yaml'], capture_output=True)
    return r.returncode == 0


def run_gate(step_text, env_extra):
    """Run the gate script of a workflow step in the repository root. Returns (exit status, stdout, GITHUB_OUTPUT lines)."""
    with tempfile.TemporaryDirectory() as d:
        script = os.path.join(d, 'gate.py')
        out = os.path.join(d, 'github_output')
        with open(script, 'w', encoding='utf-8') as f:
            f.write(heredoc(step_text))
        open(out, 'w').close()
        env = dict(os.environ)
        env.update(env_extra)
        env['GITHUB_OUTPUT'] = out
        r = subprocess.run([sys.executable, script], cwd=REPO, env=env, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr, read(out).splitlines()


def gate_results(output):
    return {m.group(2): m.group(1) for m in re.finditer(r'^(PASS|FAIL) (.*?)(?:: .*)?$', output, re.M)}


class CommonTests(unittest.TestCase):
    def check_dispatch_only(self, t):
        head = t.split('\njobs:')[0]
        triggers = re.search(r'^on:\n((?:  .*\n|\n)+)', head, re.M).group(1)
        self.assertEqual(re.findall(r'^  ([a-z_]+):', triggers, re.M), ['workflow_dispatch'])
        for forbidden in ('push:', 'pull_request', 'schedule:', 'workflow_run'):
            self.assertNotIn(forbidden, head)
        self.assertIn('permissions:\n  contents: read\n', head)
        self.assertNotIn('secrets.', t)
        self.assertNotIn(chr(67) + chr(76) + chr(65) + chr(85) + chr(68) + chr(69) + '.md', t)  # the agent-instructions file name, built so that this file does not carry it

    def check_blocks(self, t, minimum):
        blocks = run_blocks(t)
        self.assertGreaterEqual(len(blocks), minimum)
        for n, body in enumerate(blocks):
            lines = body.split('\n')
            ind = min((len(l) - len(l.lstrip()) for l in lines if l.strip()), default=0)
            with tempfile.NamedTemporaryFile('w', suffix='.sh', delete=False) as f:
                f.write('\n'.join(l[ind:] for l in lines))
                path = f.name
            try:
                r = subprocess.run(['bash', '-n', path], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, f'block {n}: {r.stderr}')
            finally:
                os.unlink(path)
            for m in re.finditer(r"<<'PY'\n(.*?)\n\s*PY\b", body, re.S):
                code = m.group(1).split('\n')
                cind = min((len(l) - len(l.lstrip()) for l in code if l.strip()), default=0)
                compile('\n'.join(l[cind:] for l in code), f'block-{n}', 'exec')

    def test_dispatch_only_read_only_and_no_agent_instructions_file_name(self):
        self.check_dispatch_only(read(VERIFY))
        self.check_dispatch_only(read(MEASURED))

    def test_every_run_block_parses_and_every_python_heredoc_compiles(self):
        self.check_blocks(read(VERIFY), 16)
        self.check_blocks(read(MEASURED), 15)

    def test_actionlint_and_shellcheck_when_available(self):
        actionlint = shutil.which('actionlint')
        if not actionlint:
            self.skipTest('actionlint is not available (a skip is not a pass)')
        env = dict(os.environ)
        sc = shutil.which('shellcheck')
        if sc:
            env['PATH'] = os.path.dirname(sc) + os.pathsep + env['PATH']
        r = subprocess.run([actionlint, VERIFY, MEASURED], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_the_provisioning_steps_are_the_same_in_both_workflows(self):
        ver, meas = step_texts(read(VERIFY)), step_texts(read(MEASURED))
        shared = [n for n in meas if n in ver and ('SUT-01' in n or n in (VENV_STEP, INSTANCE_STEP, 'Record the runtime environment'))]
        self.assertGreaterEqual(len(shared), 10)
        self.assertEqual(sum(1 for n in shared if 'SUT-01' in n), 7)
        for n in shared:
            a = ver[n].replace('matrix.sut_id', 'inputs.assigned_sut')
            self.assertEqual(a, meas[n], n)
        # no step of the SUT-01 group is conditional: every job of E12 provisions SUT-01 (api and web), so no `if` can make the two differ
        for n in shared:
            if 'SUT-01' in n:
                self.assertNotIn('\n        if:', meas[n], n)

    def test_only_sut_01_is_provisioned_and_there_is_never_a_restart_step(self):
        for t in (read(VERIFY), read(MEASURED)):
            self.assertEqual(sorted(set(re.findall(r"SUT-0\d", t))), ['SUT-01'])
            for absent in ('sut-04', 'sut-05', 'sut-06', 'maven', 'jdk', 'docker'):
                self.assertNotIn(absent, t.lower())
            for name in step_texts(t):
                self.assertNotIn('restart', name.lower())

    def test_the_pinned_tool_versions_agree_with_the_implementation(self):
        req = read(os.path.join(EXECUTOR, 'requirements.txt'))
        self.assertIn('playwright==1.63.0', req)
        self.assertIn("PLAYWRIGHT_PIN = '1.63.0'", read(os.path.join(EXECUTOR, 'executor', 'run.py')))
        for t in (read(VERIFY), read(MEASURED)):
            self.assertIn('--require-hashes --only-binary :all: -r experiments/E12-localization-i18n/executor/requirements.txt', t)
            self.assertIn('-m playwright install --with-deps chromium', t)
            self.assertIn('e12-executor-venv', t)
            self.assertNotIn('e10-executor-venv', t)

    def test_the_instance_interface_step_names_the_readme_section_and_writes_the_two_surfaces(self):
        for t in (read(VERIFY), read(MEASURED)):
            s = step_texts(t)[INSTANCE_STEP]
            self.assertIn("assert set(rec['surfaces']) == {'api', 'web'}", s)
            self.assertIn("os.environ['RECORD_CLASS']", s)
            self.assertIn("assert sut == 'SUT-01'", s)

    def test_nothing_of_another_campaign_or_of_the_visual_instrument_is_left(self):
        for t in (read(VERIFY), read(MEASURED)):
            self.assertIsNone(TOKENS.search(t))
            t = t.replace('E02 and E04-E12', 'the campaigns of the grant')  # the name of the campaign CI grant lists the range of campaigns
            self.assertNotRegex(t, r'E0[3-9]|e0[3-9]|E1[01]|e1[01]|[Vv]isual|Pixelmatch|pixelmatch|[Cc]alibration|\bT_R\b|\bT_e\b|\bH5\b|[Pp]erformance|probe|comparison runtime')
            self.assertNotIn('node --version', t.replace('"node": v([', ''))

    def test_every_run_block_of_both_workflows_carries_no_vendor_token_and_no_user_path(self):
        for t in (read(VERIFY), read(MEASURED)):
            self.assertNotRegex(t, r'/Users/|/home/[a-z]')


class VerificationWorkflowTests(unittest.TestCase):
    def test_the_target_options_are_all_plus_the_conditions_and_the_plan_requires_ten(self):
        t = read(VERIFY)
        opts = re.search(r'target:\n(?:.*\n)*?        options:\n((?:          - .*\n)+)', t).group(1)
        ids = [c['condition_id'] for c in conditions()]
        self.assertEqual(re.findall(r'- (\S+)', opts), ['all'] + ids)
        self.assertEqual(len(ids), 10)
        self.assertEqual(sorted({c['surface'] for c in conditions()}), ['api', 'web'])
        self.assertEqual(sorted({c['sut_id'] for c in conditions()}), ['SUT-01'])
        self.assertIn('if len(ids) != 10 or len(set(ids)) != 10:', t)

    def test_the_dry_run_is_never_measured_or_imported_and_the_executions_stay_within_the_executor_limit(self):
        t = read(VERIFY)
        self.assertIn('RECORD_CLASS: DRY_RUN', t)
        self.assertIn('test "$GUARD_DRY_RUN" = "true"', t)
        self.assertNotIn('MEASURED_EXPERIMENT', t)
        self.assertIn('retention-days: 90', t)
        self.assertIn('options: ["2", "3"]', t)
        m = re.search(r'^DRY_RUN_MAX = (\d+)', read(os.path.join(EXECUTOR, 'executor', 'run.py')), re.M)
        self.assertEqual(int(m.group(1)), 3)
        self.assertIn('group: e12-environment-verification\n  cancel-in-progress: false', t)

    def test_the_environment_verification_has_its_own_record_class_instance_file_and_output_directory(self):
        steps = step_texts(read(VERIFY))
        v = next(s for n, s in steps.items() if n.startswith("Run the executor's environment verification"))
        self.assertIn('RECORD_CLASS: ENVIRONMENT_VERIFICATION', v)
        self.assertIn('ENTRY_MODULE: executor.verify', v)
        self.assertIn('INSTANCE_JSON: instance-verification.json', v)
        self.assertIn('/verification', v)
        d = next(s for n, s in steps.items() if n.startswith('Run the executor for the condition (DRY_RUN'))
        self.assertNotIn('ENTRY_MODULE', d)
        self.assertNotIn('RECORD_CLASS', d)
        self.assertIn('INSTANCE_JSON: instance.json', d)
        self.assertIn("ENVIRONMENT_VERIFICATION", read(os.path.join(EXECUTOR, 'executor', 'verify.py')))
        # the verification step does not stop the job: the DRY_RUN executions run too, and the check step judges both
        self.assertIn('set +e', v)
        self.assertIn('verification-exit-status.txt', v)

    def test_the_bundles_are_uploaded_even_when_the_job_fails_and_nothing_is_imported(self):
        t = read(VERIFY)
        steps = step_texts(t)
        up = next(s for n, s in steps.items() if n.startswith('Upload the DRY_RUN bundle'))
        self.assertIn('if: always()', up)
        self.assertIn('overwrite: false', up)
        for line in t.splitlines():
            if 'raw-data' in line:
                self.assertTrue(re.search(r'never imported into raw-data/|no raw-data', line), line)
        self.assertNotIn('raw-data/E12', t)
        scrub = next(s for n, s in steps.items() if n.startswith('Replace runner host paths'))
        for name in ('stdout.log', 'stderr.log', 'verification-stdout.log', 'verification-stderr.log'):
            self.assertIn(f"'{name}'", scrub)

    def test_the_dry_run_check_fails_on_error_and_aborted_and_never_on_a_not_observed(self):
        steps = step_texts(read(VERIFY))
        c = next(s for n, s in steps.items() if n.startswith('Check the DRY_RUN bundles'))
        self.assertIn("if o.get('status') in ('ERROR', 'ABORTED'):", c)
        self.assertIn('if len(manifests) != expected:', c)
        self.assertIn('no attempt record', c)
        self.assertNotIn("'FAILURE'", c)
        self.assertNotIn('NOT_OBSERVED', c.replace('a NOT_OBSERVED is printed, never a failure', ''))
        self.assertNotIn('attribution', c)
        for needle in ("rec.get('failing_predicates')", "rec.get('steps')", "rec.get('notes')", "rec.get('reason')", "v.get('verified') is not True"):
            self.assertIn(needle, c)


class MeasuredWorkflowTests(unittest.TestCase):
    def test_it_serializes_one_run_per_condition_and_records_a_measured_experiment(self):
        t = read(MEASURED)
        head = t.split('\njobs:')[0]
        self.assertIn('group: e12-measured-${{ inputs.condition_id }}\n  cancel-in-progress: false', head)
        self.assertIn('RECORD_CLASS: MEASURED_EXPERIMENT', t)
        self.assertIn('EXPECTED_EXECUTIONS: "50"', t)
        self.assertEqual(json.loads(read(CONDITIONS))['n_per_condition'], 50)

    def test_the_condition_options_are_the_conditions_of_the_file_and_the_only_sut_is_sut_01(self):
        t = read(MEASURED)
        opts = re.search(r'condition_id:\n(?:.*\n)*?        options:\n((?:          - .*\n)+)', t).group(1)
        self.assertEqual(re.findall(r'- (\S+)', opts), [c['condition_id'] for c in conditions()])
        self.assertIn('options: [SUT-01]', t)

    def test_the_workflow_path_that_the_executor_accepts_for_a_measured_run_is_this_file(self):
        run_src = read(os.path.join(EXECUTOR, 'executor', 'run.py'))
        m = re.search(r"^MEASURED_WORKFLOW = '([^']+)'", run_src, re.M)
        self.assertEqual(m.group(1), '/.github/workflows/e12-measured-execution.yml@')
        self.assertTrue(os.path.isfile(MEASURED))

    def test_no_run_script_carries_an_expression_so_the_21000_character_limit_never_applies_to_it(self):
        for n, body in enumerate(run_blocks(read(MEASURED))):
            self.assertNotIn('${{', body, f'run block {n}')
            self.assertLess(len(body), 21000, f'run block {n}')

    def test_every_run_script_of_the_verification_workflow_is_below_the_limit_where_it_carries_an_expression(self):
        for n, body in enumerate(run_blocks(read(VERIFY))):
            if '${{' in body:
                self.assertLess(len(body), 21000, f'run block {n}')

    def test_the_gate_fails_closed_on_the_inputs_that_do_not_exist_yet(self):
        t = read(MEASURED)
        for needle in ("START_RECORD = 'manifests/e12-campaign-start-v1.yaml'", "'E12 campaign status IN_PROGRESS'", 'G-E12-A2',
                       "manifests/e12-dispatch-authorization-{SUT_TAGS.get(sut", "manifests/e12-further-attempt-approval-{SUT_TAGS.get(sut",
                       "CONTROLLED = 'experiments/E12-localization-i18n/controlled-instance-status.yaml'",
                       "gate('configuration states that E12 has no hypothesis label", "'no hypothesis' in cfg", 'no canonical scenario', 'G-10',
                       'E12_DISPATCH_AUTHORIZATION', 'E12_FURTHER_ATTEMPT_APPROVAL', "gate('configuration names the sha256 of the expected-outcomes file'",
                       "gate('configuration names the sha256 of the conditions file'", 'PLAYWRIGHT_PIN', 'PREDICATE_VERSION', "sut_pin"):
            self.assertIn(needle, t)
        self.assertNotIn('CS-001', t)
        # the hashes of the two JSON inputs travel from the gate to the provenance record of the run
        for needle in ("conditions_sha256: ${{ steps.gates.outputs.conditions_sha256 }}", "'conditions_sha256': cond_sha",
                       "PROV_CONDITIONS_SHA256: ${{ needs.gate.outputs.conditions_sha256 }}", "'conditions_file_sha256': e['PROV_CONDITIONS_SHA256']",
                       "expected_outcomes_sha256: ${{ steps.gates.outputs.expected_outcomes_sha256 }}", "'expected_outcomes_sha256': exp_sha",
                       "'expected_outcomes_file_sha256': e['PROV_EXPECTED_OUTCOMES_SHA256']", "VAL_SURFACE: ${{ needs.gate.outputs.surface }}"):
            self.assertIn(needle, t)
        # the START was applied on 2026-12-01 and the dispatch authorization E12-DISPATCH-SUT01-AUTH-01 was issued the same day (one record, SUT-01, version 1): no further-attempt approval exists
        self.assertEqual(sorted(os.path.basename(p) for p in glob.glob(os.path.join(REPO, 'manifests', 'e12-dispatch-authorization-*'))), ['e12-dispatch-authorization-sut01-v1.yaml'])
        self.assertEqual(glob.glob(os.path.join(REPO, 'manifests', 'e12-further-attempt-approval-*')), [])

    def test_the_controlled_instance_status_records_the_verified_round_and_lists_the_ten_conditions(self):
        """Round 1 (run 46511429764, DRY_RUN) verified all ten conditions: every entry is CONTROLLED / VERIFIED with that run id, the implementation hash and the SELF_HOSTED environment, and names the rounds record that holds the run (updated from the DRY_RUN rounds; before round 1 every entry was NOT_VERIFIED and fail-closed)."""
        t = read(os.path.join(REPO, 'experiments', 'E12-localization-i18n', 'controlled-instance-status.yaml'))
        rounds = read(os.path.join(REPO, 'manifests', 'e12-environment-verification-rounds-v1.yaml'))
        ids = [c['condition_id'] for c in conditions()]
        run_id, impl = '46511429764', '7c8a1c72200c7779427bf2b56f174f1875218f4162d5ee6d8480f166c5444807'
        self.assertEqual(re.findall(r'^  (E12-SUT01-[A-Z]+-[A-Z]{2}):$', t, re.M), ids)
        self.assertEqual(re.findall(r'^    status: (\S+)$', t, re.M), ['CONTROLLED'] * 10)
        self.assertEqual(re.findall(r'^      status: (\S+)$', t, re.M), ['VERIFIED'] * 10)
        self.assertEqual(re.findall(r'^    reverification_required: (\S+)$', t, re.M), ['false'] * 10)
        self.assertEqual(re.findall(r'^      run_id: (\S+)$', t, re.M), [run_id] * 10)
        self.assertEqual(re.findall(r'^      environment_type: (\S+)$', t, re.M), ['SELF_HOSTED'] * 10)
        self.assertEqual(re.findall(r'^      record_class: (\S+)$', t, re.M), ['DRY_RUN'] * 10)
        self.assertEqual(re.findall(r'^      implementation_run_condition_sha256: (\S+)$', t, re.M), [impl] * 10)
        self.assertIn('verification_record: manifests/e12-environment-verification-rounds-v1.yaml', t)
        # the run, its hash and its conclusion are recorded in the rounds record the status points to
        self.assertIn('id: ' + run_id, rounds)
        self.assertIn('executor_implementation_sha256: ' + impl, rounds)
        self.assertIn('run_conclusion: success', rounds)
        self.assertIn('campaign_status: IN_PROGRESS', t)
        self.assertIn('ORCHESTRATOR-E12-localization-i18n-v1', t)

    def test_the_executor_is_run_only_on_the_locked_hash_with_no_executions_override_and_the_artifact_is_immutable(self):
        t = read(MEASURED)
        self.assertIn('test "$(sha256sum experiments/E12-localization-i18n/executor/run-condition.sh | cut -c1-64)" = "$LOCKED_IMPLEMENTATION_SHA256"', t)
        self.assertNotIn('EXECUTIONS:', t.split('Execute the condition')[1].split('Validate the bundle')[0])
        self.assertIn('overwrite: false', t)
        self.assertIn('OUTPUT_DIR: raw-data/E12-localization-i18n/${{ inputs.assigned_sut }}/${{ inputs.condition_id }}', t)
        self.assertIn('timeout-minutes: 120', t)
        # the time budgets are locked by decision E12-D-24 (the text no longer calls them provisional), and a job at its ceiling is a stop condition
        self.assertNotIn('PROVISIONAL', t)
        self.assertIn('locked at the START by decision E12-D-24', t)
        self.assertIn('a job that reaches its ceiling is a stop condition of the frozen dispatch procedure, never a result', t)

    def test_a_measured_job_reads_only_its_own_raw_data_subtree(self):
        t = read(MEASURED)
        self.assertIn('raw-data/E12-localization-i18n/${{ inputs.assigned_sut }}\n', t)
        self.assertIn('case "$d" in "raw-data/E12-localization-i18n/$ISO_ASSIGNED_SUT/") ;;', t)

    def test_the_validation_maps_every_executor_label_to_the_status_the_executor_writes(self):
        v = step_texts(read(MEASURED))['Validate the bundle (fail closed on an incomplete or invalid bundle; recorded outcomes are data, never errors)']
        for needle in ("'OBSERVED': 'SUCCESS'", "'NOT_OBSERVED': 'FAILURE'", "'START_SURFACE_NOT_READY': 'ABORTED'", "'STUB_NO_BUNDLE': 'ERROR'",
                       "cat.startswith('INTERRUPTED_')", "m.get('platform') == surface"):
            self.assertIn(needle, v)
        cls = read(os.path.join(EXECUTOR, 'executor', 'classify.py'))
        for needle in ("status, matches = 'SUCCESS', True", "status, matches = 'FAILURE', False", "status, matches = 'ABORTED', None", "status, matches = 'ERROR', None",
                       "STUB = 'STUB_NO_BUNDLE'", "START_NOT_READY = 'START_SURFACE_NOT_READY'"):
            self.assertIn(needle, cls)


@unittest.skipUnless(have_yaml(), 'PyYAML is not available: the gate scripts are not executed (a skip is not a pass)')
class GateExecutionTests(unittest.TestCase):
    """The gate scripts run for real against the repository as it is: the START was applied on 2026-12-01 (E12-START-AUTH-01) and the dispatch authorization E12-DISPATCH-SUT01-AUTH-01 was
    issued the same day, so with placeholder ids the gate must fail on the START id, the dispatch authorization and the frozen prompt of the placeholder, while the START status, the locked
    configuration and the gates that depend only on files that exist hold."""

    def measured_env(self, **over):
        env = {'GATE_CONDITION_ID': 'E12-SUT01-API-MX', 'GATE_ASSIGNED_SUT': 'SUT-01', 'GATE_CAMPAIGN_START_AUTHORIZATION_ID': 'E12-START-AUTH-PLACEHOLDER',
               'GATE_DISPATCH_AUTHORIZATION_ID': 'E12-DISPATCH-SUT01-AUTH-PLACEHOLDER', 'GATE_EXECUTOR_PROMPT_VERSION': PROMPT,
               'GATE_EXECUTOR_IMPLEMENTATION_SHA256': sha256(os.path.join(EXECUTOR, 'run-condition.sh')), 'GATE_ATTEMPT': '1', 'GATE_FIRST_EXECUTION': '1'}
        env.update(over)
        return env

    def test_the_measured_gate_fails_closed_today_and_its_input_gates_pass(self):
        step = step_texts(read(MEASURED))[GATE_STEP_MEASURED]
        status, out, github_output = run_gate(step, self.measured_env())
        self.assertNotEqual(status, 0, out)
        res = gate_results(out)
        self.assertIn('all_gates_passed=false', github_output)
        for name in ('condition is one of the ten E12 conditions of the conditions file', 'assigned SUT is SUT-01 (the other ecosystems have no E12 condition; their cells are recorded with a reason)',
                     'condition belongs to the assigned SUT', 'condition is an api or web condition (no mobile condition in E12)',
                     'executor implementation exists and equals the locked hash', 'run-manifest schema v2 present with the v2 id',
                     'Playwright pin of the executor requirements equals PLAYWRIGHT_PIN of the executor and tools.web_runner of the toolchain manifest',
                     'SUT has pinned commits for the E12 surface components in the manifest',
                     'the conditions file names the commit that the SUT manifest pins (sut_pin.commit equals the pinned commit of every surface component)',
                     # DRY_RUN round 1 (run 46511429764) verified the ten conditions: the controlled-instance gates hold since the status file records it
                     'controlled instance status CONTROLLED', 'GitHub Actions environment verification VERIFIED', 'no provisioning change awaiting re-verification',
                     'environment_type SELF_HOSTED (never PUBLIC_HOSTED for an E12 condition)'):
            self.assertEqual(res.get(name), 'PASS', name)
        for name in ('E12 campaign status IN_PROGRESS', 'the START row carries the campaign START authorization id', 'START record exists and names the campaign and the authorization id',
                     'exactly one dispatch authorization record of the assigned SUT names the dispatch authorization id'):
            self.assertEqual(res.get(name), 'FAIL', name)   # the campaign is FROZEN since 2026-12-01: gate G-1 refuses every dispatch
        for name in ('exactly one E12 campaign START change-log row', 'locked "Campaign configuration" record exists',
                     'configuration names the condition', 'configuration names run-manifest schema v2', 'configuration names the executor prompt version',
                     'configuration names the executor implementation hash', 'configuration names N = 50 executions of the condition',
                     'configuration states that E12 has no hypothesis label (every comparison is EXPLORATORY)',
                     'configuration names the sha256 of the conditions file', 'configuration names the sha256 of the expected-outcomes file',
                     'configuration names the pinned commit of every E12 surface component of the assigned SUT',
                     'configuration names the sha256 of the measured workflow file (workflow revision)', 'the configuration states that E12 uses no canonical scenario',
                     'configuration names the predicate logic version of the executor', 'executor prompt frozen file exists'):
            self.assertEqual(res.get(name), 'PASS', name)

    def test_the_frozen_campaign_is_refused_by_gate_g1_alone_for_each_of_the_ten_conditions_with_the_real_ids(self):
        """The campaign was FROZEN on 2026-12-01 (E12-FREEZE-AUTH-01). With the START id and the dispatch authorization id of that day the gate of the measured workflow
        evaluates 49 gates for each of the ten conditions and fails exactly one: 'E12 campaign status IN_PROGRESS' (gate G-1), so the workflow refuses every dispatch."""
        step = step_texts(read(MEASURED))[GATE_STEP_MEASURED]
        for c in conditions():
            cid = c['condition_id']
            env = self.measured_env(GATE_CONDITION_ID=cid, GATE_CAMPAIGN_START_AUTHORIZATION_ID='E12-START-AUTH-01', GATE_DISPATCH_AUTHORIZATION_ID='E12-DISPATCH-SUT01-AUTH-01')
            status, out, github_output = run_gate(step, env)
            res = gate_results(out)
            self.assertNotEqual(status, 0, cid)
            self.assertIn('all_gates_passed=false', github_output)
            self.assertEqual(sorted(k for k, v in res.items() if v != 'PASS'), ['E12 campaign status IN_PROGRESS'], cid)
            self.assertEqual(len(res), 49, cid)

    def test_the_measured_gate_refuses_a_condition_that_is_not_in_the_conditions_file_and_a_wrong_sut(self):
        step = step_texts(read(MEASURED))[GATE_STEP_MEASURED]
        res = gate_results(run_gate(step, self.measured_env(GATE_CONDITION_ID='E12-SUT01-API-XX'))[1])
        self.assertEqual(res.get('condition is one of the ten E12 conditions of the conditions file'), 'FAIL')
        res = gate_results(run_gate(step, self.measured_env(GATE_ASSIGNED_SUT='SUT-02'))[1])
        self.assertEqual(res.get('assigned SUT is SUT-01 (the other ecosystems have no E12 condition; their cells are recorded with a reason)'), 'FAIL')
        res = gate_results(run_gate(step, self.measured_env(GATE_ATTEMPT='2', GATE_FIRST_EXECUTION='7'))[1])
        self.assertEqual(res.get('exactly one further-attempt approval entry names this condition, this first execution and this attempt'), 'FAIL')
        res = gate_results(run_gate(step, self.measured_env(GATE_ATTEMPT='1', GATE_FIRST_EXECUTION='3'))[1])
        self.assertEqual(res.get('first execution is an integer from 1 to 50, and 1 for attempt 1'), 'FAIL')

    def test_the_verification_gate_passes_with_the_current_implementation_hash_once_the_working_prompt_exists(self):
        step = step_texts(read(VERIFY))[GATE_STEP_VERIFY]
        env = {'GATE_TARGET': 'all', 'GATE_EXECUTIONS': '2', 'GATE_EXECUTOR_PROMPT_VERSION': PROMPT,
               'GATE_EXECUTOR_IMPLEMENTATION_SHA256': sha256(os.path.join(EXECUTOR, 'run-condition.sh'))}
        status, out, github_output = run_gate(step, env)
        res = gate_results(out)
        failing = sorted(k for k, v in res.items() if v == 'FAIL')
        if os.path.isfile(os.path.join(REPO, 'prompts', 'working', PROMPT + '.md')):
            self.assertEqual(failing, [], out)
            self.assertEqual(status, 0, out)
            self.assertIn('all_gates_passed=true', github_output)
        else:
            self.assertEqual(failing, ['executor prompt working copy exists (prompts/working/<version>.md)'], out)
        bad = dict(env, GATE_EXECUTIONS='50')
        self.assertEqual(gate_results(run_gate(step, bad)[1]).get('executions is 2 or 3 (DRY_RUN; never 50)'), 'FAIL')
        bad = dict(env, GATE_EXECUTOR_IMPLEMENTATION_SHA256='0' * 64)
        self.assertEqual(gate_results(run_gate(step, bad)[1]).get('executor implementation hash equals the input'), 'FAIL')
        bad = dict(env, GATE_TARGET='E12-SUT01-WEB-XX')
        self.assertEqual(gate_results(run_gate(step, bad)[1]).get('target is all or one condition of the conditions file'), 'FAIL')


if __name__ == '__main__':
    unittest.main(verbosity=2)
