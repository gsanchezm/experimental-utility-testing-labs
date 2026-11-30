#!/usr/bin/env node
'use strict';
/*
 * analysis/h5-analysis/compute-h5-e10.js
 *
 * H5 analysis, visual contribution (E10) only, for study EUS-2026-001, campaign E10-visual (FROZEN, 200 imported bundles in 4 conditions).
 * It implements, and nothing beyond, the descriptive procedure that the campaign configuration locked at the START
 * (experiments/E10-visual/README.md, "Campaign configuration": "Identity and START", "Conditions", "Metrics, rules, categories" and
 * "Order, records, reporting"; the conditions file experiments/E10-visual/conditions-draft.json) and
 * protocol/statistical-analysis-plan-v1.md, section 3 (Wilson 95% interval for every reported proportion), section 4.3 (H5 row: "Number of
 * controlled non-functional ground-truth conditions per ecosystem", method "Descriptive count comparison; detection rates per condition are
 * reported per Section 5") and section 5 (point estimate, interval, N, classification; "no data" with its reason, never zero).
 *
 * Pre-registered rules applied here (fixed by the configuration before any data):
 *   - Denominators (E10-D-18, fixed before any data): the detection proportion of a condition is the number of DETECTED executions over the
 *     number of executions that are valid measurements (DETECTED or NOT_DETECTED); every INCONCLUSIVE_, START_, INTERRUPTED_ and STUB_NO_BUNDLE
 *     execution is reported with its count and its attribution and sits outside that denominator. The false-positive proportion is the number
 *     of executions whose baseline-against-baseline record is true over the number of executions that have such a record, whatever the category
 *     of the comparison with State B. All N = 50 executions of a condition appear in the table of counts. No minimum number of valid executions
 *     is invented.
 *   - Every reported proportion carries its Wilson 95% interval, no continuity correction (z = 1.959963984540054, the repository convention of
 *     analysis/h3-analysis/h3-metrics.js, which this script requires and does not modify). The configuration says only that the pixel ratios
 *     are descriptive; their summary form is a choice of this script (below).
 *   - A recorded outcome, whatever its category, is data: a NOT_DETECTED is a valid outcome, the expectation of the configuration is not
 *     changed (E10-D-9 to E10-D-12), and no cause is inferred.
 *   - H5 count unit (E10-D-2): each configured ground-truth condition counts once, whatever its detection result; the baseline-against-baseline
 *     controls do not count. The count is taken from the conditions file (the distinct condition_id with h5_counted true of each ecosystem),
 *     never from the outcomes. SUT-04, SUT-05 and SUT-06 have no condition (E10-D-1): no data, no ground-truth condition available, count
 *     null (the configuration assigns them no count, so none is invented). The classification of each comparison is written below from the
 *     configuration and never derived from the data (analysis/README.md, rule 9). No Fisher table, risk difference, test, p-value, ranking,
 *     composite or support / non-support criterion is formed (none is frozen for H5). The result never edits or restates an E01 score (E10-D-8).
 *   - A near-certain result is stated as controllability evidence of the ground-truth condition and of the measurement, never as discriminating
 *     power (campaign configuration, "Order, records, reporting").
 *   - The H5 variable of the plan spans E08, E09, E10 and E11; this script covers the E10 contribution only, says so in its output, and does not
 *     add it to the other contributions (derived-data/h5-analysis/H5-e08-result.json, H5-e09-result.json, H5-e11-result.json).
 *
 * Chosen at analysis time, with the outcomes known (the category counts of the freeze record, manifests/e10-campaign-freeze-v1.yaml, were known
 * when this script was written; the configuration does not name these two items): (1) the summary form of the pixel ratios, namely the count,
 * median, minimum and maximum of R of A against B, of the lowest r(e) of the elements of a view, and of R of A against A2, per view; (2) the
 * per-view tally of the detected flag, reported as a plain count of the views with status OK that are detected, with no proportion and no
 * interval, because the configuration names the per-condition proportions as the reported ones. Neither item enters a proportion, the H5 count,
 * or any decision.
 *
 * The category recorded in each run manifest is compared with the one derived here from the detection evidence file of the bundle with the
 * rule and the precedence of the executor (experiments/E10-visual/executor/executor/classify.py: a view that is not OK makes the execution
 * inconclusive, the strongest of READY, DIMENSION, EXTERNAL, NO_ELEMENT first; otherwise DETECTED when every view is detected, else
 * NOT_DETECTED), and with the category of the attempt record and of the condition summary. The detection of each view is recomputed from the
 * pixel counts of its comparison files (R = differing over compared; r(e) = differing over pixels of the region; detected when R >= T_R and
 * every r(e) >= T_e; false positive when R of A against A2 >= T_R) and from the thresholds of the conditions file, and compared with the flags
 * the executor recorded. The sha256 of each file read is checked against the one listed in the run manifest. Any disagreement is listed and
 * makes the script exit non-zero. Nothing is interpreted: the output is counts, proportions, intervals and descriptive summaries of recorded
 * fields.
 *
 * Fails loudly on: pins that are not set; a raw-data tree that differs from the pinned tree of the freeze commit or has uncommitted changes; a
 * Campaign configuration section that differs from the pinned digest (at HEAD and at the START commit); a conditions file that differs from its
 * pinned digest; the calibration record that differs from its pinned digest; the pure core changed or uncommitted; E10 not FROZEN in the study
 * manifest; a set of run or job directories that is not the expected one (50 runs per condition at attempt 1, one job directory per condition);
 * a run manifest, attempt record or condition summary that disagrees with the directory name, the condition, the category or the attribution;
 * a job provenance record whose condition, SUT, attempt, GitHub run attempt, implementation hash or calibration hash disagrees with the locked
 * one; a file whose sha256 differs from the one listed in its run manifest; any violation of the consistency checks of evaluate().
 *
 * Usage: node analysis/h5-analysis/compute-h5-e10.js [--check]    (--check recomputes and compares with the files on disk; writes nothing)
 * Runtime: Node.js (manifests/toolchain-manifest.yaml, scripting_runtime). Standard library only; no third-party dependency.
 */

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { execFileSync } = require('child_process');
const core = require('../h3-analysis/h3-metrics.js');

