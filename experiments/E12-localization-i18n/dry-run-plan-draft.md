# E12-localization-i18n: DRY_RUN plan (DRAFT-1, 2026-11-30 UTC)

**DRAFT. Nothing here dispatches, starts, authorizes or freezes anything.** A DRY_RUN is a non-measured verification: its bundles are reviewed, never imported into raw-data/ and never counted. Workflow: `.github/workflows/e12-environment-verification.yml` (dispatch-only). Executor: experiments/E12-localization-i18n/executor/. Conditions: conditions-draft.json (ten conditions: the markets MX, US, CH, JP and SA, each on the api and on the web, all on SUT-01, the system under test (SUT) of E12). Working basis: campaign-configuration-draft.md (sections 3, 3g and 8) and executor/IMPLEMENTATION-NOTES.md (section 4, the open items).

## 1. The triage rule (written BEFORE round 1, and never changed by what round 1 shows)

A DRY_RUN shows what the instrument records. It never chooses or changes an expected value, a predicate or the price normalizer. Every observation of a round is read as one of two kinds, and the kind is decided from the **step states, the readiness flags and the log**, never from whether a predicate is true or false and never from a wish for a result.

**Kind 1: a realization defect.** The harness or the provisioning did not do what it was written to do. Evidence, any one of: a job that failed or a check of the environment verification that did not pass; a manifest with status ERROR or ABORTED (START_SURFACE_NOT_READY, INTERRUPTED_<PHASE>, STUB_NO_BUNDLE); a step whose state is `failed` in `web-facts` or in the steps of `attempt-record.json` (a locator that did not match, a wait that timed out, a navigation that did not end); a **false readiness**: a read made before the state it reads was ready (the catalog read with fewer than 12 items while `catalog_ready` or the settle result says it had not finished, a read taken while `catalog-loading` was still shown, a checkout read before `label-address` was attached, a toggle read before the refetch ended), which the readiness flags and the timestamps of `executor.log` show; an instance that did not start from the pinned commit. Response: correct the realization (locator, wait, timeout, watchdog, provisioning) by a **recorded correction** (a commit with its reason, as for E09 and E10), re-embed the digests (`python3 -B tests/embed_digests.py` from `executor/`), which changes the implementation hash, and run a new round. Rounds under another hash do not count for the START.

**Kind 2: an expectation mismatch.** Every step is done, every readiness flag is true, the surface was reached and the predicates were evaluated, and at least one predicate is false, so the execution is NOT_OBSERVED with its failing predicate ids. Response: change **nothing** in the expected values, the predicates, the normalizer or the conditions; record the failing predicate ids with what was observed and what was expected in the round record; the human research lead decides what it means (it may be a finding about the SUT, and it is then reported as such). A normalizer refusal on a real rendered string (a price text that `parse_price_text` does not accept) is a kind 2, not a reason to extend the normalizer. A round is **never repeated** because of a kind 2, and a kind 2 never changes the implementation hash.

When the evidence does not settle which kind an observation is, it is kind 2 (nothing is changed) and the case is put to the human research lead with the evidence; a realization is corrected only on evidence that a step failed or that a read preceded its readiness. The behavior class is confirmed or not by the rounds: `deterministic` is by source reading, and a catalog that differs between two executions of one condition in a way that the source does not explain is recorded in the round record, not hidden.

## 2. What must be public first

GitHub Actions evaluates only the public repository (the agent-instructions file, "E03 CI/CD infrastructure"). The two workflows, the executor, `conditions-draft.json`, the expected-outcomes file, the working prompt `prompts/working/ORCHESTRATOR-E12-localization-i18n-v1.md` and the design drafts reach the public repository only through a public export (export v104 is the next one after v103; the canonical commits of the E12 preparation ride in it). Each export push needs the human research lead's yes to its exact line. The first export that carries the two new workflow files also shows whether GitHub accepts them (the validation workflow runs actionlint on every workflow and checks the run-script length limit of OP-CI-15; both were run locally on the two files before the commit: actionlint 1.7.7 and shellcheck 0.10.0 clean, the longest string that carries an expression far below the limit).

## 3. Round 1 (proposed)

