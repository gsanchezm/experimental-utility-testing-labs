# E12-localization-i18n: campaign configuration (skeleton)

**DRAFT-1 (2026-11-30).** Not locked, not started, not authorized. Nothing here starts, authorizes, or dispatches anything. The configuration is locked only at the campaign START under explicit human authorization (protocol/change-control-v1.md, section 7). Order follows experiments/README.md, "Common rules for all campaigns". Machine-readable mirror of section 3e: experiments/E12-localization-i18n/conditions-draft.json. Basis: experiments/E12-localization-i18n/design-brief-draft.md and experiments/E12-localization-i18n/source-reading-draft.md.

## 0. Decisions incorporated, and what is still open

E12-D-1 to E12-D-21 were **confirmed by the human research lead on 2026-11-30** as they stand (manifests/campaign-execution-decisions-v30.yaml, which also supersedes in part the earlier acceptance of E12-D-1 to E12-D-7 of manifests/campaign-execution-decisions-v19.yaml and the first answer on E12-D-17 of manifests/campaign-execution-decisions-v29.yaml, whose framing note corrects a statement about the E01 level). Confirmed decisions are still not a lock: the configuration is locked only at the campaign START.

| Id | Value | State |
|---|---|---|
| E12-D-1 | SUT-01 web and api only; no mobile cell | confirmed 2026-11-30 (v30) |
| E12-D-2 | markets MX, US, CH, JP, SA | confirmed 2026-11-30 (v30) |
| E12-D-3 | expected-outcome table built from the pinned source before the first run (experiments/E12-localization-i18n/expected-outcomes/) | confirmed 2026-11-30 (v30) |
| E12-D-4 | override case CH with French, the only one | confirmed 2026-11-30 (v30) |
| E12-D-5 | N = 50 per cell | confirmed 2026-11-30 (v30) |
| E12-D-6 | cross-surface consistency, web against api per market, under RQ4 | confirmed 2026-11-30 (v30) |
| E12-D-7 | E12 table separate from the E01 level | confirmed 2026-11-30 (v30) |
| E12-D-8 | account `standard_user` on every cell (the account of the E03 SUT-01 realization, experiments/E03-resetability/executor/README.md, section 4.1); no glitch account | confirmed 2026-11-30 (v30) |
| E12-D-9 | outcome per execution: OBSERVED when every predicate of the cell holds, NOT_OBSERVED when at least one fails (failing predicate ids recorded); a surface that cannot be reached is START_SURFACE_NOT_READY, excluded from the denominator and reported beside; no run excluded after the fact | confirmed 2026-11-30 (v30) |
| E12-D-10 | web predicate families P-LANG, P-DIR, P-NAV, P-NAMES, P-PRICE, P-CHECKOUT, and for CH P-TOGGLE (section 3e) | confirmed 2026-11-30 (v30) |
| E12-D-11 | api predicate families A0 (country list), A1 (no language header), A2 (market default language header), A3 (CH only, French header) | confirmed 2026-11-30 (v30) |
| E12-D-12 | A0 included: `GET /api/countries` needs no token and lists the per-market configuration | confirmed 2026-11-30 (v30) |
| E12-D-13 | browser: Playwright for Python 1.63.0 with its Chromium (manifests/toolchain-manifest.yaml, `tools.web_runner`), context locale en-US, timezone UTC, viewport 1280 x 800, so that no browser default can explain a locale outcome; the observed browser version is recorded per run | confirmed 2026-11-30 (v30) |
| E12-D-14 | a frozen dispatch-procedure prompt ORCHESTRATOR-E12-localization-i18n-v1 (working copy under prompts/working/), frozen at START, as for E02 to E11 | confirmed 2026-11-30 (v30) |
| E12-D-15 | run-manifest schema v2; environment_type SELF_HOSTED on a GitHub-hosted runner the study provisions; no PUBLIC_HOSTED instance | confirmed 2026-11-30 (v30) |
| E12-D-16 | no scenario mapping record, no cross-SUT comparison, no hypothesis label; every comparison EXPLORATORY; proportion observed with a Wilson 95% interval per cell | confirmed 2026-11-30 (v30) |
| E12-D-17 | the sentence of SUT01-EV-0027 (JP, no language header, Japanese) is registered in E12 only: A1 pre-registers English (source-reading-draft.md, section 1); no E01 record is edited and no correction record or unresolved entry is opened now | confirmed 2026-11-30 (v30) |
| E12-D-18 | every cell not executed gets a recorded cell with its reason, never a silent gap, with the E01 facts as they stand in the adjudicated matrix: SUT-02 and SUT-05 (Score 3) "not executed, scope and time"; SUT-03 (Score 1, SUT03-EV-0027 to -0029) and SUT-04 (Score 0, structural scope note OTHER_STRUCTURAL_REASON, single hardcoded date-format locale, SUT04-EV-0025 and -0026) and SUT-06 (Score 0, SUT06-EV-0028 and -0029, no structural scope note in the matrix) "no condition configured"; and for SUT-01 itself the android and ios cells "not executed, scope and time" (E12-D-1) | confirmed 2026-11-30 (v30) |
| E12-D-19 | one dispatch per condition, in a fixed order, 10 dispatches, 500 executions, attempt 1 only, one dispatch authorization for SUT-01 (protocol/agent-governance-v6.md, Section 3.7) | confirmed 2026-11-30 (v30) |
| E12-D-20 | an implementation lock of E12's own (the digests in its `run-condition.sh`), as for E09; the E03 lock stays untouched | confirmed 2026-11-30 (v30) |
| E12-D-21 | the dependent variable "locale selection controllability" of the README (explicit selectable / implicit only / not available; criteria TBD before freeze): one value per ecosystem and surface, with this criterion fixed before the first run: **explicit selectable** when the market is chosen by an explicit input (the login button on web, the `X-Country-Code` header on api) and the predicates that depend on it (A0 and A1 currency and prices, P-LANG, P-PRICE, P-CHECKOUT) hold in the cell; the language criterion is reported separately, because the api route default is English (E12-D-17) | confirmed 2026-11-30 (v30) |