const REPO = path.resolve(__dirname, '..', '..');
const RAW = 'raw-data/E10-visual';
const OUT_JSON = 'derived-data/h5-analysis/H5-e10-result.json';
const OUT_CSV = 'derived-data/E10-visual/outcomes-per-attempt.csv';
const README = 'experiments/E10-visual/README.md';
const CONDITIONS = 'experiments/E10-visual/conditions-draft.json';
const CALIBRATION = 'manifests/e10-calibration-v2.yaml';
// Pins: from the recorded START and freeze records (manifests/e10-campaign-start-v1.yaml, manifests/e10-campaign-freeze-v1.yaml).
const START_COMMIT = 'b63090ac94aa7c8f7c049bbb1a1617db22ea4f26';                  // the E10 campaign START commit (E10-START-AUTH-01)
const FREEZE_COMMIT = 'ad864ee2bbc73c6bb046f6d83c0de7ac9d51869a';                 // the E10 campaign freeze commit (E10-FREEZE-AUTH-01)
const RAW_TREE = '666831f1338aaeaa39c74c42a4f9778b0f072d68';                       // git tree of raw-data/E10-visual at the freeze commit
const CONFIG_SHA256 = 'bf7cd6179bd2bb1dbde78381b7555463c97eb274cc76546b0bd13d27716cb62d';       // sha256 of the Campaign configuration section of the E10 README (heading to end of file), equal at the START commit and at HEAD
const CONDITIONS_SHA256 = '5acab6992ad8a1f54920109c2e0c9350d65b66880f6b7ec21900b2f686c6642f';   // sha256 of the conditions file
const CALIBRATION_SHA256 = '491cb865a2f85827cf3d21f6cd9c46492cf429a2abff1a5a80250d25f60b74b1';  // sha256 of the calibration record (also the calibration_record_sha256 of every job provenance)
const CORE_BLOB = '72b1f74949cc76ce907ca2a162e5d5fbd28ef6a0';                      // git blob of the pure core, unchanged since the E05 analysis
const IMPLEMENTATION_SHA256 = 'ac56ac6549b5bb478b584cc17efca415b2c8a9dcd9730cdc2621094c0776a0e0';   // executor implementation hash locked at the START (README, Prompt version and implementation)
const WILSON_Z = 1.959963984540054;   // 95 percent, the repository convention
const N = 50;
const RATIO_EPS = 1e-12;              // tolerance of the recomputation of a ratio from its two integer counts
const VALID_CATEGORIES = ['DETECTED', 'NOT_DETECTED'];                              // the valid measurements (E10-D-18)
// the strongest non-OK view status decides the label of the execution (executor classify.py: VIEW_PRIORITY and VIEW_LABEL)
const VIEW_PRIORITY = ['READY', 'DIMENSION', 'EXTERNAL', 'NO_ELEMENT'];
const VIEW_LABEL = { READY: 'INCONCLUSIVE_READY_SIGNAL_MISSING', DIMENSION: 'INCONCLUSIVE_CAPTURE_DIMENSION_MISMATCH', EXTERNAL: 'INCONCLUSIVE_EXTERNAL_IMAGE_NOT_LOADED', NO_ELEMENT: 'INCONCLUSIVE_READY_SIGNAL_MISSING' };
const EXTERNAL_CATEGORY = 'INCONCLUSIVE_EXTERNAL_IMAGE_NOT_LOADED';
// the workflow outcome status and the phase of a category (executor classify.py: OUTCOME_STATUS and PHASE_BY_PREFIX)
const PHASE_BY_PREFIX = [['START_', 'START'], ['INCONCLUSIVE_', 'METHOD'], ['INTERRUPTED_', 'INTERRUPTED'], ['STUB_', 'STUB']];
const OUTCOME_STATUS = { DETECTED: 'SUCCESS', NOT_DETECTED: 'FAILURE', START: 'ABORTED', METHOD: 'INCONCLUSIVE', INTERRUPTED: 'ERROR', STUB: 'ERROR' };

const sha = (buf) => crypto.createHash('sha256').update(buf).digest('hex');
const fail = (m) => { console.error('FAIL: ' + m); process.exit(2); };
const readJson = (p) => JSON.parse(fs.readFileSync(p, 'utf8'));
const csvCell = (v) => {
  const s = v === null || v === undefined ? '' : typeof v === 'string' ? v : JSON.stringify(v);
  return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
};
const tally = (arr, f) => arr.reduce((o, r) => { const k = f(r); o[k] = (o[k] || 0) + 1; return o; }, {});
const sortedObject = (o) => Object.fromEntries(Object.keys(o).sort().map((k) => [k, o[k]]));
const isNum = (v) => typeof v === 'number' && Number.isFinite(v);
const closeTo = (a, b) => isNum(a) && isNum(b) && Math.abs(a - b) <= RATIO_EPS;
const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

