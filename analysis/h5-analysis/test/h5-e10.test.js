'use strict';
// Tests of the pure functions of analysis/h5-analysis/compute-h5-e10.js (no raw data is read).
// The 200 real executions are all DETECTED, so every other branch of the classification is exercised here on synthetic records.
// Run: node --test analysis/h5-analysis/test/h5-e10.test.js
const test = require('node:test');
const assert = require('node:assert');
const m = require('../compute-h5-e10.js');
const core = require('../../h3-analysis/h3-metrics.js');

const THR = { T_R: 0.0005, T_e: 0.01 };
const GOOD_THR = { T_R: 0.0005, T_e: 0.01, provisional: false, source: 'calibration record' };

test('median and describe: the middle value, the mean of the two middle values for an even count, null for none', () => {
  assert.strictEqual(m.median([3, 1, 2]), 2);
  assert.strictEqual(m.median([4, 1, 3, 2]), 2.5);
  assert.strictEqual(m.median([]), null);
  assert.deepStrictEqual(m.describe([5, 1, 3]), { n: 3, median: 3, min: 1, max: 5 });
  assert.deepStrictEqual(m.describe([]), { n: 0, median: null, min: null, max: null });
});

test('phaseOf and statusOf follow the executor: START_ aborted, INCONCLUSIVE_ inconclusive, INTERRUPTED_ and STUB_ errors, the two valid categories', () => {
  assert.strictEqual(m.phaseOf('DETECTED'), 'METHOD');
  assert.strictEqual(m.phaseOf('NOT_DETECTED'), 'METHOD');
  assert.strictEqual(m.phaseOf('START_SURFACE_NOT_READY'), 'START');
  assert.strictEqual(m.phaseOf('INCONCLUSIVE_CAPTURE_DIMENSION_MISMATCH'), 'METHOD');
  assert.strictEqual(m.phaseOf('INTERRUPTED_'), 'INTERRUPTED');
  assert.strictEqual(m.phaseOf('STUB_NO_BUNDLE'), 'STUB');
  assert.strictEqual(m.statusOf('DETECTED'), 'SUCCESS');
  assert.strictEqual(m.statusOf('NOT_DETECTED'), 'FAILURE');
  assert.strictEqual(m.statusOf('INCONCLUSIVE_READY_SIGNAL_MISSING'), 'INCONCLUSIVE');
  assert.strictEqual(m.statusOf('START_ACTIVATION_NOT_CONFIRMED'), 'ABORTED');
  assert.strictEqual(m.statusOf('INTERRUPTED_'), 'ERROR');
  assert.strictEqual(m.statusOf('STUB_NO_BUNDLE'), 'ERROR');
});

// ---- deriveCategory: the rule and the precedence of the executor ---------------------------------------------------------------
const okView = (id, detected) => ({ view_id: id, status: 'OK', detected });
const badView = (id, status) => ({ view_id: id, status, detected: null });

test('deriveCategory: every view detected is DETECTED, one view undetected is NOT_DETECTED', () => {
  assert.strictEqual(m.deriveCategory({ views: [okView('a', true)] }), 'DETECTED');
  assert.strictEqual(m.deriveCategory({ views: [okView('a', true), okView('b', true), okView('c', true)] }), 'DETECTED');
  assert.strictEqual(m.deriveCategory({ views: [okView('a', true), okView('b', false), okView('c', true)] }), 'NOT_DETECTED');
  assert.strictEqual(m.deriveCategory({ views: [okView('a', false)] }), 'NOT_DETECTED');
});