Open before the START package (nothing here is a decision of this draft):

1. The DRAFT executor (experiments/E12-localization-i18n/executor/) and the two dispatch-only workflows `.github/workflows/e12-environment-verification.yml` and `.github/workflows/e12-measured-execution.yml` (CAMPAIGN-CI-WRITE-AUTH-01); the executor and both workflows exist as DRAFT since 2026-11-30 (the workflows lint clean locally and have not run on GitHub; the unit tests, the README and the notes are in the executor folder).
2. Non-measured DRY_RUN rounds of all ten conditions on GitHub Actions, until a round leaves no defect; the record experiments/E12-localization-i18n/controlled-instance-status.yaml (read by gate G-6 of the measured workflow; written fail-closed with every condition NOT_VERIFIED, and updated on 2026-11-30 from round 1, run 46511429764, to CONTROLLED and VERIFIED for the ten conditions, record manifests/e12-environment-verification-rounds-v1.yaml) is updated from the last round. DRY_RUN outputs never enter raw-data/.
3. The START itself: the lock of this record, the implementation hash, the freeze of the dispatch prompt, the order of conditions and executions, the location of the dispatch record, and the dispatch authorization for SUT-01. Each needs the human research lead's explicit approval. E12 adds no third-party tool (Playwright is already pinned in manifests/toolchain-manifest.yaml, `tools.web_runner`); whether the executor's own predicate version gets an entry, as the probe version of E08 does, is decided at the executor stage.

## 1. Run manifest and environment_type

- One run manifest per execution (condition x execution), schema schemas/run-manifest.schema.v2.json (E12-D-15), `actions[].outcome` mandatory by campaign convention. Schema sha256 recorded at START.
- environment_type SELF_HOSTED for every condition (experiments/E03-resetability/ci-cd-execution-model.md, section 6). LOCAL only for DEVELOPMENT, SYNTAX_VALIDATION, TOOL_QUALIFICATION, SMOKE, ENVIRONMENT_VERIFICATION or DRY_RUN classes, never measured.

## 2. Environment control

A locale choice is not a fault activation and changes no state that another run sees; the instance is still a controlled instance (protocol/study-design-v1.md, section 10.3), never PUBLIC_HOSTED. The study-level flag `controlled_instance_available` for SUT-01 stays null (section 10.5); the per-condition decision is the verification record of section 0, item 2.

## 3. Campaign configuration items

### 3a. Scenario mapping records

None (E12-D-16; source-reading-draft.md, V-4). Each ecosystem is compared with its own pre-registered expectations. A decision to compare across ecosystems would first need a FROZEN mapping record (protocol/equivalent-scenario-mapping-v1.md).

### 3b. Pinned SUT versions

