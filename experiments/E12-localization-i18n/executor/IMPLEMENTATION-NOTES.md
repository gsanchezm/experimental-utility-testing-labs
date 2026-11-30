# E12-localization-i18n executor: implementation notes (DRAFT, operation OP-PREP-E12, 2026-11-30 UTC)

Not frozen, not locked. These notes say what the implementation derives from, what it decides, what the locked configuration must contain for the measured gate to pass, and what is open. They are not a result and not a decision of the human research lead. No claim below is an observation of Chromium or of a running SUT-01 (the system under test, SUT, of E12) beyond what the cited source files show; the pinned source facts are those of experiments/E12-localization-i18n/source-reading-draft.md (commit 9ca37674d374e9303912e259641ee86baf3aabe1 of the SUT-01 repository, read with `git show`).

## 1. Derivation

The framework (job context, run, scrubber, evidence, manifest builder, attempt loop, the digest lock, the instance interface, the entry checks) is copied from the E10 executor and, through it, from E08, E11 and E05 (each campaign locks its own copy; nothing is imported from another campaign path at run time). `requirements.txt` carries the pins and hashes of the E03 and E09 route (decision E12-D-20: a separate E12 lock with the same pins; the E03 and E09 implementations are not touched). What is new in E12: the predicates (`predicates.py`, with the price normalizer), the cell classification (`classify.py`), the expected-outcomes file read by `config.py`, one api execution as the requests A0 to A3 (`sut01_api.py`), one web execution with the real market button (`sut01_web.py`), the environment verification (`verify.py`), and the one-condition-per-job semantics with 50 executions (`run.py`, `attempt.py`).

## 2. Choices made in the implementation (each is a decision E12-D-1 to E12-D-21 of manifests/campaign-execution-decisions-v30.yaml, or a harness fact)

1. **The market is chosen with the real market button.** The E03 and E09 web realizations seed client state; E12 measures the selection of the locale, so the login page's own button is pressed (E12-D-21). The market is chosen only at login in the pinned source (`setCountryCode` is called nowhere else), and the web client always sends `X-Language`.
2. **A fresh browser context per execution, one Chromium per job.** A context has its own cache, storage and cookies, so one execution cannot warm another. The context is the same on every cell (viewport 1280 x 800, locale en-US, time zone UTC, E12-D-13) so that no browser default can explain a locale outcome.
3. **Structure waits only.** An element attached, the network quiet for 500 ms; never a wait on an expected value. The catalog shows `catalog-loading` until its fetch ends and refetches when the language changes (source facts), so the structure wait and the settle check are what make a read meaningful; a read before them would be a harness defect, and a DRY_RUN is what shows it.
4. **Test ids carry the suffix `-desktop`** for the ids that pass through `tid()` at the configured viewport (frontend/src/hooks/useResponsive.js); the price and description ids do not. The realization parses `-desktop` and `-responsive` suffixes and ignores others.
5. **P-NAV is read before an item is added**, so the cart count is not in the label of the checkout link (the own text nodes of the element are read in any case).
6. **P-PRICE compares the numeric value and the number of fraction digits**, never the glyph or its position, because the rendered text depends on the ICU data of the browser. The normalizer decides the decimal separator from the shape of the number alone; its rules are fixed before the first run and are never changed after a DRY_RUN or a measured run.
7. **A1 (no `X-Language`) expects English for every market.** `GET /api/pizzas` declares `x_language: str = Header("en")` at the pinned commit (backend/routers/catalog.py:52), so the market-default-language fallback exists only in the web client and in a test-support route. The E01 record SUT01-EV-0027 (`expected_behavior`: JP and no `X-Language` give Japanese) therefore does not hold at that route; E01 is untouched and the finding is recorded in E12 only (decision E12-D-17, "Solo registrarlo en E12").
8. **No attribution is introduced.** A NOT_OBSERVED carries its failing predicate ids and no cause; the label is the `outcome_category` of the manifest and never changes a rate. Attribution to the SUT, the tooling or the environment follows only a recorded probe.
9. **The start boundary per surface** is written in campaign-configuration-draft.md, section 3g, for the confirmation of the human research lead in the START package: api, `GET /health` answers 200 and the login of the documented account returns a token (the login does not depend on the market); web, the api health answers 200, the web root loads and the login screen is attached. The market selection and the login that follows are the mechanism under test, so a login that does not reach `/catalog` is a NOT_OBSERVED with every catalog predicate reported, never an exclusion.
10. **Screenshots.** One catalog screenshot per web execution (CH a second one after the toggle) and, for a failed step, its test ids, DOM and a screenshot. There is no screenshot on the api conditions.
11. **No secret is registered beyond the documented account.** The password `pizza123` is the pair pre-filled by the login page of the pinned commit; it and every access token are redacted by the scrubber.
12. **Time budgets are PROVISIONAL.** The watchdog (180 s per api execution, 600 s per web execution) and the timeouts (navigation 30 s, action 15 s, settle 15 s, HTTP 30 s) are set from the durations of the DRY_RUN rounds before the START, never from any outcome and never from a value that the run would then need to pass. The ceiling of the measured job is 120 minutes in the workflow; at the watchdog value of 600 s the worst case of fifty web executions would be 500 minutes, so the ceiling and the watchdog are one decision of the human research lead, taken from the DRY_RUN durations and locked with the hash of the workflow file (gate G-9); a hosted job cannot exceed 360 minutes.
13. **`behavior_class` is `deterministic`** by source reading (backend/database.py `get_catalog` draws at random only for the behavior `a11y_glitch`, which no E12 account uses); the DRY_RUN rounds confirm or not, and the manifest carries the schema value only.
14. **The `-draft` file names are kept through the START** (the conditions file and the expected-outcomes file), so the hash of the last DRY_RUN is the hash locked at the START. Both files are inside the lock of `run-condition.sh`.