test('deriveCategory: a view that is not OK makes the execution inconclusive, strongest of READY, DIMENSION, EXTERNAL, NO_ELEMENT first', () => {
  assert.strictEqual(m.deriveCategory({ views: [badView('a', 'READY')] }), 'INCONCLUSIVE_READY_SIGNAL_MISSING');
  assert.strictEqual(m.deriveCategory({ views: [badView('a', 'DIMENSION')] }), 'INCONCLUSIVE_CAPTURE_DIMENSION_MISMATCH');
  assert.strictEqual(m.deriveCategory({ views: [badView('a', 'EXTERNAL')] }), 'INCONCLUSIVE_EXTERNAL_IMAGE_NOT_LOADED');
  assert.strictEqual(m.deriveCategory({ views: [badView('a', 'NO_ELEMENT')] }), 'INCONCLUSIVE_READY_SIGNAL_MISSING');
  // precedence, whatever the order of the views and whether another view was detected
  assert.strictEqual(m.deriveCategory({ views: [badView('a', 'EXTERNAL'), badView('b', 'READY')] }), 'INCONCLUSIVE_READY_SIGNAL_MISSING');
  assert.strictEqual(m.deriveCategory({ views: [badView('a', 'DIMENSION'), badView('b', 'EXTERNAL')] }), 'INCONCLUSIVE_CAPTURE_DIMENSION_MISMATCH');
  assert.strictEqual(m.deriveCategory({ views: [badView('a', 'READY'), badView('b', 'DIMENSION')] }), 'INCONCLUSIVE_READY_SIGNAL_MISSING');
  assert.strictEqual(m.deriveCategory({ views: [badView('a', 'NO_ELEMENT'), badView('b', 'EXTERNAL')] }), 'INCONCLUSIVE_EXTERNAL_IMAGE_NOT_LOADED');
  assert.strictEqual(m.deriveCategory({ views: [okView('a', true), badView('b', 'DIMENSION')] }), 'INCONCLUSIVE_CAPTURE_DIMENSION_MISMATCH');
});

test('deriveCategory: an unknown status, a missing flag or no views cannot be derived', () => {
  assert.strictEqual(m.deriveCategory({ views: [{ view_id: 'a', status: 'BROKEN', detected: true }] }), null);
  assert.strictEqual(m.deriveCategory({ views: [{ view_id: 'a', status: 'OK', detected: null }] }), null);
  assert.strictEqual(m.deriveCategory({ views: [] }), null);
  assert.strictEqual(m.deriveCategory({}), null);
  assert.strictEqual(m.deriveCategory(null), null);
});

// ---- a synthetic conditions file and synthetic executions ------------------------------------------------------------------------
const cfg = {
  n_per_condition: 6,
  attribution_labels: ['TOOLING', 'SUT', 'EXTERNAL'],
  category_sets: { start: ['START_SURFACE_NOT_READY', 'START_ACTIVATION_NOT_CONFIRMED'],
                   method: ['DETECTED', 'NOT_DETECTED', 'INCONCLUSIVE_READY_SIGNAL_MISSING', 'INCONCLUSIVE_CAPTURE_DIMENSION_MISMATCH', 'INCONCLUSIVE_EXTERNAL_IMAGE_NOT_LOADED'],
                   any: ['INTERRUPTED_', 'STUB_NO_BUNDLE'] },
  conditions: [
    { condition_id: 'C-A', sut_id: 'SUT-01', behavior_class: 'external dependency', h5_counted: true, expected_category: 'DETECTED', thresholds: THR,
      external_dependency: { hosts: ['example.test'] }, views: [{ view_id: 'catalog', expected_elements: [{ group: 'price' }, { group: 'image', image: true }] }] },
    { condition_id: 'C-B', sut_id: 'SUT-02', behavior_class: 'deterministic', h5_counted: true, expected_category: 'DETECTED', thresholds: THR,
      views: [{ view_id: 'inventory', expected_elements: [{ group: 'g1' }] }, { view_id: 'cart', expected_elements: [{ group: 'g2' }] }, { view_id: 'menu_open', expected_elements: [{ group: 'g3' }] }] },
    { condition_id: 'C-C', sut_id: 'SUT-03', behavior_class: 'deterministic', h5_counted: true, expected_category: 'DETECTED', thresholds: THR, views: [{ view_id: 'shelf', expected_elements: [{ group: 'thumb' }] }] },
    { condition_id: 'C-D', sut_id: 'SUT-03', behavior_class: 'deterministic', h5_counted: true, expected_category: 'DETECTED', thresholds: THR, views: [{ view_id: 'high_cls', expected_elements: [{ group: 'target' }] }] }
  ]
};
const COMPARED = 1152000;
const groupsOf = (cv) => Array.from(new Set(cv.expected_elements.map((e) => e.group)));