// ---- the classification of the comparisons, written from the configuration (never derived from the data) ------------------------
const CLASSIFICATION = 'CONFIRMATORY (H5), descriptive count comparison, SUT-01 versus SUT-02 and SUT-01 versus SUT-03 (written from the E10 campaign configuration, subsection Identity and START, which names the hypothesis label H5 and the two pairs, and from protocol/statistical-analysis-plan-v1.md, section 4.2, which classifies a comparison that tests H5 as CONFIRMATORY; never derived from the data)';
const NO_CONDITION_REASON = {
  'SUT-04': 'no data: no ground-truth condition available (no condition configured, E10-D-1; the E01 record of this ecosystem has no controlled visual perturbation); the frozen configuration assigns no count to this ecosystem, so none is invented',
  'SUT-05': 'no data: no ground-truth condition available (no condition configured, E10-D-1; the E01 record of this ecosystem has no controlled visual perturbation); the frozen configuration assigns no count to this ecosystem, so none is invented',
  'SUT-06': 'no data: no ground-truth condition available (no condition configured, E10-D-1; the E01 record of this ecosystem has no controlled visual perturbation); the frozen configuration assigns no count to this ecosystem, so none is invented'
};
const COMPARISON_TEXT = 'CONFIRMATORY (H5), descriptive count comparison on the E10 contribution: the two counts are side by side in the table of counts; the conditions compare different pages and states of different ecosystems (no canonical scenario and no mapping record: E10 compares per ecosystem), so no pairwise detection comparison, Fisher table or risk difference is formed';
const COMPARISONS = { 'SUT-01 vs SUT-02': COMPARISON_TEXT, 'SUT-01 vs SUT-03': COMPARISON_TEXT };
const LIMITS = 'Limits recorded in the campaign configuration ("Conditions", "One execution" and "Metrics, rules, categories"): (1) one desktop viewport of 1280 x 900 CSS pixels and viewport screenshots only (E10-D-4, E10-D-17); (2) a view is detected only when R is at least T_R and every considered element reaches T_e, so a perturbation whose pixels change less than 1 % of an element\'s region is not detected however real it is, and the floors and the factor 2 of the thresholds are judgments fixed before any capture, not derived from data (E10-D-14); (3) E10-SUT01-WEB-PROBLEM depends on the hosts upload.wikimedia.org and broken-image-url.com, outside the evaluated version (SUT01-EV-0020), and an execution whose State A has an expected image that did not load is INCONCLUSIVE_EXTERNAL_IMAGE_NOT_LOADED, never a non-detection (E10-D-12); (4) E10-SUT02-WEB-VISUAL may be NOT_DETECTED in every execution because of its weakest element, the two icons rotated by 3 degrees (the views, the elements and the floors are not changed after a DRY_RUN, E10-D-9, E10-D-14); (5) E10-SUT03-WEB-SHIFT compares the same page before and after its 4000 ms mutation and expects #shift-target, the element that the mechanism of SUT03-EV-0012 names as mutated, while the E08 observation that #target-text does not move on the same page was known and is disclosed (E10-D-10, E10-D-11).';

// ---- pure functions (no file is read) ------------------------------------------------------------------------------------------
/** Median of an array of numbers (the mean of the two middle values for an even count); null for an empty array. */
function median(values) {
  if (!values.length) return null;
  const s = values.slice().sort((a, b) => a - b);
  const mid = s.length >> 1;
  return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
}

/** The descriptive summary of a list of recorded values: its count, median, minimum and maximum (null when the list is empty). */
function describe(values) {
  if (!values.length) return { n: 0, median: null, min: null, max: null };
  return { n: values.length, median: median(values), min: Math.min(...values), max: Math.max(...values) };
}

/** The phase of a category label (executor classify.py). */
function phaseOf(label) {
  if (label === 'DETECTED' || label === 'NOT_DETECTED') return 'METHOD';
  for (const [prefix, name] of PHASE_BY_PREFIX) if (label.startsWith(prefix)) return name;
  return 'METHOD';
}

/** The workflow outcome status that belongs to a category label (executor classify.py: OUTCOME_STATUS). */
function statusOf(label) { return OUTCOME_STATUS[label] || OUTCOME_STATUS[phaseOf(label)]; }

/** The category that the detection evidence of one execution decides, by the rule and the precedence of the executor, read from the recorded
 *  statuses and detected flags of its views; null when it cannot be derived. */
function deriveCategory(detection) {
  if (!detection || typeof detection !== 'object' || !Array.isArray(detection.views) || detection.views.length === 0) return null;
  const known = ['OK'].concat(VIEW_PRIORITY);
  if (detection.views.some((v) => !v || !known.includes(v.status))) return null;
  const bad = detection.views.map((v) => v.status).filter((s) => s !== 'OK');
  if (bad.length) { const worst = VIEW_PRIORITY.find((s) => bad.includes(s)); return VIEW_LABEL[worst]; }
  if (!detection.views.every((v) => typeof v.detected === 'boolean')) return null;
  return detection.views.every((v) => v.detected === true) ? 'DETECTED' : 'NOT_DETECTED';
}

/** The lowest r(e) over the elements of the A-against-B comparison of a view, or null when it has none. */
function lowestElementRatio(view) {
  const els = view && view.ab && Array.isArray(view.ab.elements) ? view.ab.elements.map((e) => e.r).filter(isNum) : [];
  return els.length ? Math.min(...els) : null;
}