| Input | Value |
|---|---|
| target | `all` (ten jobs, at most five at a time; each provisions its own fresh SUT-01 instance, the api and the web frontend, from the pinned commit) |
| executions | `3` (the check requires exactly this many run manifests per condition; `DRY_RUN_MAX` of the executor is 3) |
| executor_prompt_version | `ORCHESTRATOR-E12-localization-i18n-v1` (working copy; the workflow's gate requires it to exist) |
| executor_implementation_sha256 | sha256 of `experiments/E12-localization-i18n/executor/run-condition.sh` at the commit that is public at the dispatch (at the time of writing `7c8a1c72200c7779427bf2b56f174f1875218f4162d5ee6d8480f166c5444807`; recomputed at dispatch; it changes with any edit of an executor file, of requirements.txt or of either JSON input, because their digests are embedded) |
| dry_run | `true` |

The dispatch line is offered to the human research lead in its exact form, with the then-current hash, before it is made: `gh workflow run e12-environment-verification.yml -f target=all -f executions=3 -f executor_prompt_version=ORCHESTRATOR-E12-localization-i18n-v1 -f executor_implementation_sha256=<hash> -f dry_run=true`. One dispatch per round, no re-run. Each job runs the executor's environment verification first (record class ENVIRONMENT_VERIFICATION, its own instance file and output directory) and then the three DRY_RUN executions; the check step judges both after both have run.

## 4. What round 1 must show (the open items of executor/IMPLEMENTATION-NOTES.md, section 4)

1. **Reachability and the login screen**: the web root loads, the login screen and the five market buttons are attached within the budgets on a GitHub-hosted runner, and the pressed state of the market button is readable.
2. **Settle and refetch**: the catalog settles before the reads, how long the refetch after the CH toggle takes, and that no name or price is read before its refetch ended (the readiness flags of `web-facts`).
3. **The rendered price strings** of the pinned Chromium for `ar`, `ja` and `de-CH` and whether the normalizer accepts them (a refusal is a kind 2).
4. **The cart and checkout path**: `confirm-add-to-cart` detaches after the add, and `label-address` is attached at `/checkout` with one item in the cart.
5. **The api cells**: `GET /api/countries` against the listed fields of `COUNTRY_CONFIG` (A0), and A1, A2 and (CH) A3 as the source says for each market, including that A1 (no `X-Language`) is English for every market (decision E12-D-17).
6. **Durations and sizes**: the duration of an api execution and of a web execution (`duration_s` of the attempt records) for the watchdog and the job ceiling (section 6, item c), the size of a screenshot and of a bundle, and the projected size of 50 executions of each condition against the repository and export limits. No file is dropped in a DRY_RUN either.
7. **Versions**: Python, Playwright, Chromium and Node.js of the runner image, in the run manifests and in `runtime-environment.json`.
8. **Provisioning**: that the SUT-01 api starts under Python 3.11 from `backend/requirements.txt` with no further environment and that the web build and `vite preview` answer, as in the E10 verified instance.

## 5. After round 1

A red job is information, not a failure of the study: the bundle is uploaded with `if: always()`. The corrections are executor, workflow or provisioning changes (kind 1); each is a commit, a new public export and a new round. A further round is needed when a job is red for a defect of the harness, or when the implementation hash or a workflow changes. A round is never repeated because of a NOT_OBSERVED. The START needs a last round under the final implementation hash in which the environment verification verified and no execution of any of the ten conditions was ERROR or ABORTED and no step failed (ten of ten; kind 2 outcomes do not prevent it), because the `-draft` file names are kept through the START and the hash of the last DRY_RUN is then the hash locked at the START. After each round the record `manifests/e12-environment-verification-rounds-v1.yaml` (run id, hash, per condition the outcomes, the kind of each observation and its evidence) and the controlled-instance status (`experiments/E12-localization-i18n/controlled-instance-status.yaml`, VERIFIED only on the recorded result of a run) are written, as for E10. A START, the dispatch authorization (`E12-DISPATCH-SUT01-AUTH-01`, ten dispatches, 500 executions), the frozen prompt, the lock of the configuration and the freeze each need the human research lead's explicit approval.

## 6. Decisions that are the human research lead's (none is taken by this plan)

a. **Toolchain entry for the predicate logic** (`manifests/toolchain-manifest.yaml`): yes or no. It is written only after the explicit approval, and the measured gate does not read it (it checks that the configuration names `PREDICATE_VERSION`).
b. **The start boundary per surface** (campaign-configuration-draft.md, section 3g), for confirmation in the START package: which failures are outside the denominator (START_SURFACE_NOT_READY) and which are NOT_OBSERVED.
c. **The watchdog and the job ceiling**: 180 s per api execution and 600 s per web execution (provisional), the timeouts of the executor (navigation 30 s, action 15 s, settle 15 s, HTTP 30 s) and the 120-minute ceiling of the measured job (provisional). At the watchdog value the worst case of fifty web executions is 500 minutes and a hosted job cannot exceed 360, so the three are one decision, taken from the durations of the rounds before the START, never from an outcome, and locked with the hash of the measured workflow file.
d. **Keeping the `-draft` file names** of the two JSON inputs through the START (the last DRY_RUN hash is the START hash) or renaming them (one more round under the new hash).
e. **What a kind 2 outcome means**, case by case, when one occurs.
f. **Each public export push and each DRY_RUN dispatch**: the yes of the human research lead to its exact line.

## 7. Not done by a DRY_RUN

It measures nothing, imports nothing, records no entry in manifests/toolchain-manifest.yaml, changes no expected value, predicate or normalizer, and produces no proportion observed.
