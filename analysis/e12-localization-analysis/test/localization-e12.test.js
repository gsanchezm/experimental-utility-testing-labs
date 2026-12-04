'use strict';
// Unit tests of analysis/e12-localization-analysis/compute-localization-e12.js (evaluate) on synthetic attempt records (no raw data, no SUT).
// Run: node --test analysis/e12-localization-analysis/test
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const { evaluate, reasonsOnly, WILSON_Z, CONTROLLABILITY_PREDICATES } = require('../compute-localization-e12.js');

const raw = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', '..', 'experiments', 'E12-localization-i18n', 'conditions-draft.json'), 'utf8'));
const cfg = { ...raw, conditions: raw.conditions.map((c) => ({ ...c, n_planned: raw.n_per_condition })) };
const near = (a, b, tol = 1e-3) => assert.ok(Math.abs(a - b) <= tol, `${a} vs ${b}`);
const ex = (n) => `EX${String(n).padStart(4, '0')}`;
const cond = (id) => cfg.conditions.find((c) => c.condition_id === id);

/** One synthetic attempt: every predicate of the cell true unless `override` sets it; the category follows the conjunction unless `category` is given. */
function attempt(c, n, { category = null, override = {}, toolchain = { python3: '3.12.16' } } = {}) {
  const predicates = Object.fromEntries(c.predicates.map((id) => [id, id in override ? override[id] : true]));
  const judged = Object.values(predicates).filter((r) => r === true || r === false);
  const conj = judged.length && judged.every((r) => r === true) ? 'OBSERVED' : 'NOT_OBSERVED';
  const cat = category || conj;
  const classifiedCat = cat === 'OBSERVED' || cat === 'NOT_OBSERVED';
  return { condition_id: c.condition_id, run_id: `${c.condition_id}__${ex(n)}__A1`, execution_id: ex(n), attempt: 1, outcome_category: cat,
           matches_expected: cat === 'OBSERVED' ? true : cat === 'NOT_OBSERVED' ? false : null,
           predicates: classifiedCat ? predicates : {}, failing_predicates: classifiedCat ? Object.entries(predicates).filter(([, r]) => r === false).map(([id]) => id) : [],
           toolchain, price_strings: c.surface === 'web' ? { p01: '1.00' } : null, html_lang: c.surface === 'web' ? c.default_language : null, html_dir: c.surface === 'web' ? 'ltr' : null };
}
/** 50 attempts per condition; `plan` maps a condition id to a function (n) -> options for that execution (or undefined). */
function attemptsFor(plan = {}) {
  const out = [];
  for (const c of cfg.conditions) for (let n = 1; n <= c.n_planned; n++) out.push(attempt(c, n, (plan[c.condition_id] && plan[c.condition_id](n)) || {}));
  return out;
}

test('the conditions file is the locked one: 10 conditions, five markets on each of api and web, N = 50, no hypothesis label', () => {
  assert.equal(cfg.conditions.length, 10);
  assert.equal(raw.n_per_condition, 50);
  for (const s of ['api', 'web']) assert.deepEqual(cfg.conditions.filter((c) => c.surface === s).map((c) => c.market), ['MX', 'US', 'CH', 'JP', 'SA']);
  for (const c of cfg.conditions) assert.equal(c.hypothesis_label, null);
  assert.deepEqual(cond('E12-SUT01-API-CH').predicates, ['A0', 'A1', 'A2', 'A3']);
  assert.ok(cond('E12-SUT01-WEB-CH').predicates.includes('P-TOGGLE'));
});

test('every execution observed: 50 of 50 with the Wilson lower bound about 0.929, both criteria hold, 50 consistent pairs per market, both surfaces explicit selectable', () => {
  const r = evaluate(cfg, attemptsFor());
  assert.deepEqual(r.violations, []);
  for (const m of r.conditions) {
    assert.equal(m.T, 50); assert.equal(m.reached_the_surface_D, 50);
    assert.equal(m.observed.value, 1); near(m.observed.interval.lower, 0.9285, 2e-3); assert.equal(m.observed.interval.upper, 1);
    assert.equal(m.controllability_criterion_holds.x, 50); assert.equal(m.language_criterion_holds.x, 50);
    assert.deepEqual(m.stopped_early_beside_the_results, { START_SURFACE_NOT_READY: 0, INTERRUPTED: 0, STUB_NO_BUNDLE: 0 });
    for (const p of cond(m.condition_id).predicates) assert.equal(m.predicates[p].true, 50);
  }
  for (const x of r.cross_surface_consistency) { assert.equal(x.pairs_evaluable, 50); assert.equal(x.pair_categories.CONSISTENT, 50); assert.equal(x.consistent.value, 1); }
  assert.equal(r.cross_surface_consistency.length, 5);
  assert.deepEqual(r.controllability.map((c) => c.value), ['explicit selectable', 'explicit selectable']);
  const api = r.conditions.filter((m) => m.surface === 'api');
  assert.equal(api.length, 5);
  for (const m of api) assert.equal(m.route_default_A1.x, 50);
});