/** An OK view that detects (R 0.05, every element at r 0.5) or does not (R 0.05, one element at r 0.004 below T_e). */
function view(cv, over) {
  const o = Object.assign({ detect: true, aa2Differing: 0 }, over || {});
  const elements = groupsOf(cv).map((g, i) => ({ group: g, index: 0, differing: i === 0 && !o.detect ? 4 : 50, pixels: 1000, r: i === 0 && !o.detect ? 0.004 : 0.05, detected: !(i === 0 && !o.detect) }));
  const abDiff = 57600;
  const aaRatio = o.aa2Differing / COMPARED;
  return { view_id: cv.view_id, status: 'OK', reasons: [], R_AB: abDiff / COMPARED, R_AA2: aaRatio, detected: o.detect, false_positive: aaRatio >= THR.T_R, groups_without_element: [], external_images_not_loaded: [],
    ab: { compared: COMPARED, differing: abDiff, ratio: abDiff / COMPARED, T_R: THR.T_R, T_e: THR.T_e, detected: o.detect, elements },
    aa2: { compared: COMPARED, differing: o.aa2Differing, ratio: aaRatio, T_R: THR.T_R, false_positive: aaRatio >= THR.T_R } };
}
function badViewOf(cv, status, extra) {
  return Object.assign({ view_id: cv.view_id, status, reasons: ['synthetic'], R_AB: null, R_AA2: 0, detected: null, false_positive: false, groups_without_element: [], external_images_not_loaded: [], ab: null,
    aa2: { compared: COMPARED, differing: 0, ratio: 0, T_R: THR.T_R, false_positive: false } }, extra || {});
}
/** One execution row, consistent by construction; `kind` picks the branch of the classification. */
function row(cond, i, kind) {
  const base = { condition_id: cond.condition_id, run_id: `${cond.condition_id}__EX000${i}__A1`, execution_index: i, attribution: 'SUT', toolchain: { python: '3.12' }, thresholds: GOOD_THR };
  const views = (f) => cond.views.map((cv, k) => f(cv, k));
  if (kind === 'DETECTED') return Object.assign(base, { recorded_category: 'DETECTED', derived_category: 'DETECTED', status: 'SUCCESS', matches_expected: true, detected: true, baseline_false_positive: false, views: views((cv) => view(cv)) });
  if (kind === 'NOT_DETECTED') return Object.assign(base, { recorded_category: 'NOT_DETECTED', derived_category: 'NOT_DETECTED', status: 'FAILURE', matches_expected: false, detected: false, baseline_false_positive: false,
    views: views((cv, k) => view(cv, { detect: k !== cond.views.length - 1 })) });
  if (kind === 'FALSE_POSITIVE') return Object.assign(base, { recorded_category: 'DETECTED', derived_category: 'DETECTED', status: 'SUCCESS', matches_expected: true, detected: true, baseline_false_positive: true,
    views: views((cv, k) => view(cv, { aa2Differing: k === 0 ? 10000 : 0 })) });
  if (kind === 'READY') return Object.assign(base, { recorded_category: 'INCONCLUSIVE_READY_SIGNAL_MISSING', derived_category: 'INCONCLUSIVE_READY_SIGNAL_MISSING', status: 'INCONCLUSIVE', matches_expected: null, detected: null, baseline_false_positive: false,
    views: views((cv, k) => (k === 0 ? badViewOf(cv, 'READY') : view(cv))) });
  if (kind === 'DIMENSION') return Object.assign(base, { recorded_category: 'INCONCLUSIVE_CAPTURE_DIMENSION_MISMATCH', derived_category: 'INCONCLUSIVE_CAPTURE_DIMENSION_MISMATCH', status: 'INCONCLUSIVE', matches_expected: null, detected: null, baseline_false_positive: false,
    views: views((cv, k) => (k === 0 ? badViewOf(cv, 'DIMENSION') : view(cv))) });
  if (kind === 'EXTERNAL') return Object.assign(base, { recorded_category: 'INCONCLUSIVE_EXTERNAL_IMAGE_NOT_LOADED', derived_category: 'INCONCLUSIVE_EXTERNAL_IMAGE_NOT_LOADED', status: 'INCONCLUSIVE', matches_expected: null,
    attribution: 'EXTERNAL', detected: null, baseline_false_positive: false, views: views((cv) => badViewOf(cv, 'EXTERNAL', { external_images_not_loaded: [{ role: 'A', group: 'image', index: 0 }] })) });
  if (kind === 'START') return Object.assign(base, { recorded_category: 'START_SURFACE_NOT_READY', derived_category: 'START_SURFACE_NOT_READY', status: 'ABORTED', matches_expected: null, attribution: 'TOOLING', thresholds: null, detected: null, baseline_false_positive: null, views: null });
  if (kind === 'STUB') return Object.assign(base, { recorded_category: 'STUB_NO_BUNDLE', derived_category: 'STUB_NO_BUNDLE', status: 'ERROR', matches_expected: null, thresholds: null, detected: null, baseline_false_positive: null, views: null });
  throw new Error('unknown kind ' + kind);
}
const SIX = ['DETECTED', 'DETECTED', 'DETECTED', 'DETECTED', 'DETECTED', 'DETECTED'];
function allRows(over) {
  const by = Object.assign({ 'C-A': SIX, 'C-B': SIX, 'C-C': SIX, 'C-D': SIX }, over || {});
  return cfg.conditions.flatMap((c) => by[c.condition_id].map((k, i) => row(c, i + 1, k)));
}
const cond = (res, id) => res.conditions.find((c) => c.condition_id === id);

