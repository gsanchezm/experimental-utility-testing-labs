"""E12 environment verification (ENVIRONMENT_VERIFICATION; never measured, never imported): python3 -m executor.verify.

DRAFT (operation OP-PREP-E12). Checks the controlled SUT-01 instance before any DRY_RUN or measured dispatch: the instance interface, the two JSON
inputs, the api (health, the country list, the login of the documented account, one catalog read), and, in a browser, the login screen with the five
market buttons. It makes no execution of a condition (the DRY_RUN step of the workflow runs the executor for that) and writes no run manifest and
nothing under raw-data/. Writes verification.json at OUTPUT_DIR. Exit 0 only when every check passed; any FAIL exits 1 so the workflow job reports it.
"""
import importlib.metadata
import json
import os
import platform
import sys
import traceback

from . import common, config, instance, web


def main():
    try:
        env = common.Env()
        cfg, expected = config.load(env.executor_dir)
    except (KeyError, ValueError, config.ConfigError) as e:
        print(f'verification refused: environment or configuration {e!r}', file=sys.stderr)
        return 2
    if env.record_class != 'ENVIRONMENT_VERIFICATION':
        print('verification refused: RECORD_CLASS must be ENVIRONMENT_VERIFICATION', file=sys.stderr)
        return 2
    try:
        c = config.condition(cfg, env.condition)
    except config.ConfigError as e:
        print(f'verification refused: {e}', file=sys.stderr)
        return 2
    job = common.Job(env, cfg, expected, c)
    os.makedirs(env.output_dir, exist_ok=True)
    run = common.Run(job, 1)
    checks = []

    def check(name, status, detail):
        checks.append({'check': name, 'result': status, 'detail': detail})
        run.log('check', name=name, result=status)

    base = config.campaign_dir(env.executor_dir)
    check('conditions file and expected-outcomes file load and agree', 'PASS',
          f'conditions sha256 {common.sha256_file(os.path.join(base, config.CONDITIONS_REL))}; expected sha256 {common.sha256_file(os.path.join(base, config.EXPECTED_REL))}; '
          f'{len(cfg["conditions"])} conditions')
    try:
        instance.load(job)
        check('instance interface and record class', 'PASS', f'sha256 {job.instance_sha256}')
    except Exception as e:  # noqa: BLE001 - recorded as FAIL
        check('instance interface and record class', 'FAIL', f'{e.__class__.__name__}: {e}')
        return finish(run, checks, env)
    api, site = instance.base(job.instance, 'api'), instance.base(job.instance, 'web')
    run.scrub.secret(config.PASSWORD)
    r = run.http('GET', f'{api}/health', label='verify-health')
    check('api health endpoint answers 200', 'PASS' if r.status == 200 else 'FAIL', f'status {r.status} {r.error or ""}'.strip())
    r = run.http('GET', f'{api}/api/countries', label='verify-countries')
    body = r.json()
    codes = sorted(e.get('code') for e in body if isinstance(e, dict)) if isinstance(body, list) else None
    check('GET /api/countries (no token) lists the five markets', 'PASS' if r.status == 200 and codes == sorted(config.MARKETS) else 'FAIL', f'status {r.status}; codes {codes}')
    r = run.http('POST', f'{api}/api/auth/login', {'username': config.ACCOUNT, 'password': config.PASSWORD}, label='verify-login')
    login = r.json() if r.status == 200 else None
    token = login.get('access_token') if isinstance(login, dict) else None
    run.scrub.secret(token)
    run.rescrub(r.evidence)
    check(f'login of the documented account {config.ACCOUNT}', 'PASS' if token else 'FAIL', f'status {r.status}; behavior {(login or {}).get("behavior") if isinstance(login, dict) else None!r}')
    if token:
        r = run.http('GET', f'{api}/api/pizzas', headers={'Authorization': f'Bearer {token}', 'X-Country-Code': 'US'}, label='verify-pizzas')
        body = r.json()
        n = len(body.get('pizzas', [])) if isinstance(body, dict) else None
        check('GET /api/pizzas with token and market header returns 12 items', 'PASS' if r.status == 200 and n == 12 else 'FAIL', f'status {r.status}; items {n}')
    try:
        job.tools = {}
        b = web.Browser(job)
        check('Chromium starts', 'PASS', json.dumps(job.tools.get('browser')))
        s = b.session(run, 'verify-web')
        try:
            status = s.goto(site + '/')
            shown = s.attached('[data-testid="screen-login"]')
            buttons = {m: s.attached(f'[data-testid="market-{m}"]', 5000) for m in config.MARKETS}
            check('web root loads and shows the login screen with the five market buttons',
                  'PASS' if shown is True and all(v is True for v in buttons.values()) else 'FAIL', f'status {status}; login screen {shown}; buttons {buttons}')
        finally:
            s.close()
            b.close()
    except Exception as e:  # noqa: BLE001 - recorded as FAIL
        check('web surface (browser and login screen)', 'FAIL', f'{e.__class__.__name__}: {e}')
    return finish(run, checks, env)


def finish(run, checks, env):
    verified = bool(checks) and all(c['result'] == 'PASS' for c in checks)
    record = {'record_class': 'ENVIRONMENT_VERIFICATION', 'condition_used_for_context': env.condition, 'sut_id': env.sut, 'verified': verified,
              'checks': checks, 'python': platform.python_version(), 'playwright': _pw_version()}
    with open(os.path.join(env.output_dir, 'verification.json'), 'w', encoding='utf-8') as f:
        f.write(run.scrub(json.dumps(record, indent=2, ensure_ascii=False)))
    run.close()
    print(json.dumps({'verified': verified, 'checks': [(c['check'], c['result']) for c in checks]}, indent=2))
    return 0 if verified else 1


def _pw_version():
    try:
        return importlib.metadata.version('playwright')
    except importlib.metadata.PackageNotFoundError:
        return None


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001 - an unexpected fault exits non-zero with its traceback in the log
        traceback.print_exc()
        sys.exit(1)
