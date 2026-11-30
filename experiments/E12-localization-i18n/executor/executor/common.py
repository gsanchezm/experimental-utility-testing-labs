"""E12-localization-i18n executor: job context, per-execution run, recording, evidence, HTTP client, run manifest.

DRAFT (operation OP-PREP-E12). Derived from the E10 executor by copying (each campaign locks its own implementation hash; nothing is imported
from another campaign path at run time), then changed where E12 needs other semantics:

* The unit of a job is a CONDITION (conditions-draft.json); the environment variable is CONDITION_ID. One job runs the N executions of one
  condition sequentially on one shared instance (a locale choice and a catalog read change no state that another execution sees: the cart is
  client-side and no order is placed).
* One api execution is the requests A0, A1, A2 (and A3 for CH) in a fixed order; one web execution is a login with the market button in a fresh
  browser context, the catalog reads, one item added, the checkout page, and for CH the French toggle. The blocks are starting-state, method and
  classification. No reset, establishment or verification block exists and no actions[] are emitted.
* No canonical scenario exists for E12: the manifest carries no scenario and no state ids.
* No attribution is introduced: a mismatch is a NOT_OBSERVED with the failing predicate ids.
* Each execution writes its own bundle under OUTPUT_DIR/executions/<run_id>/ completely before the next one starts (partial-upload survival).
"""
import contextlib
import datetime
import hashlib
import json
import os
import platform
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.request

from . import classify, config

CAMPAIGN = 'E12-localization-i18n'
MODALITY = 'Localization / i18n'
AGENT_ROLE = 'ORCHESTRATOR'
PROTOCOL_VERSION = 'v1'
RECORD_CLASSES = ('MEASURED_EXPERIMENT', 'DRY_RUN', 'DEVELOPMENT', 'ENVIRONMENT_VERIFICATION')
EXECUTION_PREFIX = {'MEASURED_EXPERIMENT': 'EX', 'DRY_RUN': 'DR', 'DEVELOPMENT': 'DV', 'ENVIRONMENT_VERIFICATION': 'EV'}
PROVENANCE_COPIES = (('provenance_json', 'ci-provenance.json'), ('runtime_environment_json', 'runtime-environment.json'))


class Watchdog(Exception):
    """The per-execution budget was exceeded (recorded as an interruption of the phase that was running)."""


class StartNotReady(Exception):
    """The surface could not be reached (a recorded observation, not a fault of the harness): outcome START_SURFACE_NOT_READY."""


class PhaseFailure(Exception):
    """An exception of the harness or of the client stopped an execution inside `phase` (outcome INTERRUPTED_<PHASE>)."""

    def __init__(self, phase, cause):
        super().__init__(cause)
        self.phase, self.cause = phase, cause


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


def stamp(t=None):
    return (t or utcnow()).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def read_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


class Env:
    """The environment the measured workflow sets (or a DRY_RUN / DEVELOPMENT caller sets the same names). Job level: one condition."""

    def __init__(self):
        e = os.environ
        self.condition = e['CONDITION_ID']
        self.sut = e['ASSIGNED_SUT']
        self.prompt_version = e['EXECUTOR_PROMPT_VERSION']
        self.output_dir = os.path.abspath(e['OUTPUT_DIR'])
        self.provenance_json = os.path.abspath(e['PROVENANCE_JSON'])
        self.runtime_environment_json = os.path.abspath(e['RUNTIME_ENVIRONMENT_JSON'])
        self.instance_json = os.path.abspath(e.get('INSTANCE_JSON') or 'instance.json')
        self.record_class = e['RECORD_CLASS']
        self.executor_dir = os.path.abspath(e.get('EXECUTOR_DIR') or os.path.join(os.path.dirname(__file__), '..'))
        self.bash_version = e.get('EXECUTOR_BASH_VERSION')
        self.attempt = int(e.get('ATTEMPT') or 1)
        self.first = int(e.get('FIRST_EXECUTION') or 1)
        self.executions = int(e['EXECUTIONS']) if e.get('EXECUTIONS') else None  # None: the configuration's n (measured runs only)

    def execution_id(self, index):
        return f'{EXECUTION_PREFIX[self.record_class]}{index:04d}'

    def run_id(self, index):
        return f'{self.condition}__{self.execution_id(index)}__A{self.attempt}'