test('evaluate: six DETECTED executions per condition give 6 of 6, no false positive, no violation', () => {
  const res = m.evaluate(cfg, allRows());
  assert.deepStrictEqual(res.violations, []);
  const a = cond(res, 'C-A');
  assert.strictEqual(a.n_executions, 6);
  assert.strictEqual(a.valid_measurements, 6);
  assert.strictEqual(a.detection_proportion.x, 6);
  assert.strictEqual(a.detection_proportion.n, 6);
  assert.deepStrictEqual(a.detection_proportion.interval, core.wilson(6, 6, m.WILSON_Z));
  assert.strictEqual(a.false_positive_proportion.x, 0);
  assert.strictEqual(a.false_positive_proportion.n, 6);
  assert.deepStrictEqual(a.matches_expected_counts, { true: 6 });
  assert.deepStrictEqual(a.workflow_outcome_status_counts, { SUCCESS: 6 });
  assert.strictEqual(a.derived_from_evidence_equals_recorded, true);
  assert.strictEqual(a.non_detection_note, undefined);
  assert.strictEqual(a.toolchain_drift_confounds, undefined);
});

test('evaluate: the pixel ratios are described per view, the three views of a condition each on their own', () => {
  const res = m.evaluate(cfg, allRows());
  const b = cond(res, 'C-B');
  assert.deepStrictEqual(b.pixel_ratios_descriptive.map((v) => v.view_id), ['inventory', 'cart', 'menu_open']);
  const v = b.pixel_ratios_descriptive[0];
  assert.strictEqual(v.executions_with_view_record, 6);
  assert.deepStrictEqual(v.status_counts, { OK: 6 });
  assert.strictEqual(v.view_detected_count.detected, 6);
  assert.strictEqual(v.view_detected_count.views_with_status_ok, 6);
  assert.strictEqual(v.view_detected_count.interval, undefined);
  assert.strictEqual(v.view_detected_count.value, undefined);
  assert.deepStrictEqual(v.R_A_against_B, { n: 6, median: 0.05, min: 0.05, max: 0.05 });
  assert.deepStrictEqual(v.lowest_r_e_of_the_view, { n: 6, median: 0.05, min: 0.05, max: 0.05 });
  assert.deepStrictEqual(v.R_A_against_A2, { n: 6, median: 0, min: 0, max: 0 });
});

test('evaluate: a NOT_DETECTED is a valid measurement, stays in the denominator and does not match the expectation', () => {
  const res = m.evaluate(cfg, allRows({ 'C-A': ['DETECTED', 'DETECTED', 'DETECTED', 'NOT_DETECTED', 'NOT_DETECTED', 'DETECTED'] }));
  assert.deepStrictEqual(res.violations, []);
  const a = cond(res, 'C-A');
  assert.strictEqual(a.valid_measurements, 6);
  assert.strictEqual(a.detection_proportion.x, 4);
  assert.strictEqual(a.detection_proportion.n, 6);
  assert.deepStrictEqual(a.matches_expected_counts, { false: 2, true: 4 });
  assert.deepStrictEqual(a.workflow_outcome_status_counts, { FAILURE: 2, SUCCESS: 4 });
  assert.strictEqual(cond(res, 'C-A').pixel_ratios_descriptive[0].view_detected_count.detected, 4);
});