## 3. What the locked configuration must contain for the measured gate (the "Campaign configuration" section of experiments/E12-localization-i18n/README.md)

Every item is a literal needle of the gate script in .github/workflows/e12-measured-execution.yml; a START text that lacks one makes the gate fail closed. The needles are literal and case-sensitive, and several (`no hypothesis`, `no canonical scenario`, `N = 50`, the hashes) do not stand in the drafts today: the START text must add them verbatim. The column Source says where the fact comes from, not where the needle already stands. The START package lists them for the human research lead.

| Needle | Source |
|---|---|
| each of the ten condition ids | conditions-draft.json |
| `run-manifest.schema.v2.json` | schemas/ |
| the frozen prompt id `ORCHESTRATOR-E12-localization-i18n-v1` | prompts/frozen/ (a byte-identical copy of the working prompt, written once at the START) |
| the sha256 of `run-condition.sh` (the implementation hash) | the last DRY_RUN hash |
| `N = 50` | campaign-configuration-draft.md, section 3f |
| `no hypothesis` (and that every comparison is EXPLORATORY) | section 3h |
| `no canonical scenario` | section 3a |
| the sha256 of `conditions-draft.json` and of `expected-outcomes/expected-outcomes-draft.json` | the files at the START |
| the pinned commit of the SUT-01 `api` and `web` components (the same commit) and the pinned release where there is one | manifests/sut-manifest.yaml (the conditions file's `sut_pin.commit` must equal it) |
| the sha256 of `.github/workflows/e12-measured-execution.yml` (workflow revision) | the file at the START |
| the predicate logic version `e12-predicates-1` | executor/predicates.py |

Outside the README section the gate reads: the study manifest status IN_PROGRESS for E12-localization-i18n; exactly one change-log row with the README path and `campaign NOT_STARTED -> IN_PROGRESS` carrying the START id; `manifests/e12-campaign-start-v1.yaml` (class CAMPAIGN_START); the dispatch authorization (section 9 of README.md); `experiments/E12-localization-i18n/controlled-instance-status.yaml` with every condition CONTROLLED, VERIFIED on GitHub Actions, `reverification_required` false and environment type SELF_HOSTED; `tools.web_runner` of the toolchain manifest equal to the Playwright pin of the requirements and of `run.py`. A toolchain entry for the predicate logic is NOT gated: whether to write one is a decision of the human research lead (dry-run-plan-draft.md).

## 4. Open items that only a real run can close (DRY_RUN round 1; dry-run-plan-draft.md)

- Whether the web root, the login screen and the five market buttons are attached within the budgets on a GitHub-hosted runner, and whether the market button's pressed state is readable (`aria-pressed`).
- Whether the catalog settles (network quiet) before the reads, how long the refetch after the CH toggle takes, and whether any name or price is read before its refetch ends.
- Whether the rendered price strings of the pinned Chromium for `ar`, `ja` and `de-CH` are forms that the normalizer accepts. A refusal of the normalizer on a real rendered string is an expectation mismatch of the second kind (the triage rule): nothing is changed in the normalizer, the predicates or the expected values; the case is recorded and the human research lead decides.
- Whether `confirm-add-to-cart` detaches after the add, and whether `label-address` appears at `/checkout` with one item in the cart.
- Whether `GET /api/countries` equals `COUNTRY_CONFIG` of the pinned source on the listed fields (A0), and whether A1 and A2 answer as the source says for each market.
- The durations of an api execution and of a web execution (the watchdog and the job ceiling), the size of a screenshot, and the version strings of Python, Playwright, Chromium and Node.js of the runner image.
- Whether the SUT-01 api starts under Python 3.11 on the runner from `backend/requirements.txt` with no further environment (the provisioning steps are those of the E10 verified instance).

## 5. Known limits

- One account (`standard_user`) and the five markets of the application; no Android or iOS cell (decision E12-D-1; the mobile evidence SUT01-EV-0028 is not used here). The CH language toggle exists only for CH (`lang-de`, `lang-fr`); the right-to-left direction applies only to an authenticated `ar` session; the executor never logs out (a logout resets the language to `en`).
- The web client always sends `X-Language`, so the route default (no header) is observable only on the api (A1); the cross-surface rule reports it on its own.
- The expected values are read from the pinned SUT-01 source, so a mismatch measures the behavior of the application against its own source at that commit. They are pre-registered expectations, not evidence, until the measured run; E12 observations and the E01 level are separate evidence layers and are never combined.
- The glyph and the formatted price string are recorded and not asserted (ICU-dependent); a rendering that differs only in the glyph is OBSERVED.
- The locale selection controllability dependent variable (criterion E12-D-21: explicit selectable, implicit only, not available) is one value per ecosystem and surface, not a per-execution outcome; the five other ecosystems have recorded cells with reasons and no raw data.
- Nothing here measures load: one sequential client, no significant load.
