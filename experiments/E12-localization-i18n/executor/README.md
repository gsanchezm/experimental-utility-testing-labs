# E12-localization-i18n executor -- DRAFT (operation OP-PREP-E12)

**DRAFT. Not frozen, not locked, not dispatched.** Nothing in this directory starts, configures, authorizes, or dispatches a campaign. Its measured workflow fails closed until the E12 campaign START, the locked "Campaign configuration" record, a dispatch authorization of the human research lead (protocol/agent-governance-v6.md, Section 3.7, FROZEN-PRE-DATA since 2026-11-06), a controlled-instance verification on GitHub Actions and the frozen dispatch prompt are all present. Working basis: experiments/E12-localization-i18n/design-brief-draft.md, campaign-configuration-draft.md and source-reading-draft.md; the conditions are in conditions-draft.json and every expected value is in expected-outcomes/expected-outcomes-draft.json (produced from the pinned source of SUT-01, the system under test (SUT) of E12, by expected-outcomes/derive_expected.py before any DRY_RUN). Deviations and open items: IMPLEMENTATION-NOTES.md (same folder).

| Field | Value |
|---|---|
| Campaign | E12-localization-i18n (experiments/E12-localization-i18n/README.md; status NOT_STARTED) |
| Modality | Localization / i18n (protocol/study-design-v1.md, section 7); api and web |
| Hypothesis | none: protocol/statistical-analysis-plan-v1.md, section 4.3 covers no hypothesis for E12, so every comparison is EXPLORATORY (campaign-configuration-draft.md, section 3h) |
| Assigned SUT | SUT-01 only, ten conditions (five markets MX, US, CH, JP, SA, each on the api and on the web); the cells of the other ecosystems are recorded with their reason and have no condition |
| Instrument | Python 3 (standard library HTTP client) for the api conditions; Playwright for Python 1.63.0 (manifests/toolchain-manifest.yaml, `tools.web_runner`), hash-pinned in requirements.txt, driving Chromium (the build that version installs, recorded per run) for the web conditions; the predicate logic is `executor/predicates.py` (version `e12-predicates-1`) |
| Entry point | run-condition.sh (bash), which verifies the embedded digests before anything else; `ENTRY_MODULE=executor.verify` runs the environment verification instead of a condition |

## 1. What one execution does, and what it never does

For one condition the job runs N = 50 executions one after the other on one shared instance (nothing is restarted: a locale choice and a catalog read change no state that another execution sees, the cart is client-side and no order is placed). Every execution uses the documented account `standard_user`.

**api condition** (`E12-SUT01-API-<market>`): the **starting-state check** (`GET /health` answers 200 and `POST /api/auth/login` returns an access token; otherwise START_SURFACE_NOT_READY, outside the denominator); the **method**, four requests in a fixed order, each recorded with the request headers actually sent (the headers are the independent variable): A0 `GET /api/countries` without token and market header; A1 `GET /api/pizzas` with the token and `X-Country-Code` of the market and no `X-Language`; A2 the same with `X-Language` set to the default language of the market; A3 (CH only) the same with `X-Language: fr`; the **classification** (predicates A0 to A3 against the expected-outcomes file).

**web condition** (`E12-SUT01-WEB-<market>`): the **starting-state check** (the api health answers 200, the web root loads and the login screen is attached); the **method**, in a fresh browser context (headless Chromium, viewport 1280 x 800, locale en-US, time zone UTC): username, password, the REAL market button of the login page, the login button, wait for `/catalog` (the E03 and E09 realizations inject client state instead; that would bypass the mechanism under test and is not used here); the catalog read (a structure wait, then `html@lang`, `html@dir`, the four navigation labels before any item is added, the 12 names, the 12 prices, the 12 descriptions recorded only, one screenshot); one item (`p01`) added through the customizer modal; the link to `/checkout`, a wait for `label-address` (screen-checkout also exists in the empty-cart branch, so a form-only element is the readiness signal) and the checkout labels; for CH only, the French toggle (`lang-fr`), then `html@lang`, the navigation and checkout labels, the catalog again for the names and a second screenshot; the **classification** (predicates P-LANG, P-DIR, P-NAV, P-NAMES, P-PRICE, P-CHECKOUT and, for CH, P-TOGGLE).