test('evaluate: no execution DETECTED keeps the expectation and states a non-detection note', () => {
  const none = ['NOT_DETECTED', 'NOT_DETECTED', 'NOT_DETECTED', 'NOT_DETECTED', 'NOT_DETECTED', 'NOT_DETECTED'];
  const res = m.evaluate(cfg, allRows({ 'C-D': none }));
  assert.deepStrictEqual(res.violations, []);
  const d = cond(res, 'C-D');
  assert.strictEqual(d.detection_proportion.x, 0);
  assert.strictEqual(d.detection_proportion.n, 6);
  assert.strictEqual(d.expected_category, 'DETECTED');
  assert.match(d.non_detection_note, /expectation of the configuration is not changed/);
});

test('evaluate: a three-view execution with one view undetected is NOT_DETECTED and the other views still count as detected', () => {
  const res = m.evaluate(cfg, allRows({ 'C-B': ['NOT_DETECTED', 'DETECTED', 'DETECTED', 'DETECTED', 'DETECTED', 'DETECTED'] }));
  assert.deepStrictEqual(res.violations, []);
  const b = cond(res, 'C-B');
  assert.strictEqual(b.detection_proportion.x, 5);
  const byView = Object.fromEntries(b.pixel_ratios_descriptive.map((v) => [v.view_id, v.view_detected_count.detected]));
  assert.deepStrictEqual(byView, { inventory: 6, cart: 6, menu_open: 5 });
});

test('evaluate: INCONCLUSIVE executions are counted, sit outside the detection denominator, and are listed by category', () => {
  const res = m.evaluate(cfg, allRows({ 'C-B': ['DETECTED', 'DETECTED', 'READY', 'DIMENSION', 'DETECTED', 'NOT_DETECTED'] }));
  assert.deepStrictEqual(res.violations, []);
  const b = cond(res, 'C-B');
  assert.strictEqual(b.n_executions, 6);
  assert.strictEqual(b.valid_measurements, 4);
  assert.strictEqual(b.excluded_from_detection_denominator, 2);
  assert.strictEqual(b.detection_proportion.x, 3);
  assert.strictEqual(b.detection_proportion.n, 4);
  assert.strictEqual(b.category_counts.INCONCLUSIVE_READY_SIGNAL_MISSING.x, 1);
  assert.strictEqual(b.category_counts.INCONCLUSIVE_CAPTURE_DIMENSION_MISMATCH.x, 1);
  assert.strictEqual(b.category_counts.DETECTED.n, 6);
  assert.deepStrictEqual(b.pixel_ratios_descriptive[0].status_counts, { OK: 4, DIMENSION: 1, READY: 1 });
  // the false-positive record needs only A and A2, so it is kept for the inconclusive executions too
  assert.strictEqual(b.false_positive_proportion.n, 6);
});

test('evaluate: an external image that did not load is EXTERNAL, inconclusive, outside the denominator, and only on a condition with an external dependency', () => {
  const res = m.evaluate(cfg, allRows({ 'C-A': ['DETECTED', 'EXTERNAL', 'EXTERNAL', 'DETECTED', 'DETECTED', 'DETECTED'] }));
  assert.deepStrictEqual(res.violations, []);
  const a = cond(res, 'C-A');
  assert.strictEqual(a.valid_measurements, 4);
  assert.deepStrictEqual(a.attribution_counts, { EXTERNAL: 2, SUT: 4 });
  assert.strictEqual(a.category_counts.INCONCLUSIVE_EXTERNAL_IMAGE_NOT_LOADED.x, 2);
  // the same category on a condition without the declared dependency is a violation
  const on = m.evaluate(cfg, allRows({ 'C-C': ['EXTERNAL', 'DETECTED', 'DETECTED', 'DETECTED', 'DETECTED', 'DETECTED'] }));
  assert.ok(on.violations.some((x) => /without an external dependency/.test(x)));
});