class Scrubber:
    """Applied to every text the executor writes: session secrets, host paths, and private network addresses never enter a kept file."""

    JWT = re.compile(r'eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]*')
    HOME = re.compile(r'/(?:Users|home)/[A-Za-z0-9._-]+')
    # An IPv4 literal of the three private ranges of RFC 1918: the same pattern as the private-address redaction rule of the publication record.
    PRIVATE_ADDRESS = re.compile(r'\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b')

    def __init__(self, env):
        self.secrets = []
        paths = [(env.output_dir, '<output>'), (env.executor_dir, '<executor>'), (os.path.dirname(env.instance_json), '<instance>'),
                 (os.environ.get('GITHUB_WORKSPACE', ''), '<workspace>'), (os.getcwd(), '<cwd>'), (os.path.expanduser('~'), '<home>'),
                 (os.path.realpath(tempfile.gettempdir()), '<tmp>'), (tempfile.gettempdir(), '<tmp>'), ('/private/tmp', '<tmp>'), ('/tmp', '<tmp>')]
        self.paths = sorted({(p, m) for p, m in paths if p and len(p) > 1}, key=lambda x: -len(x[0]))

    def secret(self, value):
        if isinstance(value, str) and len(value) >= 8 and value not in self.secrets:
            self.secrets.append(value)
            self.secrets.sort(key=len, reverse=True)

    @staticmethod
    def marker(value):
        return f'<redacted-token sha256:{hashlib.sha256(value.encode()).hexdigest()[:12]}>'

    def __call__(self, text):
        for s in self.secrets:
            text = text.replace(s, self.marker(s))
        text = self.JWT.sub(lambda m: self.marker(m.group(0)), text)
        for p, m in self.paths:
            text = text.replace(p, m)
        text = self.HOME.sub('<home>', text)
        return self.PRIVATE_ADDRESS.sub('<private-address>', text)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


