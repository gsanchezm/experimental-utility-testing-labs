"""E12-localization-i18n executor entry point: python3 -m executor.run (called by run-condition.sh).

DRAFT (operation OP-PREP-E12). Refuses (exit 2, no record) on any inconsistent input; otherwise runs the executions of one condition on its
shared instance, one bundle per execution (run-manifest.json last in each), and one counts-only condition-summary.json. Exit status 0 when every
execution that began has a manifest (a stub counts); 1 otherwise. Recorded outcomes (START_SURFACE_NOT_READY, INTERRUPTED_, NOT_OBSERVED) are
never errors.
"""
import importlib.metadata
import os
import platform
import signal
import sys

from . import attempt, common, config, instance, predicates, sut01_api, sut01_web

REALIZATIONS = {'api': sut01_api.REALIZATION, 'web': sut01_web.REALIZATION}
MEASURED_WORKFLOW = '/.github/workflows/e12-measured-execution.yml@'
RUN_RECORD_CLASSES = ('MEASURED_EXPERIMENT', 'DRY_RUN', 'DEVELOPMENT')
DRY_RUN_MAX = 3
PLAYWRIGHT_PIN = '1.63.0'
ASSIGNED_SUT = 'SUT-01'


def refuse(message):
    print(f'run refused, no record written: {message}', file=sys.stderr)
    return 2


def _watchdog(signum, frame):
    raise common.Watchdog('the execution exceeded its budget')


def check(env, cfg):
    """Return (condition, problem). A problem is a refusal."""
    if env.record_class not in RUN_RECORD_CLASSES:
        return None, f'RECORD_CLASS {env.record_class!r}'
    try:
        c = config.condition(cfg, env.condition)
    except config.ConfigError as e:
        return None, str(e)
    if env.sut != ASSIGNED_SUT or c['sut_id'] != env.sut:
        return None, f'{env.condition} belongs to {c["sut_id"]}, not to {env.sut}'
    if env.record_class == 'MEASURED_EXPERIMENT':
        if MEASURED_WORKFLOW not in os.environ.get('GITHUB_WORKFLOW_REF', ''):
            return None, 'MEASURED_EXPERIMENT is recorded only inside .github/workflows/e12-measured-execution.yml'
        if env.executions not in (None, cfg['n_per_condition']):
            return None, f'a measured run executes the N = {cfg["n_per_condition"]} executions of the condition (EXECUTIONS {env.executions})'
    else:
        limit = DRY_RUN_MAX if env.record_class == 'DRY_RUN' else cfg['n_per_condition']
        if env.executions is None or not 1 <= env.executions <= limit:
            return None, f'{env.record_class} needs EXECUTIONS between 1 and {limit}'
    last = env.executions if env.executions is not None else cfg['n_per_condition']
    if env.attempt < 1 or not 1 <= env.first <= last:
        return None, f'ATTEMPT {env.attempt} or FIRST_EXECUTION {env.first} not valid'
    if c['surface'] == 'web':
        try:
            pw = importlib.metadata.version('playwright')
        except importlib.metadata.PackageNotFoundError:
            pw = None
        if pw != PLAYWRIGHT_PIN:
            return None, f'Playwright for Python {pw} is installed; the pin is {PLAYWRIGHT_PIN}'
    return c, None


def main():
    try:
        env = common.Env()
        cfg, expected = config.load(env.executor_dir)
    except (KeyError, ValueError, config.ConfigError) as e:
        return refuse(f'environment or configuration: {e!r}')
    c, problem = check(env, cfg)
    if problem:
        return refuse(problem)
    cls = REALIZATIONS.get(c['surface'])
    if cls is None:
        return refuse(f'{env.condition} has no realization in this implementation')
    last = env.executions if env.executions is not None else cfg['n_per_condition']
    for i in range(env.first, last + 1):
        if os.path.exists(os.path.join(env.output_dir, 'executions', env.run_id(i), 'run-manifest.json')):
            return refuse(f'{env.run_id(i)} already has a run manifest: attempts are immutable')
    job = common.Job(env, cfg, expected, c)
    job.tools.update({'executor_runtime': {'tool': 'python3', 'version': platform.python_version()},
                      'scripting_runtime': {'tool': 'bash', 'version': env.bash_version}})
    if not env.bash_version:
        job.notes.append('scripting_runtime version null: EXECUTOR_BASH_VERSION was not set by run-condition.sh')
    try:
        instance.load(job)
    except (OSError, ValueError) as e:
        return refuse(f'instance.json: {e!r}')
    base = config.campaign_dir(env.executor_dir)
    job.notes.append(f'predicate logic {predicates.PREDICATE_VERSION}; conditions file sha256 {common.sha256_file(os.path.join(base, config.CONDITIONS_REL))}; '
                     f'expected-outcomes file sha256 {common.sha256_file(os.path.join(base, config.EXPECTED_REL))} (both listed in run-condition.sh)')
    os.makedirs(os.path.join(env.output_dir, 'executions'), exist_ok=True)
    signal.signal(signal.SIGALRM, _watchdog)
    results = attempt.run_job(job, cls(job))
    missing = [r['run_id'] for r in results if not os.path.exists(os.path.join(env.output_dir, 'executions', r['run_id'], 'run-manifest.json'))]
    print(f'{env.condition}: {len(results)} executions; {len(missing)} without a manifest')
    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main())
