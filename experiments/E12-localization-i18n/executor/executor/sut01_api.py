"""E12-localization-i18n realization for the api cells of SUT-01 (E12-SUT01-API-<market>).

DRAFT (operation OP-PREP-E12). One execution, in this fixed order, all with the documented account standard_user:

  starting-state   GET /health answers 200 and POST /api/auth/login returns an access token (otherwise START_SURFACE_NOT_READY)
  method           A0  GET /api/countries (no token, no market header)
                   A1  GET /api/pizzas with the token and X-Country-Code = the market, and NO X-Language header
                   A2  GET /api/pizzas with the same headers and X-Language = the market's default language
                   A3  (CH only) GET /api/pizzas with X-Language = fr
  classification   predicates.evaluate_api

Every request is an observation recorded with the request headers actually sent (the headers are the independent variable of the cells).
No retry. A failed request makes its predicate False; it is not an interruption and not an exclusion.
"""
from . import attempt, config, instance, predicates
from .common import StartNotReady


class ApiRealization(attempt.Realization):
    PLATFORM = 'api'
    SURFACE = 'api'
    PAIRS = (('api', 'api'),)

    def open(self):
        self.job.tools['api_client'] = {'tool': 'python3 urllib.request', 'version': _py()}

    @property
    def api(self):
        return instance.base(self.job.instance, 'api')

    def bind(self, run):
        self.token = None

    def starting_state(self, run, rec):
        run.scrub.secret(config.PASSWORD)
        health = run.http('GET', f'{self.api}/health', label='start-health')
        rec['observation'] = {'health_status': health.status, 'health_error': health.error}
        if health.status != 200:
            raise StartNotReady(f'GET /health answered {health.status} {health.error or ""}'.strip())
        login = run.http('POST', f'{self.api}/api/auth/login', {'username': config.ACCOUNT, 'password': config.PASSWORD}, label='start-login')
        body = login.json() if login.status == 200 else None
        token = body.get('access_token') if isinstance(body, dict) else None
        run.scrub.secret(token)
        run.rescrub(login.evidence)
        rec['observation']['login_status'] = login.status
        if not token:
            raise StartNotReady(f'POST /api/auth/login for {config.ACCOUNT} answered {login.status} {login.error or ""} without a token'.strip())
        self.token = token

    def method(self, run, rec):
        c = self.job.c
        market = c['market']
        obs = {'A0': run.http('GET', f'{self.api}/api/countries', label='A0-countries').as_observation()}
        base = {'Authorization': f'Bearer {self.token}', 'X-Country-Code': market}
        obs['A1'] = run.http('GET', f'{self.api}/api/pizzas', headers=base, label='A1-pizzas-no-language-header').as_observation()
        lang = c['default_language']
        obs['A2'] = run.http('GET', f'{self.api}/api/pizzas', headers={**base, 'X-Language': lang}, label=f'A2-pizzas-{lang}').as_observation()
        if 'A3' in c['predicates']:
            obs['A3'] = run.http('GET', f'{self.api}/api/pizzas', headers={**base, 'X-Language': 'fr'}, label='A3-pizzas-fr').as_observation()
        rec['observation'] = {k: v['status'] for k, v in obs.items()}
        return obs

    def evaluate(self, observations):
        return predicates.evaluate_api(self.job.c, observations, self.job.expected)


def _py():
    import platform
    return platform.python_version()


REALIZATION = ApiRealization