test('evaluate: a true baseline-against-baseline record counts as a false positive whatever the category of the comparison with B', () => {
  const res = m.evaluate(cfg, allRows({ 'C-C': ['FALSE_POSITIVE', 'DETECTED', 'DETECTED', 'NOT_DETECTED', 'DETECTED', 'DETECTED'] }));
  assert.deepStrictEqual(res.violations, []);
  const c = cond(res, 'C-C');
  assert.strictEqual(c.false_positive_proportion.x, 1);
  assert.strictEqual(c.false_positive_proportion.n, 6);
  assert.deepStrictEqual(c.false_positive_proportion.interval, core.wilson(1, 6, m.WILSON_Z));
  assert.deepStrictEqual(c.pixel_ratios_descriptive[0].R_A_against_A2, { n: 6, median: 0, min: 0, max: 10000 / COMPARED });
});

test('evaluate: START_ and STUB executions have no views, no record, are outside the denominator and need no detection evidence', () => {
  const res = m.evaluate(cfg, allRows({ 'C-D': ['DETECTED', 'DETECTED', 'START', 'STUB', 'DETECTED', 'DETECTED'] }));
  assert.deepStrictEqual(res.violations, []);
  const d = cond(res, 'C-D');
  assert.strictEqual(d.valid_measurements, 4);
  assert.strictEqual(d.false_positive_proportion.n, 4);
  assert.strictEqual(d.false_positive_proportion.executions_without_record, 2);
  assert.deepStrictEqual(d.attribution_counts, { SUT: 5, TOOLING: 1 });
  assert.deepStrictEqual(d.workflow_outcome_status_counts, { ABORTED: 1, ERROR: 1, SUCCESS: 4 });
});

test('evaluate: an INTERRUPTED_ label with a suffix is declared, an undeclared label is a violation', () => {
  const rows = allRows();
  rows[0] = Object.assign({}, rows[0], { recorded_category: 'INTERRUPTED_', derived_category: 'INTERRUPTED_', status: 'ERROR', matches_expected: null, thresholds: null, detected: null, baseline_false_positive: null, views: null });
  assert.deepStrictEqual(m.evaluate(cfg, rows).violations, []);
  const odd = allRows();
  odd[0] = Object.assign({}, odd[0], { recorded_category: 'WHATEVER', derived_category: 'WHATEVER', status: 'INCONCLUSIVE', matches_expected: null });
  assert.ok(m.evaluate(cfg, odd).violations.some((x) => /outside the declared set/.test(x)));
});

test('evaluate: a recorded category that differs from the derived one, or cannot be derived, is a violation', () => {
  const rows = allRows();
  rows[1] = Object.assign({}, rows[1], { derived_category: 'NOT_DETECTED' });
  assert.ok(m.evaluate(cfg, rows).violations.some((x) => /recorded DETECTED, derived NOT_DETECTED/.test(x)));
  const none = allRows();
  none[1] = Object.assign({}, none[1], { derived_category: null });
  assert.ok(m.evaluate(cfg, none).violations.some((x) => /cannot be derived/.test(x)));
});

test('evaluate: matches_expected, workflow status and attribution that disagree with the category are violations', () => {
  const a = allRows(); a[0] = Object.assign({}, a[0], { matches_expected: false });
  assert.ok(m.evaluate(cfg, a).violations.some((x) => /matches_expected disagrees/.test(x)));
  const b = allRows(); b[0] = Object.assign({}, b[0], { status: 'FAILURE' });
  assert.ok(m.evaluate(cfg, b).violations.some((x) => /status FAILURE does not belong/.test(x)));
  const c = allRows(); c[0] = Object.assign({}, c[0], { attribution: 'ROBOT' });
  assert.ok(m.evaluate(cfg, c).violations.some((x) => /outside the declared labels/.test(x)));
  const d = allRows(); d[0] = Object.assign({}, d[0], { attribution: 'EXTERNAL' });
  assert.ok(m.evaluate(cfg, d).violations.some((x) => /do not go together/.test(x)));
});

test('evaluate: a count other than N, or a gap in the execution indexes, is a violation', () => {
  const fewer = allRows().filter((r) => !(r.condition_id === 'C-A' && r.execution_index === 6));
  assert.ok(m.evaluate(cfg, fewer).violations.some((x) => /C-A: 5 executions, not 6/.test(x)));
  const gap = allRows(); gap[2] = Object.assign({}, gap[2], { execution_index: 9 });
  assert.ok(m.evaluate(cfg, gap).violations.some((x) => /gap/.test(x)));
  const stray = allRows().concat([Object.assign({}, row(cfg.conditions[0], 7, 'DETECTED'), { condition_id: 'C-X' })]);
  assert.ok(m.evaluate(cfg, stray).violations.some((x) => /C-X is not in the conditions file/.test(x)));
});