test('the controllability predicates are the ones of E12-D-21 and the language criterion is every other predicate of the cell', () => {
  assert.deepEqual(CONTROLLABILITY_PREDICATES, { api: ['A0', 'A1'], web: ['P-LANG', 'P-PRICE', 'P-CHECKOUT'] });
  const r = evaluate(cfg, attemptsFor());
  const ch = r.conditions.find((m) => m.condition_id === 'E12-SUT01-WEB-CH');
  assert.deepEqual(ch.controllability_predicates, ['P-LANG', 'P-PRICE', 'P-CHECKOUT']);
  assert.deepEqual(ch.language_predicates, ['P-DIR', 'P-NAV', 'P-NAMES', 'P-TOGGLE']);
  const jp = r.conditions.find((m) => m.condition_id === 'E12-SUT01-API-JP');
  assert.deepEqual(jp.language_predicates, ['A2']);
});

test('a failed price predicate: NOT_OBSERVED stays in the denominator, the criterion fails in that cell only, the pair deviates on the web side, and the script gives no controllability value', () => {
  const id = 'E12-SUT01-WEB-MX';
  const r = evaluate(cfg, attemptsFor({ [id]: (n) => (n === 7 ? { override: { 'P-PRICE': false } } : undefined) }));
  assert.deepEqual(r.violations, []);
  const m = r.conditions.find((x) => x.condition_id === id);
  assert.equal(m.reached_the_surface_D, 50); assert.equal(m.category_counts.NOT_OBSERVED, 1); near(m.observed.value, 0.98, 1e-12);
  assert.deepEqual(m.failing_predicate_counts, { 'P-PRICE': 1 });
  assert.equal(m.controllability_criterion_holds.x, 49); assert.equal(m.language_criterion_holds.x, 50);
  const x = r.cross_surface_consistency.find((c) => c.market === 'MX');
  assert.equal(x.pair_categories.WEB_ONLY_DEVIATES, 1); assert.equal(x.pair_categories.CONSISTENT, 49); near(x.consistent.value, 0.98, 1e-12);
  const web = r.controllability.find((c) => c.surface === 'web');
  assert.equal(web.value, 'NOT_DETERMINED_BY_SCRIPT'); assert.deepEqual(web.cells_where_the_criterion_does_not_hold_in_every_classified_execution, [id]);
  assert.equal(r.controllability.find((c) => c.surface === 'api').value, 'explicit selectable');
});

test('early stops are reported beside the results and never added to the denominator; the pairs that involve them are not evaluable', () => {
  const id = 'E12-SUT01-API-MX';
  const r = evaluate(cfg, attemptsFor({ [id]: (n) => (n === 1 ? { category: 'START_SURFACE_NOT_READY' } : n === 2 ? { category: 'INTERRUPTED_METHOD' } : n === 3 ? { category: 'STUB_NO_BUNDLE' } : undefined) }));
  assert.deepEqual(r.violations, []);
  const m = r.conditions.find((x) => x.condition_id === id);
  assert.equal(m.T, 50); assert.equal(m.reached_the_surface_D, 47);
  assert.deepEqual(m.stopped_early_beside_the_results, { START_SURFACE_NOT_READY: 1, INTERRUPTED: 1, STUB_NO_BUNDLE: 1 });
  assert.deepEqual(m.interrupted_counts, { INTERRUPTED_METHOD: 1 });
  assert.equal(m.observed.x, 47); assert.equal(m.observed.n, 47); assert.equal(m.observed.value, 1);
  assert.equal(m.observed_over_all_executions_run.x, 47); assert.equal(m.observed_over_all_executions_run.n, 50);
  const x = r.cross_surface_consistency.find((c) => c.market === 'MX');
  assert.equal(x.pairs_evaluable, 47); assert.equal(x.pair_categories.NOT_EVALUABLE, 3); assert.equal(x.pair_categories.CONSISTENT, 47);
  assert.equal(r.controllability.find((c) => c.surface === 'api').value, 'explicit selectable');
});