/** The violations of one view of one execution, against the thresholds of its condition and the view of the conditions file. Pure. */
function checkView(runId, condView, thr, v) {
  const out = [];
  const tag = `${runId} view ${condView.view_id}`;
  if (!['OK'].concat(VIEW_PRIORITY).includes(v.status)) { out.push(`${tag}: status ${v.status} is not a declared view status`); return out; }
  if (v.status === 'OK') {
    if (!isNum(v.R_AB) || typeof v.detected !== 'boolean') { out.push(`${tag}: a view with status OK has no R_AB or no detected flag`); return out; }
    if (!v.ab) { out.push(`${tag}: no A-against-B comparison record for a view with status OK`); return out; }
    if (!isNum(v.ab.compared) || v.ab.compared <= 0 || !closeTo(v.ab.differing / v.ab.compared, v.ab.ratio)) out.push(`${tag}: the A-against-B ratio is not differing over compared`);
    if (!closeTo(v.R_AB, v.ab.ratio)) out.push(`${tag}: R_AB of the detection evidence differs from the ratio of its comparison file`);
    if (!closeTo(v.ab.T_R, thr.T_R) || !closeTo(v.ab.T_e, thr.T_e)) out.push(`${tag}: the thresholds of the A-against-B comparison are not the ones of the conditions file`);
    const declared = Array.from(new Set((condView.expected_elements || []).map((e) => e.group))).sort();
    const found = Array.from(new Set((v.ab.elements || []).map((e) => e.group))).sort();
    if (JSON.stringify(declared) !== JSON.stringify(found)) out.push(`${tag}: the element groups of the comparison (${found.join(',')}) are not the declared groups (${declared.join(',')})`);
    if (Array.isArray(v.groups_without_element) && v.groups_without_element.length) out.push(`${tag}: a view with status OK lists groups without an element`);
    if (Array.isArray(v.external_images_not_loaded) && v.external_images_not_loaded.length) out.push(`${tag}: a view with status OK lists images that did not load`);
    for (const e of v.ab.elements || []) {
      if (e.pixels > 0 && !closeTo(e.differing / e.pixels, e.r)) out.push(`${tag}: r(e) of ${e.group} ${e.index} is not differing over pixels`);
      if (typeof e.detected !== 'boolean' || e.detected !== (e.r >= thr.T_e)) out.push(`${tag}: the detected flag of ${e.group} ${e.index} disagrees with r(e) against T_e`);
    }
    const recomputed = v.R_AB >= thr.T_R && (v.ab.elements || []).length > 0 && (v.ab.elements || []).every((e) => e.r >= thr.T_e);
    if (v.detected !== recomputed) out.push(`${tag}: the recorded detected flag (${v.detected}) disagrees with the recomputation from R and r(e) (${recomputed})`);
    if (typeof v.ab.detected === 'boolean' && v.ab.detected !== v.detected) out.push(`${tag}: the detected flag of the comparison file disagrees with the one of the detection evidence`);
  } else {
    if (v.detected !== null && v.detected !== undefined) out.push(`${tag}: a view that is not OK carries a detected flag`);
    if (v.status === 'EXTERNAL' && !(Array.isArray(v.external_images_not_loaded) && v.external_images_not_loaded.length)) out.push(`${tag}: status EXTERNAL without a listed image that did not load`);
    if (v.status === 'NO_ELEMENT' && !(Array.isArray(v.groups_without_element) && v.groups_without_element.length)) out.push(`${tag}: status NO_ELEMENT without a listed group`);
  }
  // the baseline-against-baseline record of a view needs only A and A2
  if (isNum(v.R_AA2)) {
    if (typeof v.false_positive !== 'boolean' || v.false_positive !== (v.R_AA2 >= thr.T_R)) out.push(`${tag}: the false-positive flag disagrees with R of A against A2 against T_R`);
    if (!v.aa2) out.push(`${tag}: R_AA2 without an A-against-A2 comparison record`);
    else {
      if (!isNum(v.aa2.compared) || v.aa2.compared <= 0 || !closeTo(v.aa2.differing / v.aa2.compared, v.aa2.ratio)) out.push(`${tag}: the A-against-A2 ratio is not differing over compared`);
      if (!closeTo(v.R_AA2, v.aa2.ratio)) out.push(`${tag}: R_AA2 of the detection evidence differs from the ratio of its comparison file`);
      if (!closeTo(v.aa2.T_R, thr.T_R)) out.push(`${tag}: the T_R of the A-against-A2 comparison is not the one of the conditions file`);
    }
  } else if (v.false_positive !== null && v.false_positive !== undefined) out.push(`${tag}: a false-positive flag without R of A against A2`);
  return out;
}

/** Per-condition results, the H5 counts and the consistency violations. Pure: reads no file. `rows` are execution records
 *  { condition_id, run_id, execution_index, recorded_category, derived_category, status, matches_expected, attribution, thresholds, detected,
 *    baseline_false_positive, views, toolchain }; `views` is null when the bundle has no detection evidence, else a list of
 *  { view_id, status, reasons, R_AB, R_AA2, detected, false_positive, groups_without_element, external_images_not_loaded, ab, aa2 }. */