test('evaluate: thresholds of the evidence that differ from the conditions file, or are provisional, are violations', () => {
  const a = allRows(); a[0] = Object.assign({}, a[0], { thresholds: { T_R: 0.001, T_e: 0.01, provisional: false } });
  assert.ok(m.evaluate(cfg, a).violations.some((x) => /thresholds of the detection evidence/.test(x)));
  const b = allRows(); b[0] = Object.assign({}, b[0], { thresholds: { T_R: 0.0005, T_e: 0.01, provisional: true } });
  assert.ok(m.evaluate(cfg, b).violations.some((x) => /thresholds of the detection evidence/.test(x)));
});

test('evaluate: views that are not the configured ones in order are a violation', () => {
  const rows = allRows();
  const idx = rows.findIndex((r) => r.condition_id === 'C-B');
  rows[idx] = Object.assign({}, rows[idx], { views: rows[idx].views.slice().reverse() });
  assert.ok(m.evaluate(cfg, rows).violations.some((x) => /are not the configured/.test(x)));
});

test('evaluate: a view flag that disagrees with R and r(e) against the thresholds is a violation', () => {
  // detected recorded true although one element is below T_e
  const a = allRows();
  const v = view(cfg.conditions[0].views[0], { detect: false }); v.detected = true; v.ab.detected = true;
  a[0] = Object.assign({}, a[0], { views: [v] });
  const res = m.evaluate(cfg, a);
  assert.ok(res.violations.some((x) => /recorded detected flag \(true\) disagrees with the recomputation/.test(x)));
  // R below T_R although the view is recorded detected
  const b = allRows();
  const w = view(cfg.conditions[0].views[0]); w.R_AB = 0.0001; w.ab.ratio = 0.0001; w.ab.differing = 0.0001 * COMPARED;
  b[0] = Object.assign({}, b[0], { views: [w] });
  assert.ok(m.evaluate(cfg, b).violations.some((x) => /disagrees with the recomputation/.test(x)));
  // a false positive recorded false although R of A against A2 reaches T_R
  const c = allRows();
  const z = view(cfg.conditions[0].views[0], { aa2Differing: 10000 }); z.false_positive = false;
  c[0] = Object.assign({}, c[0], { views: [z], baseline_false_positive: false });
  assert.ok(m.evaluate(cfg, c).violations.some((x) => /false-positive flag disagrees/.test(x)));
});

test('evaluate: pixel counts that do not give the recorded ratio, and element flags that disagree with r(e), are violations', () => {
  const a = allRows();
  const v = view(cfg.conditions[0].views[0]); v.ab.differing = 1;
  a[0] = Object.assign({}, a[0], { views: [v] });
  assert.ok(m.evaluate(cfg, a).violations.some((x) => /ratio is not differing over compared/.test(x)));
  const b = allRows();
  const w = view(cfg.conditions[0].views[0]); w.ab.elements[0].detected = false;
  b[0] = Object.assign({}, b[0], { views: [w] });
  assert.ok(m.evaluate(cfg, b).violations.some((x) => /detected flag of price 0 disagrees with r\(e\)/.test(x)));
  const c = allRows();
  const z = view(cfg.conditions[0].views[0]); z.ab.elements[0].r = 0.9;
  c[0] = Object.assign({}, c[0], { views: [z] });
  assert.ok(m.evaluate(cfg, c).violations.some((x) => /r\(e\) of price 0 is not differing over pixels/.test(x)));
});

test('evaluate: element groups that are not the declared groups of the view are a violation', () => {
  const a = allRows();
  const v = view(cfg.conditions[0].views[0]); v.ab.elements = v.ab.elements.filter((e) => e.group === 'price');
  a[0] = Object.assign({}, a[0], { views: [v] });
  assert.ok(m.evaluate(cfg, a).violations.some((x) => /element groups of the comparison/.test(x)));
});