test('a NOT_APPLICABLE predicate is left out of the conjunction and of the criterion; an absent predicate does not hold', () => {
  const id = 'E12-SUT01-WEB-US';
  const r = evaluate(cfg, attemptsFor({ [id]: (n) => (n === 5 ? { override: { 'P-NAV': 'NOT_APPLICABLE' } } : undefined) }));
  assert.deepEqual(r.violations, []);
  const m = r.conditions.find((x) => x.condition_id === id);
  assert.equal(m.category_counts.OBSERVED, 50); assert.equal(m.language_criterion_holds.x, 50);
  assert.equal(m.predicates['P-NAV'].not_applicable, 1); assert.equal(m.predicates['P-NAV'].true, 49);
  assert.equal(m.predicates['P-NAV'].proportion_true.n, 49);
});

test('an empty condition is NOT_ESTIMABLE (never 0) and is reported by the consistency checks', () => {
  const r = evaluate(cfg, attemptsFor().filter((a) => a.condition_id !== 'E12-SUT01-API-SA'));
  const m = r.conditions.find((x) => x.condition_id === 'E12-SUT01-API-SA');
  assert.equal(m.T, 0); assert.equal(m.observed.value, 'NOT_ESTIMABLE'); assert.equal(m.observed.interval, 'NOT_ESTIMABLE');
  assert.ok(r.violations.some((v) => v.includes('no attempt record for EX0001')));
  assert.equal(r.controllability.find((c) => c.surface === 'api').value, 'NOT_DETERMINED_BY_SCRIPT');
});

test('violations: undeclared category, repeated pair, wrong attempt, match flag disagreeing, unknown condition, category against the conjunction, predicate set, failing list, result value', () => {
  const a = attemptsFor();
  a[0].outcome_category = 'S_SOMETHING';
  a[1].execution_id = a[2].execution_id;
  a[3].attempt = 2;
  a[4].matches_expected = false;
  a.push({ ...a[10], condition_id: 'E12-NOPE', run_id: 'x' });
  a[5].outcome_category = 'NOT_OBSERVED'; a[5].matches_expected = false;                  // every predicate true, so the conjunction says OBSERVED
  delete a[6].predicates['A1'];                                                              // not the configured set
  a[7].failing_predicates = ['A0'];                                                          // no predicate is false
  a[8].predicates['A2'] = 'MAYBE';
  const v = evaluate(cfg, a).violations.join('\n');
  for (const frag of ['is not in the declared set', 'repeated (execution_id, attempt) pair', 'is not 1', 'matches_expected', 'is not in the conditions table',
                      'disagrees with the conjunction of the predicates', 'are not the configured', 'failing_predicates disagree', 'has the result']) assert.ok(v.includes(frag), frag);
});

test('toolchain drift is reported per condition and per tool, the recorded prices and html facts are counted, and the z of the interval is the 95 percent value', () => {
  const a = attemptsFor();
  a[0].toolchain = { python3: '3.12.17' };
  const r = evaluate(cfg, a);
  assert.deepEqual(r.toolchain_drift_confounds[cfg.conditions[0].condition_id].python3, ['3.12.16', '3.12.17']);
  const web = r.conditions.find((m) => m.condition_id === 'E12-SUT01-WEB-JP');
  assert.deepEqual(web.recorded_price_strings.strings_per_item.p01, { '1.00': 50 });
  assert.equal(web.recorded_price_strings.distinct_strings_per_item.p01, 1);
  assert.deepEqual(web.recorded_html, { 'ja/ltr': 50 });
  assert.equal(WILSON_Z, 1.959963984540054);
});

test('the no-data cells carry the reason and the evidence ids only: no E01 score and no structural scope note is restated (E12-D-7)', () => {
  const r = reasonsOnly(raw.other_ecosystems_cells);
  assert.deepEqual(Object.keys(r), ['SUT-02', 'SUT-05', 'SUT-03', 'SUT-04', 'SUT-06']);
  assert.equal(r['SUT-02'].reason, 'not executed, scope and time');
  assert.deepEqual(r['SUT-02'].evidence_ids, ['SUT02-EV-0020', 'SUT02-EV-0021']);
  assert.deepEqual(r['SUT-05'].evidence_ids, ['SUT05-EV-0013', 'SUT05-EV-0014', 'SUT05-EV-0015']);   // the source names the range "SUT05-EV-0013 to SUT05-EV-0015"
  assert.equal(r['SUT-04'].reason, 'no condition configured');
  assert.deepEqual(r['SUT-04'].evidence_ids, ['SUT04-EV-0025', 'SUT04-EV-0026']);
  for (const v of Object.values(r)) assert.ok(!/Score|structural|OTHER_STRUCTURAL/.test(JSON.stringify(v)));
  const o = reasonsOnly(raw.sut01_other_surfaces_cells);
  assert.equal(o.android.reason, 'not executed, scope and time');
  assert.deepEqual(o.android.evidence_ids, ['SUT01-EV-0028']);
});