function evaluate(cfg, rows) {
  const violations = [];
  const ids = new Set(cfg.conditions.map((c) => c.condition_id));
  for (const r of rows) if (!ids.has(r.condition_id)) violations.push(`${r.run_id}: the condition ${r.condition_id} is not in the conditions file`);
  const declared = new Set([].concat(cfg.category_sets.start, cfg.category_sets.method, cfg.category_sets.any));
  const conditions = [];
  for (const cond of cfg.conditions) {
    const own = rows.filter((r) => r.condition_id === cond.condition_id).sort((a, b) => a.execution_index - b.execution_index);
    const n = own.length;
    if (n !== cfg.n_per_condition) violations.push(`${cond.condition_id}: ${n} executions, not ${cfg.n_per_condition}`);
    own.forEach((r, i) => { if (r.execution_index !== i + 1) violations.push(`${cond.condition_id}: execution indexes have a gap or do not start at 1`); });
    const thr = cond.thresholds;
    for (const r of own) {
      if (r.derived_category === null || r.derived_category === undefined) { violations.push(`${r.run_id}: the category cannot be derived from the evidence`); continue; }
      if (r.derived_category !== r.recorded_category) violations.push(`${r.run_id}: recorded ${r.recorded_category}, derived ${r.derived_category}`);
      if (!declared.has(r.recorded_category) && !r.recorded_category.startsWith('INTERRUPTED_')) violations.push(`${r.run_id}: category ${r.recorded_category} is outside the declared set`);
      const wantStatus = statusOf(r.recorded_category);
      if (r.status !== wantStatus) violations.push(`${r.run_id}: status ${r.status} does not belong to the category ${r.recorded_category} (${wantStatus})`);
      const expectedMatch = VALID_CATEGORIES.includes(r.recorded_category) ? r.recorded_category === cond.expected_category : null;
      if (r.matches_expected !== expectedMatch) violations.push(`${r.run_id}: matches_expected disagrees with the comparison of the category with the expected category`);
      if (!cfg.attribution_labels.includes(r.attribution)) violations.push(`${r.run_id}: attribution ${r.attribution} is outside the declared labels`);
      if ((r.recorded_category === EXTERNAL_CATEGORY) !== (r.attribution === 'EXTERNAL')) violations.push(`${r.run_id}: the attribution EXTERNAL and the category ${EXTERNAL_CATEGORY} do not go together`);
      if (r.recorded_category === EXTERNAL_CATEGORY && !cond.external_dependency) violations.push(`${r.run_id}: ${EXTERNAL_CATEGORY} on a condition without an external dependency`);
      if (r.views) {
        if (!r.thresholds || !closeTo(r.thresholds.T_R, thr.T_R) || !closeTo(r.thresholds.T_e, thr.T_e) || r.thresholds.provisional !== false) violations.push(`${r.run_id}: the thresholds of the detection evidence are not the final ones of the conditions file`);
        const want = cond.views.map((v) => v.view_id);
        const got = r.views.map((v) => v.view_id);
        if (JSON.stringify(want) !== JSON.stringify(got)) violations.push(`${r.run_id}: the views ${got.join(',')} are not the configured ${want.join(',')} in order`);
        else cond.views.forEach((cv, i) => { for (const m of checkView(r.run_id, cv, thr, r.views[i])) violations.push(m); });
        const fps = r.views.map((v) => v.false_positive).filter((x) => x === true || x === false);
        const wantFp = fps.length ? fps.some((x) => x === true) : null;
        if (r.baseline_false_positive !== wantFp) violations.push(`${r.run_id}: baseline_false_positive disagrees with the any() of the false-positive flags of its views`);
        const allOk = r.views.every((v) => v.status === 'OK');
        const wantDetected = allOk ? r.views.every((v) => v.detected === true) : null;
        if (r.detected !== wantDetected) violations.push(`${r.run_id}: the execution detected flag disagrees with the all() of its views`);
      } else if (VALID_CATEGORIES.includes(r.recorded_category) || r.recorded_category.startsWith('INCONCLUSIVE_')) violations.push(`${r.run_id}: category ${r.recorded_category} without detection evidence`);
    }
    const counts = tally(own, (r) => r.recorded_category);
    const rec = (x, d) => core.rate(x, d, WILSON_Z);
    const valid = own.filter((r) => VALID_CATEGORIES.includes(r.recorded_category));
    const detections = valid.filter((r) => r.recorded_category === 'DETECTED').length;
    const fpRecords = own.filter((r) => r.baseline_false_positive === true || r.baseline_false_positive === false);
    const fps = fpRecords.filter((r) => r.baseline_false_positive === true).length;
    const viewsOf = (id) => own.map((r) => (r.views || []).find((v) => v.view_id === id)).filter(Boolean);
    const out = {
      condition_id: cond.condition_id, sut_id: cond.sut_id, behavior_class: cond.behavior_class, rule: 'a view is detected when R >= T_R and r(e) >= T_e for every element considered; an execution is DETECTED when every view is detected (E10-D-14)',
      thresholds: { T_R: thr.T_R, T_e: thr.T_e }, expected_category: cond.expected_category, h5_counted: cond.h5_counted, n_executions: n, views_configured: cond.views.map((v) => v.view_id),
      category_counts: Object.fromEntries(Object.keys(sortedObject(counts)).map((k) => [k, rec(counts[k], n)])),
      valid_measurements: valid.length,
      excluded_from_detection_denominator: n - valid.length,
      detection_proportion: { role: 'detection of the known ground-truth condition, over the valid measurements (E10-D-18)', ...rec(detections, valid.length) },
      false_positive_proportion: { role: 'baseline-against-baseline record true, over the executions that have such a record (E10-D-15, E10-D-18)', executions_without_record: n - fpRecords.length, ...rec(fps, fpRecords.length) },
      matches_expected_counts: sortedObject(tally(own, (r) => String(r.matches_expected))),
      pixel_ratios_descriptive: cond.views.map((cv) => {
        const vs = viewsOf(cv.view_id);
        const ok = vs.filter((v) => v.status === 'OK');
        return {
          view_id: cv.view_id, executions_with_view_record: vs.length, status_counts: sortedObject(tally(vs, (v) => v.status)),
          view_detected_count: { detected: ok.filter((v) => v.detected === true).length, views_with_status_ok: ok.length, note: 'a plain count of the views of this id with status OK, chosen at analysis time (no proportion, no interval)' },
          R_A_against_B: describe(ok.map((v) => v.R_AB).filter(isNum)),
          lowest_r_e_of_the_view: describe(ok.map((v) => lowestElementRatio(v)).filter(isNum)),
          R_A_against_A2: describe(vs.map((v) => v.R_AA2).filter(isNum))
        };
      }),
      attribution_counts: sortedObject(tally(own, (r) => r.attribution)),
      workflow_outcome_status_counts: sortedObject(tally(own, (r) => r.status)),
      derived_from_evidence_equals_recorded: own.every((r) => r.derived_category === r.recorded_category)
    };
    if (valid.length > 0 && detections === 0) {
      out.non_detection_note = 'no execution recorded DETECTED; a non-detection is a valid outcome, the expectation of the configuration is not changed (E10-D-9 to E10-D-12), and no cause is inferred';
    }
    const drift = core.distinctToolchain(own);
    if (Object.keys(drift).length) out.toolchain_drift_confounds = drift;
    conditions.push(out);
  }
  // H5 count: the distinct ground-truth conditions with h5_counted true, from the conditions file (E10-D-2); the outcomes never enter it
  const h5 = {};
  for (const c of cfg.conditions.filter((x) => x.h5_counted === true)) (h5[c.sut_id] = h5[c.sut_id] || new Set()).add(c.condition_id);
  const h5Counts = {};
  for (const sut of ['SUT-01', 'SUT-02', 'SUT-03', 'SUT-04', 'SUT-05', 'SUT-06']) {
    if (h5[sut]) {
      h5Counts[sut] = { count: h5[sut].size, conditions: Array.from(h5[sut]).sort(), role: ['SUT-01', 'SUT-02', 'SUT-03'].includes(sut) ? 'H5 pair: counts in the CONFIRMATORY (H5) comparisons' : 'not part of an H5 pair',
        basis: 'E10-D-2 count unit: each configured ground-truth condition counts once, whatever its detection result; the baseline-against-baseline controls do not count; taken from the conditions file, never from the outcomes' };
    } else if (NO_CONDITION_REASON[sut]) {
      h5Counts[sut] = { count: null, reason: NO_CONDITION_REASON[sut] };
    } else violations.push(`${sut}: no H5 count rule (it has no counted condition and no declared reason)`);
  }
  return { conditions, h5_counts: h5Counts, violations };
}