| SUT | Surface | Repository | Commit | Release | Configured condition |
|---|---|---|---|---|---|
| SUT-01 | web and api | https://github.com/gsanchezm/OmniPizza | 9ca37674d374e9303912e259641ee86baf3aabe1 | none | yes (ten) |
| SUT-02, SUT-03, SUT-04, SUT-05, SUT-06 | | manifests/sut-manifest.yaml | | | no (E12-D-18) |

The expected outcomes are read from this commit and no other (Rule 3). Re-check against manifests/sut-manifest.yaml at START.

### 3c. Toolchain versions

Playwright for Python 1.63.0 and its Chromium, Python 3 of the runner (exact version recorded per run), runner image ubuntu-24.04 (version recorded per run). Hashed requirements: the E09 route (own lock, same pins), E12-D-20.

### 3d. Prompt versions

ORCHESTRATOR-E12-localization-i18n-v1, frozen at START (E12-D-14). `prompt_version` in the run manifest names it; the executor is code and not an agent.

### 3e. Conditions

Ten conditions, N = 50 each. Ids are candidates until the START. Expected values are not copied here; they live in experiments/E12-localization-i18n/expected-outcomes/expected-outcomes-draft.json, produced by derive_expected.py from the pinned source, hashed with this configuration at START.

| Condition id | Surface | Market | Default language | Predicates |
|---|---|---|---|---|
| E12-SUT01-API-MX, -US, -CH, -JP, -SA | api | MX, US, CH, JP, SA | es, en, de, ja, ar | A0, A1, A2; A3 for CH only |
| E12-SUT01-WEB-MX, -US, -CH, -JP, -SA | web | same | same | P-LANG, P-DIR, P-NAV, P-NAMES, P-PRICE, P-CHECKOUT; P-TOGGLE for CH only |

Behavior class: deterministic by source reading (backend/database.py `get_catalog` draws at random only for the behavior `a11y_glitch`, which no E12 account uses); confirmed or not by the DRY_RUN rounds, as E09 does for its control. Cells not executed: SUT-01 android and ios, "not executed, scope and time" (E12-D-1; mobile evidence SUT01-EV-0028).

Predicate definitions (each is true or false per execution; the cell outcome of E12-D-9 is their conjunction; a predicate that a surface cannot show would be recorded NOT_APPLICABLE with its reason and left out of the conjunction, and none is configured now):

- **A0** `GET /api/countries` (no token): the entry of the market equals COUNTRY_CONFIG on `currency`, `currency_symbol`, `required_fields`, `tip_field`, `decimal_places`, `languages`.
- **A1** `GET /api/pizzas` with token, `X-Country-Code` = market, no `X-Language`: response `currency` and every item `currency` and `currency_symbol` equal the market's; every item `price` equals the table value (12 items, `decimal_places` digits, JPY none); every `name` and `description` is English.
- **A2** the same with `X-Language` = the market's default language: prices as A1; every `name` and `description` in that language.
- **A3** (CH): `X-Language: fr`: French `name` and `description`, `currency` unchanged (CHF). The check reads the 6 items whose French name differs from the German one and, for all 12, the description.
- **P-LANG, P-DIR** after login with the market button: `html@lang` equals the language and `html@dir` is `rtl` for SA and `ltr` otherwise.
- **P-NAV** the four navigation labels equal the locale-file values for the language (`catalog`, `checkout`, `profile`, `logout`).
- **P-NAMES** the 12 item names on `/catalog` equal the table names for the language.
- **P-PRICE** for each of the 12 item prices, the numeric value read from the rendered text (digit shapes and separators normalized) equals the A2 price and the fraction digits equal `decimal_places`. The currency glyph and the exact formatted string depend on the ICU data of the browser and are recorded, not asserted.
- **P-CHECKOUT** after adding one item and opening `/checkout`: exactly the label test ids of the market are present with the locale-file text, and the other market label ids are absent.
- **P-TOGGLE** (CH): after `lang-fr`: `html@lang` fr, names and labels equal the French table values.
- **Cross-surface consistency (RQ4, E12-D-6):** per market, web names and price values against A2, reported as a separate proportion; A1 is reported on its own as the route default.

### 3f. Sample size

N = 50 per condition (protocol/repeatability-determinism-v1.md, section 3; no mobile cell, so the reduced N does not apply); 500 executions; attempt numbering, first attempt only, one dispatch per condition, no retry.

### 3g. Exclusion and attribution rules