A wait is on structure (an element attached, the network quiet), never on an expected value. A step that fails is recorded (errors, and for a failed step every `data-testid` of the page, the DOM and a screenshot) and the later reads still run: a missing element makes its predicate false, it is not an exclusion. The executor never performs a Required Action (`actions` is absent), never retries, never intercepts or answers a request, never writes under `raw-data/` outside a measured workflow run, and never reads another campaign's or another SUT's output.

## 2. Conditions (candidate ids, not frozen until the configuration is locked)

| Condition id | Surface | Market | Default language | Currency (decimals) | Predicates |
|---|---|---|---|---|---|
| E12-SUT01-API-MX / -US / -JP / -SA | api | MX / US / JP / SA | es / en / ja / ar | MXN (2) / USD (2) / JPY (0) / SAR (2) | A0, A1, A2 |
| E12-SUT01-API-CH | api | CH | de | CHF (2) | A0, A1, A2, A3 |
| E12-SUT01-WEB-MX / -US / -JP / -SA | web | MX / US / JP / SA | es / en / ja / ar | MXN (2) / USD (2) / JPY (0) / SAR (2) | P-LANG, P-DIR, P-NAV, P-NAMES, P-PRICE, P-CHECKOUT |
| E12-SUT01-WEB-CH | web | CH | de | CHF (2) | the six above and P-TOGGLE |

The meaning of each predicate is the `predicate_families` entry of conditions-draft.json. P-PRICE compares the numeric value and the number of fraction digits of the rendered price, not the glyph or the formatted string (those are recorded, not asserted), because the rendered text depends on the ICU data of the browser; the normalizer (`parse_price_text`) decides the decimal separator from the shape of the number and never from the expected decimals. The cell outcome is the conjunction of its predicates. The cross-surface rule (RQ4) is per market: web P-NAMES and P-PRICE against A2, reported as a separate proportion, with A1 on its own as the route default.

## 3. Instance interface (instance.json)

Written before `run-condition.sh` runs, by the provisioning steps of the workflow (or by hand for a DEVELOPMENT run), and never modified on disk. Interface version 1 (the layout of experiments/E03-resetability/executor/README.md, section 6):

- `interface_version` 1, `sut_id` (SUT-01), `record_class` (equal to the `RECORD_CLASS` of the run: DRY_RUN, MEASURED_EXPERIMENT, ENVIRONMENT_VERIFICATION or DEVELOPMENT; the executor refuses a difference);
- `surfaces`: `api` at `http://127.0.0.1:8000` and `web` at `http://127.0.0.1:3000` (both are always provisioned, because the verified instance and the measured instance must be the same);
- `provisioning`: repository, `commit_sha`, `web_commit_sha`, `release` (null), `route` (how the instance was built), `asset`;
- `process` (the api only; recorded as evidence, never used for a restart): `pid`, `pgid`, `port`, `start_command`, `cwd`, `env`, `readiness_url`, `readiness_timeout_s`, `stop_timeout_s`;
- `logs`: the paths of the four SUT log files, whose tails are kept in the job's `sut-logs/`.

The environment verification (`executor.verify`) reads a second file of the same instance with `record_class` ENVIRONMENT_VERIFICATION (`instance-verification.json`, written by the verification workflow from `instance.json`), so no record class is ever mixed inside one file.

## 4. Outcome categories and the run status

| outcome_category | status | matches_expected | Meaning |
|---|---|---|---|
| OBSERVED | SUCCESS | true | every predicate of the cell holds |
| NOT_OBSERVED | FAILURE | false | the surface was reached and at least one predicate is false; the failing predicate ids are recorded and no cause is inferred (a recorded outcome, not an error) |
| START_SURFACE_NOT_READY | ABORTED | null | the surface was not reached (api health or login; web health, root or login screen); outside the denominator |
| INTERRUPTED_<PHASE> | ERROR | null | an exception of the harness or of the client, or the watchdog, inside starting-state, method or classification |
| STUB_NO_BUNDLE | ERROR | null | the bundle of an execution could not be completed; a stub is written |

The denominator of the proportion observed is OBSERVED plus NOT_OBSERVED (executions that reached the surface). The executor introduces no attribution (`attempt-record.json` carries `failing_predicates` and the `reason`, and no `attribution` field); a mismatch is attributed to the SUT, the tooling or the environment only through a later recorded probe. A predicate that a surface cannot show would be recorded NOT_APPLICABLE and left out of the conjunction; none is configured now.