function main() {
  const pins = { START_COMMIT, FREEZE_COMMIT, RAW_TREE, CONFIG_SHA256, CONDITIONS_SHA256, CALIBRATION_SHA256, CORE_BLOB, IMPLEMENTATION_SHA256 };
  const unset = Object.keys(pins).filter((k) => !pins[k]);
  if (unset.length) fail('pins not set: ' + unset.join(', '));
  const git = (...a) => execFileSync('git', ['-C', REPO, ...a], { encoding: 'utf8' }).replace(/\n$/, '');
  // ---- pinned inputs -------------------------------------------------------------------------------------------------
  if (git('status', '--porcelain', '--', RAW)) fail('uncommitted changes under ' + RAW);
  const treeHead = git('rev-parse', 'HEAD:' + RAW);
  const treeFreeze = git('rev-parse', FREEZE_COMMIT + ':' + RAW);
  if (treeHead !== treeFreeze) fail('the raw-data tree differs from the tree of the freeze commit');
  if (treeHead !== RAW_TREE) fail('the raw-data tree is not the pinned tree ' + RAW_TREE);
  const cfgOf = (txt) => { const i = txt.indexOf('## Campaign configuration'); if (i < 0) fail('no Campaign configuration section'); return sha(Buffer.from(txt.slice(i), 'utf8')); };
  if (cfgOf(fs.readFileSync(path.join(REPO, README), 'utf8')) !== CONFIG_SHA256) fail('Campaign configuration differs from the pinned digest at HEAD');
  if (cfgOf(execFileSync('git', ['-C', REPO, 'show', START_COMMIT + ':' + README], { encoding: 'utf8' })) !== CONFIG_SHA256) fail('Campaign configuration differs from the pinned digest at the START commit');
  const condBuf = fs.readFileSync(path.join(REPO, CONDITIONS));
  if (sha(condBuf) !== CONDITIONS_SHA256) fail('the conditions file differs from its pinned digest');
  if (sha(fs.readFileSync(path.join(REPO, CALIBRATION))) !== CALIBRATION_SHA256) fail('the calibration record differs from its pinned digest');
  if (git('status', '--porcelain', '--', CONDITIONS, CALIBRATION, 'analysis/h3-analysis/h3-metrics.js')) fail('uncommitted changes in the conditions file, the calibration record or the pure core');
  if (git('hash-object', 'analysis/h3-analysis/h3-metrics.js') !== CORE_BLOB) fail('the pure core is not the pinned blob ' + CORE_BLOB);
  const manifestStatus = fs.readFileSync(path.join(REPO, 'manifests/study-manifest.yaml'), 'utf8').match(/- id: E10-visual\n\s+status: (\w+)/);
  if (!manifestStatus || manifestStatus[1] !== 'FROZEN') fail('E10 is not FROZEN in the study manifest');

  const cfg = JSON.parse(condBuf.toString('utf8'));
  if (cfg.n_per_condition !== N || cfg.conditions.length !== 4 || cfg.campaign_id !== 'E10-visual') fail('the conditions file is not the locked one (four conditions, N = 50 each)');
  const SUT_DIRS = Array.from(new Set(cfg.conditions.map((c) => c.sut_id))).sort();

  // ---- the run and job directories ---------------------------------------------------------------------------------
  const present = fs.readdirSync(path.join(REPO, RAW)).filter((d) => !d.startsWith('.')).sort();
  if (JSON.stringify(present) !== JSON.stringify(SUT_DIRS)) fail('the SUT directories are not ' + SUT_DIRS.join(', '));
  const expectedRuns = []; const expectedJobs = [];
  for (const c of cfg.conditions) {
    expectedJobs.push(`${c.sut_id}/${c.condition_id}__job__A1`);
    for (let n = 1; n <= N; n++) expectedRuns.push(`${c.sut_id}/${c.condition_id}__EX${String(n).padStart(4, '0')}__A1`);
  }
  const foundRuns = []; const foundJobs = [];
  for (const sut of SUT_DIRS) {
    for (const d of fs.readdirSync(path.join(REPO, RAW, sut)).filter((x) => !x.startsWith('.')).sort()) (/__job__A\d+$/.test(d) ? foundJobs : foundRuns).push(`${sut}/${d}`);
  }
  if (JSON.stringify([...foundRuns].sort()) !== JSON.stringify([...expectedRuns].sort())) fail(`the set of run directories is not the ${expectedRuns.length} expected`);
  if (JSON.stringify([...foundJobs].sort()) !== JSON.stringify([...expectedJobs].sort())) fail(`the set of job directories is not the ${expectedJobs.length} expected`);

  const rows = []; const csvRows = []; let filesRead = 0; const jobRecords = {};
  for (const c of cfg.conditions) {
    const jobBase = path.join(REPO, RAW, c.sut_id, `${c.condition_id}__job__A1`);
    const summary = readJson(path.join(jobBase, 'condition-summary.json'));
    const jobProv = readJson(path.join(jobBase, 'ci-provenance.json'));
    filesRead += 2;
    if (summary.condition !== c.condition_id || summary.sut !== c.sut_id || summary.attempt !== 1 || summary.record_class !== 'MEASURED_EXPERIMENT') fail(c.condition_id + ': the condition summary names another condition, SUT, attempt or record class');
    if (summary.executions_run !== N || summary.executions_planned !== N || (summary.executions || []).length !== N) fail(c.condition_id + ': the condition summary does not hold 50 executions');
    if (jobProv.condition_id !== c.condition_id || jobProv.sut_id !== c.sut_id || jobProv.attempt !== 1 || jobProv.campaign_id !== 'E10-visual') fail(c.condition_id + ': the job provenance names another condition, SUT or attempt');
    if (!jobProv.github || String(jobProv.github.run_attempt) !== '1') fail(c.condition_id + ': the GitHub run attempt is not 1');
    if (!jobProv.frozen_input_hashes || jobProv.frozen_input_hashes.executor_implementation_sha256 !== IMPLEMENTATION_SHA256) fail(c.condition_id + ': the implementation hash of the job is not the one locked at the START');
    if (jobProv.frozen_input_hashes.calibration_record_sha256 !== CALIBRATION_SHA256) fail(c.condition_id + ': the calibration record hash of the job is not the one locked at the START');
    jobRecords[c.condition_id] = { github_run_id: jobProv.github && jobProv.github.run_id, github_run_number: jobProv.github && jobProv.github.run_number, workflow_file_sha256: jobProv.workflow && jobProv.workflow.file_sha256, condition_summary_sha256: sha(fs.readFileSync(path.join(jobBase, 'condition-summary.json'))) };
    const seen = [];
    for (let n = 1; n <= N; n++) {
      const ex = `EX${String(n).padStart(4, '0')}`;
      const d = `${c.condition_id}__${ex}__A1`;
      const base = path.join(REPO, RAW, c.sut_id, d);
      const man = readJson(path.join(base, 'run-manifest.json'));
      filesRead += 1;
      if (man.run_id !== d || man.condition !== c.condition_id || man.campaign_id !== 'E10-visual' || man.sut_id !== c.sut_id || man.attempt !== 1) fail(d + ': identity fields of the run manifest disagree');
      const entry = summary.executions[n - 1];
      if (!entry || entry.run_id !== d) fail(d + ': the condition summary has no matching entry at its position');
      if (!man.outcome || man.outcome.outcome_category !== entry.category) fail(d + ': the outcome category of the run manifest and of the condition summary disagree');
      if (entry.phase !== phaseOf(entry.category)) fail(d + ': the phase of the condition summary is not the phase of its category');
      const am = /attribution=(\w+)/.exec(man.notes || '');
      if (!am || am[1] !== entry.attribution) fail(d + ': the attribution of the run manifest and of the condition summary disagree');
      seen.push(entry);
      const listed = (rel) => (man.artifacts || []).find((a) => a.path === `${RAW}/${c.sut_id}/${d}/${rel}`);
      const readListed = (rel) => {
        const buf = fs.readFileSync(path.join(base, rel)); filesRead += 1;
        const l = listed(rel);
        if (!l || l.sha256 !== sha(buf)) fail(d + ': ' + rel + ' is not the file listed in the run manifest');
        return JSON.parse(buf.toString('utf8'));
      };
      const attempt = readListed('attempt-record.json');
      if (attempt.run_id !== d || attempt.condition !== c.condition_id || attempt.attempt !== 1 || attempt.outcome_category !== man.outcome.outcome_category || attempt.attribution !== entry.attribution) fail(d + ': the attempt record disagrees with the run manifest or the condition summary');
      const evNames = fs.readdirSync(path.join(base, 'evidence')).sort();
      const det = evNames.filter((x) => /^\d+-detection\.json$/.test(x));
      if (det.length > 1) fail(d + ': more than one detection evidence file');
      let detection = null; let derived; let basis; let views = null;
      if (det.length === 1) {
        detection = readListed('evidence/' + det[0]); derived = deriveCategory(detection); basis = 'evidence/' + det[0];
        if (detection.condition !== c.condition_id) fail(d + ': the detection evidence names another condition');
        views = (detection.views || []).map((v) => {
          const one = (kind) => {
            const hit = evNames.filter((x) => new RegExp('^\\d+-' + escapeRe(v.view_id) + '-' + kind + '-comparison\\.json$').test(x));
            if (hit.length > 1) fail(d + ': more than one ' + kind + ' comparison file for the view ' + v.view_id);
            return hit.length === 1 ? readListed('evidence/' + hit[0]) : null;
          };
          return { view_id: v.view_id, status: v.status, reasons: v.reasons, R_AB: v.R_AB, R_AA2: v.R_AA2, detected: v.detected, false_positive: v.false_positive,
                   groups_without_element: v.groups_without_element, external_images_not_loaded: v.external_images_not_loaded, ab: one('AB'), aa2: one('AA2') };
        });
      } else if (man.outcome.outcome_category.startsWith('START_') || man.outcome.outcome_category.startsWith('INTERRUPTED_') || man.outcome.outcome_category === 'STUB_NO_BUNDLE') {
        derived = man.outcome.outcome_category; basis = 'no detection evidence: the category is decided before or outside the classification of the views';
      } else { derived = null; basis = 'no detection evidence file'; }
      const row = { condition_id: c.condition_id, run_id: d, execution_index: n, recorded_category: man.outcome.outcome_category, derived_category: derived, status: man.outcome.status,
                    matches_expected: man.outcome.matches_expected, attribution: entry.attribution, thresholds: detection ? detection.thresholds : null,
                    detected: detection ? detection.detected : null, baseline_false_positive: detection ? detection.baseline_false_positive : null, views, toolchain: man.toolchain };
      rows.push(row);
      const join = (f) => (views ? views.map((v) => { const x = f(v); return x === null || x === undefined ? '' : String(x); }).join('|') : null);
      csvRows.push({ run_id: d, condition_id: c.condition_id, sut_id: c.sut_id, behavior_class: c.behavior_class, execution_id: ex, attempt: 1,
                     recorded_outcome_category: man.outcome.outcome_category, derived_outcome_category: derived, workflow_outcome_status: man.outcome.status, matches_expected: man.outcome.matches_expected,
                     attribution: entry.attribution, T_R: detection ? detection.thresholds.T_R : null, T_e: detection ? detection.thresholds.T_e : null,
                     detected: row.detected, baseline_false_positive: row.baseline_false_positive,
                     view_ids: join((v) => v.view_id), view_status: join((v) => v.status), view_detected: join((v) => v.detected), R_A_against_B: join((v) => v.R_AB),
                     lowest_r_e: join((v) => lowestElementRatio(v)), R_A_against_A2: join((v) => v.R_AA2), view_false_positive: join((v) => v.false_positive), derivation_basis: basis });
    }
    // the condition summary counts must be the counts of the bundles
    const sumCats = sortedObject(tally(seen, (e) => e.category));
    if (JSON.stringify(sortedObject(summary.categories || {})) !== JSON.stringify(sumCats)) fail(c.condition_id + ': the categories of the condition summary are not the counts of its entries');
    if (JSON.stringify(sortedObject(summary.category_by_attribution || {})) !== JSON.stringify(sortedObject(tally(seen, (e) => e.category + '|' + e.attribution)))) fail(c.condition_id + ': category_by_attribution of the condition summary is not the count of its entries');
    if (JSON.stringify(sortedObject(summary.phases || {})) !== JSON.stringify(sortedObject(tally(seen, (e) => e.phase)))) fail(c.condition_id + ': the phases of the condition summary are not the counts of its entries');
  }

  const evaluated = evaluate(cfg, rows);
  if (evaluated.violations.length) { console.error(evaluated.violations.join('\n')); fail(evaluated.violations.length + ' consistency violation(s)'); }
  const result = {
    record_class: 'DERIVED_ANALYSIS_RESULT', study_id: 'EUS-2026-001', campaign_id: 'E10-visual', hypothesis_id: 'H5',
    part: 'visual (E10) contribution only; the H5 variable of protocol/statistical-analysis-plan-v1.md, section 4.3, spans E08, E09, E10 and E11; the E08, E09 and E11 contributions are the separate datasets derived-data/h5-analysis/H5-e08-result.json, derived-data/h5-analysis/H5-e09-result.json and derived-data/h5-analysis/H5-e11-result.json; the contributions are not summed here',
    method: 'descriptive; Wilson 95% interval without continuity correction (z = ' + WILSON_Z + '); pixel ratios descriptive (count, median, minimum, maximum); no test, no p-value, no Holm correction, no support or non-support criterion (none is frozen for H5)',
    chosen_at_analysis_time: 'two items that the configuration does not name and that were chosen with the outcomes known (the category counts of the freeze record were known when the script was written): the summary form of the pixel ratios (count, median, minimum, maximum per view) and the per-view tally of the detected flag as a plain count with no proportion and no interval; neither enters a proportion, the H5 count or any decision',
    classification: CLASSIFICATION,
    inputs: { raw_data_tree: treeHead, pinned_at_commit: FREEZE_COMMIT, start_commit: START_COMMIT, bundles: rows.length, job_directories: foundJobs.length, conditions: cfg.conditions.length,
              configuration_section_sha256: CONFIG_SHA256, conditions_file: CONDITIONS, conditions_file_sha256: CONDITIONS_SHA256, calibration_record: CALIBRATION, calibration_record_sha256: CALIBRATION_SHA256,
              executor_implementation_sha256: IMPLEMENTATION_SHA256, campaign_state: 'FROZEN', job_records: jobRecords },
    h5_count_of_controlled_non_functional_ground_truth_conditions: {
      scope: 'E10 contribution only',
      ecosystems: evaluated.h5_counts,
      comparisons: COMPARISONS,
      not_evaluated: 'the H5 count over all its campaigns is not formed here; the E08, E09 and E11 contributions are separate datasets and are not added to this one'
    },
    conditions: evaluated.conditions,
    totals: { executions: rows.length, conditions: evaluated.conditions.length, note: 'counts only; no rate is pooled across conditions or ecosystems' },
    consistency: { recorded_category_equals_the_one_derived_from_the_evidence: evaluated.violations.length === 0, disagreements: evaluated.violations },
    limits: LIMITS,
    not_computed: 'This script computes no pooled rate, composite score, ranking, cross-ecosystem detection comparison, Fisher table, risk difference, test, p-value or verdict. The campaign configuration names no composite, ranking or hypothesis label beyond H5 ("Order, records, reporting") and records that no support or non-support criterion is frozen for H5 ("Identity and START").',
    notes: 'Deterministic, non-interpretive computation: counts, proportions, intervals and descriptive summaries of recorded fields. A near-certain detection result is controllability evidence of the ground-truth condition and of the measurement, never discriminating power. The expectation of every condition (DETECTED; E01 records SUT01-EV-0020, SUT02-EV-0015, SUT03-EV-0021, SUT03-EV-0012 and SUT03-EV-0023) is not changed by any outcome (E10-D-9 to E10-D-12); recorded outcomes are reported as recorded and no cause is inferred. The result never edits or restates an E01 score (E10-D-8). E10-SUT01-WEB-PROBLEM depends on hosts outside the evaluated version (SUT01-EV-0020); its INCONCLUSIVE_EXTERNAL_IMAGE_NOT_LOADED count, when present, sits outside the detection denominator with attribution EXTERNAL.'
  };
  const jsonText = JSON.stringify(result, null, 2) + '\n';
  const header = ['run_id', 'condition_id', 'sut_id', 'behavior_class', 'execution_id', 'attempt', 'recorded_outcome_category', 'derived_outcome_category', 'workflow_outcome_status',
                  'matches_expected', 'attribution', 'T_R', 'T_e', 'detected', 'baseline_false_positive', 'view_ids', 'view_status', 'view_detected', 'R_A_against_B', 'lowest_r_e',
                  'R_A_against_A2', 'view_false_positive', 'derivation_basis'];
  const csvText = header.join(',') + '\n' + csvRows.map((r) => header.map((h) => csvCell(r[h])).join(',')).join('\n') + '\n';
  const outputs = [[OUT_JSON, jsonText], [OUT_CSV, csvText]];

  if (process.argv.includes('--check')) {
    const ok = outputs.every(([p, text]) => fs.existsSync(path.join(REPO, p)) && fs.readFileSync(path.join(REPO, p), 'utf8') === text);
    console.log(ok ? 'CHECK OK: the files on disk equal the recomputation' : 'CHECK FAILED: the files on disk differ from the recomputation');
    process.exit(ok ? 0 : 3);
  }
  for (const [p] of outputs) fs.mkdirSync(path.dirname(path.join(REPO, p)), { recursive: true });
  for (const [p, text] of outputs) { fs.writeFileSync(path.join(REPO, p), text); console.log(`wrote ${p} (sha256 ${sha(Buffer.from(text))})`); }
  console.log(`run bundles ${rows.length}, files read ${filesRead}; violations ${evaluated.violations.length}`);
}

module.exports = { median, describe, phaseOf, statusOf, deriveCategory, lowestElementRatio, checkView, evaluate, WILSON_Z, COMPARISONS, NO_CONDITION_REASON, VALID_CATEGORIES };
if (require.main === module) main();