- Denominator fixed before any data: executions of the condition that reached the surface (not START_SURFACE_NOT_READY). Executions that stop early are reported beside the results and never added to the denominator.
- **Start boundary per surface (START_SURFACE_NOT_READY; for the human research lead's confirmation in the START package).** api: `GET /health` answers 200 and the login of the documented account returns a token; the login does not depend on the market, so a failure there is outside the denominator. web: `GET /health` of the api answers 200, the web root loads and the login screen is attached; the market selection with the real market button and the login that follows are the mechanism under test (E12-D-21), so a login that does not reach `/catalog` after that selection is a NOT_OBSERVED with every catalog predicate reported, not an exclusion. Once the surface is reached, an element that is missing makes its predicate false.
- No run excluded after the fact. The expected values are never changed after a DRY_RUN or a measured run; a mismatch is a NOT_OBSERVED with its failing predicate ids, no cause inferred. Locators, waits and other realization details are different: a defect in them that a DRY_RUN finds is corrected before the START by a recorded correction (as for E09 and E10), and it never changes an expectation.
- Attribution: none introduced; a mismatch is attributed to the SUT, the tooling or the environment only through a recorded probe.

### 3h. Comparisons

No hypothesis covers E12 (protocol/statistical-analysis-plan-v1.md, section 4.3); every comparison is EXPLORATORY (SAP section 4.2). Per cell: proportion observed with its Wilson 95% interval and N (SAP section 3). No test beyond description, no ranking, no composite, no combination with the E01 level.

## 4. Scenario equivalence

Not required (section 3a).

## 5. Comparison classification

EXPLORATORY for every comparison (section 3h).

## 6. Setup effort

One provisioning record per SUT-01 controlled instance, descriptive (protocol/setup-effort-v2.md). Required Actions: not recorded.

## 7. Raw and derived data

- Raw, MEASURED only, after the ORCHESTRATOR import with digest verification: `raw-data/E12-localization-i18n/SUT-01/<run-id>/`: the run manifest (written last), the executor log, the api responses of each request (token redacted), the DOM facts read per predicate (`html@lang`, `html@dir`, labels, names, price texts), one screenshot of the catalog per web execution (CH takes a second one after the French toggle; a step that fails also leaves every data-testid of the page, the DOM and a screenshot), and the environment record (runner image, Chromium version, viewport, locale).
- Derived: a table of proportion observed per cell and the cross-surface proportion per market, by a named script with a version (derived-data/README.md; analysis/README.md); name and location set at START.
- The five other ecosystems: no raw data; their cells appear in the derived table with the reason (E12-D-18).

## 8. Identical rules for all ecosystems

The same rules apply to every SUT; an ecosystem without a configured condition has a recorded cell with its reason, not an omission. SUT-04 and SUT-06 are not penalized for narrow scope (Rule 11).

## 9. Repetition targets

N = 50 per condition (section 3f).

## 10. Analysis

protocol/statistical-analysis-plan-v1.md: section 3 (Wilson interval), section 5 (reporting, including "no data" with reason and the rule that E12 observations and the E01 level are separate evidence layers). Software versions of the analysis recorded at analysis time. The analysis is made only on a separate human instruction.

## 11. Tooling

No third-party tool is added; Playwright 1.63.0 is already pinned in manifests/toolchain-manifest.yaml (`tools.web_runner`). A tool entry is written only by the ORCHESTRATOR after explicit human approval, and only if the executor stage decides one is wanted (section 0, item 3).

## 12. Execution substrate

GitHub Actions only, under ORCHESTRATOR coordination (CAMPAIGN-CI-WRITE-AUTH-01). Workflows (DRAFT, written 2026-11-30, not yet run on GitHub): `e12-environment-verification.yml` (non-measured) and `e12-measured-execution.yml` (measured). Each measured dispatch needs its own approval inside the dispatch authorization, is recorded before it runs, is never re-run, is first attempt only, and runs from the default branch only. The repository is public for GitHub Actions to read the workflows.

## 13. Evidence classification

E01 evidence used for the mechanism: SUT01-EV-0026 (DOCUMENTED), SUT01-EV-0027 (SOURCE_VERIFIED; its `expected_behavior` sentence for the request without a language header does not hold at the pinned commit, E12-D-17), SUT01-EV-0028 (mobile, not used here); evidence of the other cells SUT02-EV-0020 and -0021, SUT05-EV-0013 to -0015, SUT04-EV-0025 and -0026. E12 observations are campaign observations under raw-data/; an evidence record they produce follows protocol/evidence-rules-v1.md. The expected values are pre-registered expectations, not evidence, until the measured run.