test('evaluate: the execution flags must be the any() and all() of its views', () => {
  const a = allRows(); a[0] = Object.assign({}, a[0], { baseline_false_positive: true });
  assert.ok(m.evaluate(cfg, a).violations.some((x) => /baseline_false_positive disagrees/.test(x)));
  const b = allRows(); b[0] = Object.assign({}, b[0], { detected: false });
  assert.ok(m.evaluate(cfg, b).violations.some((x) => /execution detected flag disagrees/.test(x)));
});

test('evaluate: a category that needs detection evidence but has none is a violation', () => {
  const a = allRows(); a[0] = Object.assign({}, a[0], { views: null });
  assert.ok(m.evaluate(cfg, a).violations.some((x) => /without detection evidence/.test(x)));
});

test('evaluate: a view that is not OK must not carry a detected flag, and EXTERNAL and NO_ELEMENT must list their cause', () => {
  const a = allRows(); const bv = badViewOf(cfg.conditions[1].views[0], 'READY', { detected: true });
  const i = a.findIndex((r) => r.condition_id === 'C-B');
  a[i] = Object.assign({}, row(cfg.conditions[1], 1, 'READY'), { views: [bv].concat(a[i].views.slice(1)) });
  assert.ok(m.evaluate(cfg, a).violations.some((x) => /not OK carries a detected flag/.test(x)));
  const b = allRows(); b[0] = Object.assign({}, row(cfg.conditions[0], 1, 'EXTERNAL'), { views: [badViewOf(cfg.conditions[0].views[0], 'EXTERNAL')] });
  assert.ok(m.evaluate(cfg, b).violations.some((x) => /EXTERNAL without a listed image/.test(x)));
  const c = allRows(); c[0] = Object.assign({}, c[0], { recorded_category: 'INCONCLUSIVE_READY_SIGNAL_MISSING', derived_category: 'INCONCLUSIVE_READY_SIGNAL_MISSING', status: 'INCONCLUSIVE', matches_expected: null, detected: null,
    views: [badViewOf(cfg.conditions[0].views[0], 'NO_ELEMENT')] });
  assert.ok(m.evaluate(cfg, c).violations.some((x) => /NO_ELEMENT without a listed group/.test(x)));
});

test('evaluate: a drift of the toolchain between the executions of a condition is reported', () => {
  const rows = allRows();
  rows[0] = Object.assign({}, rows[0], { toolchain: { python: '3.13' } });
  const res = m.evaluate(cfg, rows);
  assert.deepStrictEqual(cond(res, 'C-A').toolchain_drift_confounds, { python: ['3.12', '3.13'] });
});

test('H5 counts come from the conditions file only: SUT-01 1, SUT-02 1, SUT-03 2 and no count for SUT-04, SUT-05, SUT-06', () => {
  const lopsided = m.evaluate(cfg, allRows({ 'C-A': ['NOT_DETECTED', 'NOT_DETECTED', 'NOT_DETECTED', 'NOT_DETECTED', 'NOT_DETECTED', 'NOT_DETECTED'], 'C-C': ['STUB', 'STUB', 'STUB', 'STUB', 'STUB', 'STUB'] }));
  for (const res of [m.evaluate(cfg, allRows()), lopsided]) {
    const h = res.h5_counts;
    assert.strictEqual(h['SUT-01'].count, 1);
    assert.strictEqual(h['SUT-02'].count, 1);
    assert.strictEqual(h['SUT-03'].count, 2);
    assert.deepStrictEqual(h['SUT-03'].conditions, ['C-C', 'C-D']);
    for (const s of ['SUT-04', 'SUT-05', 'SUT-06']) {
      assert.strictEqual(h[s].count, null);
      assert.match(h[s].reason, /no data: no ground-truth condition available/);
    }
  }
  assert.deepStrictEqual(Object.keys(m.COMPARISONS), ['SUT-01 vs SUT-02', 'SUT-01 vs SUT-03']);
  assert.deepStrictEqual(Object.keys(m.NO_CONDITION_REASON), ['SUT-04', 'SUT-05', 'SUT-06']);
});

test('lowestElementRatio is the lowest r(e) of the elements of the A-against-B comparison of a view', () => {
  const v = view(cfg.conditions[0].views[0], { detect: false });
  assert.strictEqual(m.lowestElementRatio(v), 0.004);
  assert.strictEqual(m.lowestElementRatio({ ab: null }), null);
  assert.strictEqual(m.lowestElementRatio(null), null);
});