## 5. Bundle, environment, and scrubber

- Bundle (`executions/<run_id>/` of the job's artifact; a measured run is imported as `raw-data/E12-localization-i18n/SUT-01/<run_id>/`, the path its run manifest lists; the artifact root holds `stdout.log`, `stderr.log`, `exit-status.txt`, `started-at.txt`, `finished-at.txt`, `duration-seconds.txt`, `condition-summary.json` (counts only), `sut-logs/` and the two provenance files): `run-manifest.json` (written last), `executor.log`, `attempt-record.json`, `tool-versions.json`, `ci-provenance.json`, `runtime-environment.json`, and `evidence/` with one numbered file per record: `instance`, every api request and response with the headers sent (the token redacted), for a web execution `web-facts` (the raw reads: `html@lang`, `html@dir`, labels, names, prices, descriptions, step states, errors), `predicates` (the version of the predicate logic and the per-predicate result with its detail), the catalog screenshot (one per web execution, CH a second after the toggle) and, for a failed step, its `testids`, `dom` and `screenshot`.
- The scrubber replaces the password of the account, every access token, host paths and private network addresses before any text file is kept. PNG files are written as the browser produced them.

## 6. Run manifest (schemas/run-manifest.schema.v2.json)

`campaign_id` E12-localization-i18n; `experiment_id` and `condition` the condition id; `sut_id` SUT-01; `platform` api or web (the surface of the condition); `modality` "Localization / i18n"; `attempt`; `outcome` {status, expected, observed, matches_expected, outcome_category}; `behavior_class` deterministic (by source reading; the DRY_RUN rounds confirm or not, and the manifest carries the schema value); `target_state_id`, `starting_state_id`, `establishment_mechanisms` and `reset_mechanisms` null; `seed` null; no `actions`, no `scenario`; `agent_role` ORCHESTRATOR; `prompt_version` the frozen executor prompt id; `protocol_version` v1; `toolchain` (executor_runtime, scripting_runtime, api_client, and for web web_runner and browser, each with a version observed in the run); `sut_provenance` (the components with repository and commit, read from the CI provenance record and cross-checked against manifests/sut-manifest.yaml); `related_evidence_ids` the E01 evidence of the mechanism. tests/test_realizations.py and test_classify_run.py check the manifests against a subset of the schema.

## 7. Implementation integrity (the E03 lock mechanism, with its own digests)

`run-condition.sh` embeds the sha256 of every `executor/executor/*.py` file, of `requirements.txt` and of the two JSON inputs of the campaign (`../conditions-draft.json` and `../expected-outcomes/expected-outcomes-draft.json`), verifies them, and refuses any unlisted Python file under `executor/executor/`, before anything else. The digests are computed by `tests/embed_digests.py` (run it from `executor/` as `python3 -B tests/embed_digests.py` after every edit of an executor file or of either JSON file); they are not typed. `tests/test_digests.py` re-checks them independently. The `tests/` directory is not in the lock. The file names with `-draft` are KEPT through the START, so the hash of the last DRY_RUN is the hash locked at the START (an edit after the last DRY_RUN needs a new DRY_RUN). The gate of the measured workflow locks the single hash of `run-condition.sh`, which covers the whole implementation, and checks that the Playwright pin of requirements.txt, `PLAYWRIGHT_PIN` of `executor/run.py` and `tools.web_runner` of the toolchain manifest are equal, and that the locked configuration names `PREDICATE_VERSION`.

## 8. Tests (static; run on any Python 3, no browser, no SUT)

Run from `tests/`: `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s . -p 'test_*.py'` (103 tests; set `PYTHONPATH` to a PyYAML copy when the interpreter has none, and put actionlint and shellcheck on `PATH`: without them the lint test is skipped, and a skip is not a pass). Never leave a `__pycache__` under this campaign.

| File | What it checks |
|---|---|
| test_predicates.py (29) | the price normalizer (plain, Swiss, German dot-grouped, yen, Arabic-Indic forms, glyph position, fraction digits counted, refused inputs, decimals never taken from the expected value) and every api and web predicate against a perfect observation and one mutation each (A0 to A3, P-LANG, P-DIR, P-NAV, P-NAMES, P-PRICE, P-CHECKOUT, P-TOGGLE), the rule that empty facts give false predicates and never an exception, and the refusal of an unknown predicate |
| test_realizations.py (20) | the api realization against a fake api over real HTTP (every condition observed against a correct api, the fixed order of the requests and the headers actually sent, an api that ignores the language header, wrong prices, a health failure and a login without a token as START_SURFACE_NOT_READY, an interruption of the harness, the stub path, numbered per-execution bundles, no secret in a kept file) and the web realization against a fake page (every condition observed, the real market button, the checkout reached without placing an order, the CH toggle and a toggle that does not switch the language, a missing locator with the later reads still running, a missing login screen, a failed login, test-id suffix parsing) |
| test_classify_run.py (9) | the conjunction, the phases and labels, the denominator, the manifest statuses against the schema, a valid DRY_RUN, the refusals of the entry point, a measured run inside the workflow executing the whole N, a web condition needing the pinned Playwright, the schema subset of the local validator |
| test_config.py (7) | the real files pass the check; ten conditions, five markets, two surfaces, N = 50; the manifest values of the conditions are schema values; the browser context of decision E12-D-13; the expected table is complete; a pair that disagrees and an unknown condition are refused |
| test_digests.py (4) | every listed digest matches its file; the listed set equals the Python files plus requirements.txt plus the two inputs; the entry point is not listed in its own block and reads no other file than the listed inputs |
| test_verify.py (7) | `executor.verify` against the fake api and the fake page: a correct instance verifies with eight checks and exit status 0, no run manifest is written, no token or password reaches the record, a health that is down, a login without a token and a missing login screen do not verify (exit status 1), any other record class is refused (exit status 2, no record) |
| test_workflows.py (27) | the structure of the two workflows (dispatch-only, read-only, the shared SUT-01 provisioning steps, no leftover of another campaign, no run script that carries an expression), actionlint and shellcheck when available, the fail-closed state of controlled-instance-status.yaml, and the two gate scripts executed against the repository |

Not tested here: the behavior of the browser, the rendering of the pages and their ICU-dependent strings, the live SUT-01, and the durations. The first real evidence of these is an environment-verification DRY_RUN (section 10).

## 9. Dispatch authorization record (governance v6, Section 3.7) -- the fields the gate reads

The human research lead issues the record; no agent writes it as an authorization. The gate reads `manifests/e12-dispatch-authorization-sut01-v*.yaml` (class `E12_DISPATCH_AUTHORIZATION`) and matches `authorization_id` to the dispatch input. Required fields: `authorization_id`, `authorization_date`, `issued_by` (`human research lead`), `status` (ISSUED), `record_validity` (VALID), `dispatch_eligibility` (ELIGIBLE), `revoked` (false), `assigned_sut` (SUT-01), `conditions` (the ten conditions), `n_executions` (50), `attempt` (1), `campaign_start_authorization_id`, and `frozen_inputs` with `executor_implementation_sha256` and `executor_prompt_sha256` (the SHA-256 of the frozen prompt file). A further attempt needs a record `manifests/e12-further-attempt-approval-sut01-v*.yaml` of class `E12_FURTHER_ATTEMPT_APPROVAL` (gate G-E12-A2). The START record is `manifests/e12-campaign-start-v1.yaml` (class `CAMPAIGN_START`).

## 10. Environment verification and DRY_RUN

`.github/workflows/e12-environment-verification.yml` (dispatch-only, manual) provisions SUT-01 (api and web) from the pinned commit on a GitHub-hosted runner, one job per condition, writes `instance.json` with record class DRY_RUN, runs the environment verification of the executor (`executor.verify`, record class ENVIRONMENT_VERIFICATION: the instance interface, the two JSON inputs, the api health, the country list, the login, one catalog read, Chromium, and the login screen with the five market buttons; no run manifest) and then this executor for two or three executions per condition (never fifty). The check step fails the job on a verification that does not verify, a missing manifest or attempt record, or an ERROR or ABORTED outcome, and prints a NOT_OBSERVED with its failing predicate ids without failing. Its bundles are labeled DRY_RUN and are never imported, never measured and never a source for an expectation. The plan of the rounds and the rule for reading their outcomes are in experiments/E12-localization-i18n/dry-run-plan-draft.md (written before the first round).