class Response:
    def __init__(self, status, headers, body, error, evidence, elapsed_s):
        self.status, self.headers, self.body, self.error, self.evidence, self.elapsed_s = status, headers, body, error, evidence, elapsed_s

    def json(self):
        """The parsed body, or None when it is not JSON (a body that is not JSON is an observation, never an exception)."""
        try:
            return json.loads(self.body.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return None

    def as_observation(self):
        return {'status': self.status, 'body': self.json(), 'error': self.error, 'evidence': self.evidence}


class Job:
    """What the N executions of one condition share: the environment, the configuration of the condition, the instance, the tools."""

    def __init__(self, env, cfg, expected, c):
        self.env, self.cfg, self.expected, self.c = env, cfg, expected, c
        self.instance = None
        self.instance_sha256 = None
        self.tools = {}
        self.notes = []
        self.scrub = Scrubber(env)  # job-level: secrets registered by one execution are scrubbed in every later one
        self.first = env.first
        self.last = env.executions if env.executions is not None else cfg['n_per_condition']
        self.planned = self.last - self.first + 1


class Run:
    """One execution (attempt A<n>): the bundle under OUTPUT_DIR/executions/<run_id>/ and the records written into it."""

    def __init__(self, job, index):
        self.job, self.env, self.index = job, job.env, index
        self.execution_id = job.env.execution_id(index)
        self.run_id = job.env.run_id(index)
        self.started = utcnow()
        self.out = os.path.join(job.env.output_dir, 'executions', self.run_id)
        os.makedirs(os.path.join(self.out, 'evidence'), exist_ok=True)
        self.scrub = job.scrub
        self.n = 0
        self.steps = []
        self.notes = []
        self.phase_name = None
        self._log = open(os.path.join(self.out, 'executor.log'), 'a', encoding='utf-8')
        self.log('run-start', condition=self.env.condition, run_id=self.run_id, record_class=self.env.record_class)

    # ---- logging and evidence -------------------------------------------------------------------------------
    def log(self, event, **kv):
        self._log.write(self.scrub(json.dumps({'t': stamp(), 'event': event, **kv}, ensure_ascii=False, default=str)) + '\n')
        self._log.flush()

    def _name(self, name, ext):
        self.n += 1
        safe = re.sub(r'[^A-Za-z0-9._-]+', '-', name).strip('-')[:80]
        return os.path.join('evidence', f'{self.n:03d}-{safe}.{ext}')

    def text(self, name, content, ext='txt'):
        rel = self._name(name, ext)
        with open(os.path.join(self.out, rel), 'w', encoding='utf-8') as f:
            f.write(self.scrub(content))
        return rel

    def jsonfile(self, name, obj):
        return self.text(name, json.dumps(obj, indent=2, ensure_ascii=False, default=str), 'json')

    def binary(self, name, data, ext):
        rel = self._name(name, ext)
        with open(os.path.join(self.out, rel), 'wb') as f:
            f.write(data)
        return rel

    def rescrub(self, rel):
        """Rewrite one evidence file through the scrubber once a secret that appeared in it is registered (the login response holds the token)."""
        path = os.path.join(self.out, rel)
        with open(path, encoding='utf-8') as f:
            text = f.read()
        with open(path, 'w', encoding='utf-8') as f:
            f.write(self.scrub(text))

    def evidence(self, fn, *args, default=None):
        """Evidence capture is not an observation of the SUT: a failed capture is noted and changes no outcome."""
        try:
            return fn(*args)
        except Exception as e:  # noqa: BLE001 - evidence only
            self.notes.append(f'evidence error ({getattr(fn, "__name__", "capture")}): {e.__class__.__name__}: {e}')
            self.log('evidence-error', error=self.notes[-1])
            return default

    # ---- HTTP (Python standard library; no redirect following, no proxy, no retry) ----------------------------
    def http(self, method, url, body=None, headers=None, label='http', timeout=config.HTTP_TIMEOUT_S):
        """One request. The request headers actually sent are part of the evidence (the headers are the independent variable of the api
        cells); the token is replaced by its marker by the scrubber once it is registered."""
        hdrs = {'Accept': 'application/json', **(headers or {})}
        data = None
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode('utf-8')
            hdrs.setdefault('Content-Type', 'application/json')
        req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
        t0 = time.monotonic()
        started = stamp()
        status, rheaders, rbody, error = None, {}, b'', None
        try:
            with _OPENER.open(req, timeout=timeout) as r:
                status, rheaders, rbody = r.status, dict(r.headers.items()), r.read()
        except urllib.error.HTTPError as e:
            status, rheaders = e.code, dict((e.headers or {}).items())
            try:
                rbody = e.read() or b''
            except Exception:  # noqa: BLE001 - the body of an error response is evidence only
                rbody = b''
            finally:
                e.close()
        except Exception as e:  # noqa: BLE001 - a transport failure is an observation, recorded as such
            error = f'{e.__class__.__name__}: {e}'
        elapsed = round(time.monotonic() - t0, 3)
        shown = None if data is None else data.decode('utf-8', 'replace')
        rec = {'started_at': started, 'elapsed_s': elapsed,
               'request': {'method': method, 'url': url, 'headers_sent': {k: v for k, v in sorted(hdrs.items())}, 'body': shown},
               'response': {'status': status, 'headers': rheaders, 'body': rbody[:config.BODY_LIMIT].decode('utf-8', 'replace'), 'body_bytes': len(rbody)},
               'error': error}
        ev = self.jsonfile(label, rec)
        self.log('http', method=method, url=url, status=status, error=error, elapsed_s=elapsed, evidence=ev)
        return Response(status, rheaders, rbody, error, ev, elapsed)

    # ---- blocks of the attempt ---------------------------------------------------------------------------------
    @contextlib.contextmanager
    def phase(self, name, description):
        """A block of the execution. StartNotReady passes through (a recorded observation); any other exception is an interruption of this
        phase (PhaseFailure), the Watchdog included."""
        if name not in classify.PHASES:
            raise ValueError(f'unknown phase {name!r}')
        rec = {'phase': name, 'description': description, 'started_at': stamp(), 'outcome': None}
        self.steps.append(rec)
        self.phase_name = name
        self.log('step-start', phase=name, description=description)
        try:
            yield rec
            rec['outcome'] = rec['outcome'] or 'SUCCESS'
        except StartNotReady as e:
            rec['outcome'] = 'START_SURFACE_NOT_READY'
            rec['reason'] = str(e)
            raise
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as e:  # noqa: BLE001 - Watchdog and every harness or client exception
            rec['outcome'] = 'ERROR'
            rec['error'] = f'{e.__class__.__name__}: {e}'
            raise PhaseFailure(name, f'{name} was interrupted ({description}): {rec["error"]}') from e
        finally:
            rec['finished_at'] = stamp()
            self.log('step-end', phase=name, outcome=rec['outcome'])

    # ---- bundle files ---------------------------------------------------------------------------------------
    def duration_s(self):
        return round((utcnow() - self.started).total_seconds(), 3)

    def write_records(self, label, predicates, reason=None):
        rec = {'record_class': self.env.record_class, 'run_id': self.run_id, 'condition': self.env.condition, 'execution_id': self.execution_id,
               'attempt': self.env.attempt, 'outcome_category': label, 'reason': reason, 'predicates': predicates,
               'failing_predicates': classify.failing_ids(predicates), 'last_phase': self.phase_name, 'duration_s': self.duration_s(),
               'steps': self.steps, 'notes': self.notes,
               'note': 'no attribution is introduced: a NOT_OBSERVED carries its failing predicate ids and no cause; the label is carried in '
                       'outcome.outcome_category of run-manifest.json and never changes a rate'}
        with open(os.path.join(self.out, 'attempt-record.json'), 'w', encoding='utf-8') as f:
            f.write(self.scrub(json.dumps(rec, indent=2, ensure_ascii=False, default=str)))
        with open(os.path.join(self.out, 'tool-versions.json'), 'w', encoding='utf-8') as f:
            f.write(self.scrub(json.dumps(self.job.tools, indent=2, ensure_ascii=False)))

    def copy_provenance(self):
        for attr, name in PROVENANCE_COPIES:
            src = getattr(self.env, attr)
            if os.path.exists(src):
                shutil.copyfile(src, os.path.join(self.out, name))

    def close(self):
        try:
            self._log.close()
        except Exception:  # noqa: BLE001
            pass


def build_manifest(run, outcome_obj, platform_name, components, related_evidence, behavior_class):
    """The run manifest (schema v2) of one execution. outcome_obj is classify.manifest_outcome(...); platform_name is 'api' or 'web'."""
    env, job = run.env, run.job
    prov = read_json(env.provenance_json) if os.path.exists(env.provenance_json) else {}
    env_type = prov.get('environment_type') or ('LOCAL' if env.record_class == 'DEVELOPMENT' else None)
    base = f'raw-data/{CAMPAIGN}/{env.sut}/{run.run_id}'
    arts = []
    for root, _dirs, files in os.walk(run.out):
        for fn in sorted(files):
            rel = os.path.relpath(os.path.join(root, fn), run.out)
            if rel == 'run-manifest.json':
                continue
            kind = ('screenshot' if fn.endswith('.png') else 'provenance' if rel in ('ci-provenance.json', 'runtime-environment.json')
                    else 'log' if fn.endswith('.log') else 'evidence' if rel.startswith('evidence') else 'record')
            arts.append({'type': kind, 'path': f'{base}/{rel}', 'sha256': sha256_file(os.path.join(run.out, rel))})
    arts.sort(key=lambda a: a['path'])
    arts.append({'type': 'manifest', 'path': f'{base}/run-manifest.json', 'sha256': None})
    notes = [f'record_class={env.record_class}', f'execution {run.execution_id} of the condition',
             f'instance.json sha256={job.instance_sha256}' if job.instance_sha256 else 'instance.json: not read',
             'one job per condition on one shared instance, nothing restarted between executions (a locale choice and a catalog read change no state that another execution sees)',
             'artifacts: run-manifest.json carries sha256 null because a file cannot carry its own digest; the job-level files (stdout.log, stderr.log, '
             'exit-status.txt, finished-at.txt, condition-summary.json) sit at the artifact root and are not part of this bundle',
             'no manual intervention', 'no actions[]: no Required Action is recorded for E12', 'no attribution is introduced'] \
        + list(run.notes) + list(job.notes)
    if env_type is None:
        notes.append('environment_type absent from the provenance record: recorded as OTHER')
    toolchain = {k: v for k, v in job.tools.items() if isinstance(v, dict) and 'tool' in v}
    return {'campaign_id': CAMPAIGN, 'experiment_id': env.condition, 'sut_id': env.sut, 'timestamp': stamp(run.started),
            'sut_provenance': {'ecosystem_id': env.sut, 'components': components}, 'environment_type': env_type or 'OTHER',
            'platform': platform_name, 'condition': env.condition, 'modality': MODALITY, 'attempt': env.attempt,
            'seed': None, 'outcome': outcome_obj, 'artifacts': arts, 'notes': run.scrub('; '.join(notes)), 'agent_role': AGENT_ROLE,
            'prompt_version': env.prompt_version, 'protocol_version': PROTOCOL_VERSION, 'run_id': run.run_id,
            'target_state_id': None, 'starting_state_id': None, 'establishment_mechanisms': None, 'reset_mechanisms': None,
            'behavior_class': behavior_class, 'related_evidence_ids': list(related_evidence), 'toolchain': toolchain,
            'environment': {'os': platform.platform(), 'runtime': f'python {platform.python_version()}'}}


def write_manifest(run, manifest):
    with open(os.path.join(run.out, 'run-manifest.json'), 'w', encoding='utf-8') as f:
        f.write(run.scrub(json.dumps(manifest, indent=2, ensure_ascii=False)))
