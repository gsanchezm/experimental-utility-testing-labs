#!/usr/bin/env node
'use strict';
/*
 * analysis/e12-localization-analysis/compute-localization-e12.js
 *
 * Descriptive analysis of E12-localization-i18n for study EUS-2026-001 (campaign FROZEN, 500 imported bundles of 10 conditions on
 * SUT-01). It is the loader and command-line driver of the "Reporting" paragraph of the campaign configuration
 * (experiments/E12-localization-i18n/README.md, "Campaign configuration", "Order, records, reporting"), written after the freeze and
 * run only on a separate instruction of the human research lead. It reads the frozen bundles and reports, per condition and as a
 * table of counts: the executions per recorded category, the proportion of executions observed (OBSERVED over the executions that
 * reached the surface, Wilson 95% interval, N), each predicate beside it, and the executions in which the predicates of the two
 * criteria of decision E12-D-21 hold; per market the cross-surface consistency (web P-NAMES and P-PRICE against api A2, E12-D-6, RQ4)
 * as a separate proportion; A1, the route default, on its own; the dependent variable "locale selection controllability" as one value
 * per ecosystem and surface; and the cells of the other ecosystems and surfaces as "no data" with the reason that the conditions file
 * records. Descriptive only: no hypothesis label applies (E12-D-16).
 *
 * Pre-registered rules applied here (the text is the campaign configuration and the decisions record; none is chosen after the data):
 *   - Outcome of an execution (E12-D-9): the category recorded by the executor, never re-mapped: OBSERVED when every predicate of the
 *     cell holds, NOT_OBSERVED when at least one fails, START_SURFACE_NOT_READY, INTERRUPTED_<PHASE>, STUB_NO_BUNDLE.
 *   - Denominator: the executions that reached the surface and were classified, that is OBSERVED and NOT_OBSERVED (classify.py,
 *     counted_in_denominator; the README: "the executions of the condition that reached the surface ... executions that stop early are
 *     reported beside the results with their count and never added to the denominator"). Every other category is reported beside, with
 *     its count and by name. No execution is excluded; an empty denominator gives NOT_ESTIMABLE, never 0. The proportion over all
 *     executions run (T) is also reported, apart, because the two readings of "kept in the counts" for an interrupted execution differ.
 *   - A predicate that a surface cannot show is NOT_APPLICABLE and is left out of the conjunction (none is configured).
 *   - Criteria of E12-D-21, fixed before the first run: "explicit selectable" when the market is chosen by an explicit input (the market
 *     button of the login page on web, the X-Country-Code header on api: a design fact recorded in the campaign configuration, not
 *     computed here) and the predicates that depend on it hold in the cell: A0 and A1 on api, P-LANG, P-PRICE and P-CHECKOUT on web
 *     (D-21 names "A1 currency and prices"; A1 is taken whole, so the English name and description check is part of it, which can
 *     only make the criterion stricter). The language criterion is reported separately: every other predicate of the cell (A2, A3
 *     on api; P-DIR, P-NAV, P-NAMES, P-TOGGLE on web). An execution holds a criterion only when every predicate of that criterion
 *     that is configured for the cell is recorded true; a predicate that is absent from the record (an interrupted execution) does not hold.
 *   - Cross-surface consistency (E12-D-6): per market, the execution k of the web condition is paired with the execution k of the api
 *     condition (a reporting convention: the 50 executions of the two conditions are independent, nothing is shared between them); the
 *     pair is CONSISTENT when web P-NAMES and P-PRICE and api A2 are all true. The marginals (web P-NAMES and P-PRICE, api A2) are
 *     reported beside, so the result does not depend on the pairing.
 *   - The value of the controllability of an ecosystem and surface is "explicit selectable" only when, in each of the five market
 *     cells of the surface, the controllability predicates hold in every classified execution; otherwise the script gives no value
 *     (NOT_DETERMINED_BY_SCRIPT) with the failing cells, because the other two values need facts that no predicate records.
 *   - Not computed, not compared, not pooled: no composite, ranking, hypothesis label, test, p-value or effect size, no combination
 *     with the E01 level (E12-D-7), no cross-ecosystem comparison, no pooled rate across conditions.
 *
 * The Wilson interval and the toolchain drift check come from the pure core analysis/h3-analysis/h3-metrics.js, which this script requires
 * and does not modify (rate() and distinctToolchain() only).
 *
 * Fails loudly on: a raw-data tree that differs from the pinned tree of the freeze commit or has uncommitted changes; a Campaign
 * configuration section that differs from the pinned digest (at HEAD and at the START commit); a conditions file that differs from its
 * pinned digest; E12 not FROZEN in the study manifest; a set of run directories that is not the 500 expected, or a job directory set
 * that is not the 10 expected; an attempt other than 1; a bundle whose directory name, run manifest and attempt record disagree
 * (identity, category, status, match flag); an attempt record whose sha256 differs from the one its run manifest lists; a category outside
 * the declared set; a predicate set that is not the one configured for the cell; a failing-predicate list or a category that disagrees with
 * the recorded predicate results; any violation of the consistency checks below.
 *
 * Usage: node analysis/e12-localization-analysis/compute-localization-e12.js [--check]    (--check recomputes and compares with the files on disk; writes nothing)
 * Runtime: Node.js (manifests/toolchain-manifest.yaml, scripting_runtime). Standard library only; no third-party dependency.
 */

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { execFileSync } = require('child_process');
const core = require('../h3-analysis/h3-metrics.js');

const REPO = path.resolve(__dirname, '..', '..');
const RAW = 'raw-data/E12-localization-i18n';
const OUT_JSON = 'derived-data/E12-localization-i18n/localization-e12-result.json';
const OUT_CSV = 'derived-data/E12-localization-i18n/outcomes-per-attempt.csv';
const README = 'experiments/E12-localization-i18n/README.md';
const CONDITIONS = 'experiments/E12-localization-i18n/conditions-draft.json';
const START_COMMIT = '61e1aabcd58fe109357777d59e491f0d20089420';                 // the E12 campaign START commit (E12-START-AUTH-01)
const FREEZE_COMMIT = '1ba6d0ddf94903f8abb7cc05473381b93f6315be';                // the E12 campaign freeze commit (E12-FREEZE-AUTH-01)
const RAW_TREE = 'ef31fdb79d6bb9b2db270b4ea6c7389ad51ee7d9';                      // git tree of raw-data/E12-localization-i18n at the freeze commit
const CONFIG_SHA256 = 'd89f28e8beca35d15c4bc7687d93ea691702b07a32ad55ba6ef9f13cd55704c8';
const CONDITIONS_SHA256 = '16af82a0b844fb49904b46d60c986fc6cca4b95cb8a877492c8911958b0825f8';
const WILSON_Z = 1.959963984540054;                                               // 95 percent, the repository convention
const SUT_DIRS = ['SUT-01'];
const N = 50;
const MARKETS = ['MX', 'US', 'CH', 'JP', 'SA'];
const SURFACES = ['api', 'web'];

// E12-D-21: the predicates that depend on the explicit market input; the language criterion is every other predicate of the cell.
const CONTROLLABILITY_PREDICATES = { api: ['A0', 'A1'], web: ['P-LANG', 'P-PRICE', 'P-CHECKOUT'] };
const MECHANISM = { api: 'the X-Country-Code request header', web: 'the market button of the login page' };
const CATEGORY_STATUS = { OBSERVED: 'SUCCESS', NOT_OBSERVED: 'FAILURE', START_SURFACE_NOT_READY: 'ABORTED' };      // INTERRUPTED_* and STUB_NO_BUNDLE: ERROR
const PREDICATE_COLUMNS = ['A0', 'A1', 'A2', 'A3', 'P-LANG', 'P-DIR', 'P-NAV', 'P-NAMES', 'P-PRICE', 'P-CHECKOUT', 'P-TOGGLE'];

const sha = (buf) => crypto.createHash('sha256').update(buf).digest('hex');
const fail = (m) => { console.error('FAIL: ' + m); process.exit(2); };
const readJson = (p) => JSON.parse(fs.readFileSync(p, 'utf8'));
const csvCell = (v) => {
  const s = v === null || v === undefined ? '' : typeof v === 'string' ? v : JSON.stringify(v);
  return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
};
const exId = (n) => `EX${String(n).padStart(4, '0')}`;
const declaredCategory = (c) => typeof c === 'string' && (c in CATEGORY_STATUS || c === 'STUB_NO_BUNDLE' || /^INTERRUPTED_[A-Z0-9_]+$/.test(c));
const classified = (c) => c === 'OBSERVED' || c === 'NOT_OBSERVED';           // classify.py: counted_in_denominator
const statusOf = (c) => (c in CATEGORY_STATUS ? CATEGORY_STATUS[c] : 'ERROR');
// a criterion holds when every configured predicate of it that is judged is recorded true (a NOT_APPLICABLE one is left out; an absent one is not true)
const holds = (a, ids) => { const judged = ids.filter((id) => !a.predicates || a.predicates[id] !== 'NOT_APPLICABLE'); return judged.length > 0 && judged.every((id) => a.predicates && a.predicates[id] === true); };

function nameCounts(list, pick) {
  const out = {};
  for (const a of list) { const k = pick(a); if (k !== null && k !== undefined) out[k] = (out[k] || 0) + 1; }
  return out;
}

/** The reason of a no-data cell and its evidence ids, without any E01 score or structural scope note (E12-D-7: the E12 result never restates an E01 score or record). Pure. */
function reasonsOnly(cells) {
  const out = {};
  for (const [k, s] of Object.entries(cells || {})) {
    const reason = String(s).split(' (')[0].trim();
    const text = String(s).replace(/(SUT0\d)-EV-(\d{4}) to \1-EV-(\d{4})/g, (m, sut, a, b) => { const ids = []; for (let n = Number(a); n <= Number(b); n += 1) ids.push(`${sut}-EV-${String(n).padStart(4, '0')}`); return ids.join(', '); });   // "X to Y" names a range
    out[k] = { reason, evidence_ids: Array.from(new Set(text.match(/SUT0\d-EV-\d{4}/g) || [])) };
  }
  return out;
}

/** Per-condition metrics, cross-surface consistency, controllability and the consistency violations. Pure: reads no file. */
function evaluate(cfg, attempts) {
  const byCond = {};
  for (const a of attempts) (byCond[a.condition_id] = byCond[a.condition_id] || []).push(a);
  const violations = [];
  const known = new Set(cfg.conditions.map((c) => c.condition_id));
  for (const id of Object.keys(byCond)) if (!known.has(id)) violations.push(`${id}: condition is not in the conditions table`);

  const conditions = []; const drift = {}; const cellOf = {};
  for (const cond of cfg.conditions) {
    const list = byCond[cond.condition_id] || [];
    const T = list.length;
    const ctrlIds = CONTROLLABILITY_PREDICATES[cond.surface].filter((p) => cond.predicates.includes(p));
    const langIds = cond.predicates.filter((p) => !ctrlIds.includes(p));
    const seen = new Set();
    const categoryCounts = { OBSERVED: 0, NOT_OBSERVED: 0, START_SURFACE_NOT_READY: 0, STUB_NO_BUNDLE: 0 };
    const interrupted = {};
    for (const a of list) {
      if (!declaredCategory(a.outcome_category)) violations.push(`${cond.condition_id}: ${a.run_id}: category ${JSON.stringify(a.outcome_category)} is not in the declared set`);
      else if (a.outcome_category.startsWith('INTERRUPTED_')) interrupted[a.outcome_category] = (interrupted[a.outcome_category] || 0) + 1;
      else categoryCounts[a.outcome_category] += 1;
      if (a.condition_id !== cond.condition_id) violations.push(`${cond.condition_id}: attempt ${a.run_id} names condition ${a.condition_id}`);
      if (a.attempt !== 1) violations.push(`${cond.condition_id}: ${a.run_id}: attempt ${a.attempt} is not 1`);
      const expectMatch = a.outcome_category === 'OBSERVED' ? true : a.outcome_category === 'NOT_OBSERVED' ? false : null;
      if (a.matches_expected !== expectMatch) violations.push(`${cond.condition_id}: ${a.run_id}: matches_expected ${a.matches_expected} disagrees with the category ${a.outcome_category}`);
      if (classified(a.outcome_category)) {
        const ids = Object.keys(a.predicates || {}).sort();
        if (JSON.stringify(ids) !== JSON.stringify([...cond.predicates].sort())) violations.push(`${cond.condition_id}: ${a.run_id}: the predicates ${ids.join(',')} are not the configured ${cond.predicates.join(',')}`);
        for (const [id, r] of Object.entries(a.predicates || {})) if (r !== true && r !== false && r !== 'NOT_APPLICABLE') violations.push(`${cond.condition_id}: ${a.run_id}: predicate ${id} has the result ${JSON.stringify(r)}`);
        const failing = Object.entries(a.predicates || {}).filter(([, r]) => r === false).map(([id]) => id).sort();
        if (JSON.stringify([...(a.failing_predicates || [])].sort()) !== JSON.stringify(failing)) violations.push(`${cond.condition_id}: ${a.run_id}: failing_predicates disagree with the predicate results`);
        const judged = Object.values(a.predicates || {}).filter((r) => r === true || r === false);
        const label = judged.length && judged.every((r) => r === true) ? 'OBSERVED' : 'NOT_OBSERVED';
        if (label !== a.outcome_category) violations.push(`${cond.condition_id}: ${a.run_id}: the category ${a.outcome_category} disagrees with the conjunction of the predicates (${label})`);
      }
      const key = `${a.execution_id}/${a.attempt}`;
      if (seen.has(key)) violations.push(`${cond.condition_id}: repeated (execution_id, attempt) pair ${key}`);
      seen.add(key);
    }
    for (let n = 1; n <= cond.n_planned; n += 1) if (!seen.has(`${exId(n)}/1`)) violations.push(`${cond.condition_id}: no attempt record for ${exId(n)}`);
    const interruptedTotal = Object.values(interrupted).reduce((x, y) => x + y, 0);
    const sum = Object.values(categoryCounts).reduce((x, y) => x + y, 0) + interruptedTotal;
    if (sum !== T) violations.push(`${cond.condition_id}: the category counts sum to ${sum}, not T ${T}`);

    const reached = list.filter((a) => classified(a.outcome_category));
    const D = reached.length;
    const predicateTable = {};
    for (const id of cond.predicates) {
      const t = reached.filter((a) => a.predicates[id] === true).length;
      const f = reached.filter((a) => a.predicates[id] === false).length;
      const na = reached.filter((a) => a.predicates[id] === 'NOT_APPLICABLE').length;
      predicateTable[id] = { true: t, false: f, not_applicable: na, proportion_true: core.rate(t, t + f, WILSON_Z) };
    }
    const ctrlHold = reached.filter((a) => holds(a, ctrlIds)).length;
    const langHold = reached.filter((a) => holds(a, langIds)).length;
    const d = core.distinctToolchain(list);
    if (Object.keys(d).length) drift[cond.condition_id] = d;

    const out = {
      condition_id: cond.condition_id, sut_id: cond.sut_id, surface: cond.surface, market: cond.market, default_language: cond.default_language,
      currency: cond.currency, decimal_places: cond.decimal_places, account: cond.account, n_planned: cond.n_planned, T,
      reached_the_surface_D: D,
      category_counts: categoryCounts, interrupted_counts: interrupted,
      stopped_early_beside_the_results: { START_SURFACE_NOT_READY: categoryCounts.START_SURFACE_NOT_READY, INTERRUPTED: interruptedTotal, STUB_NO_BUNDLE: categoryCounts.STUB_NO_BUNDLE },
      observed: core.rate(categoryCounts.OBSERVED, D, WILSON_Z),
      observed_over_all_executions_run: core.rate(categoryCounts.OBSERVED, T, WILSON_Z),
      predicates: predicateTable,
      controllability_predicates: ctrlIds, controllability_criterion_holds: core.rate(ctrlHold, D, WILSON_Z),
      language_predicates: langIds, language_criterion_holds: core.rate(langHold, D, WILSON_Z),
      failing_predicate_counts: nameCounts(reached.flatMap((a) => (a.failing_predicates || []).map((id) => ({ id }))), (x) => x.id)
    };
    if (cond.surface === 'api') out.route_default_A1 = predicateTable.A1.proportion_true;
    if (cond.surface === 'web') {
      const byItem = {};
      for (const a of list) for (const [item, s] of Object.entries(a.price_strings || {})) { byItem[item] = byItem[item] || {}; byItem[item][s] = (byItem[item][s] || 0) + 1; }
      out.recorded_price_strings = { note: 'the formatted text of each rendered price as read from the page, recorded and never asserted (the glyph and the exact string depend on the ICU data of the browser); executions that carry the reading: ' + list.filter((a) => a.price_strings).length,
                                     distinct_strings_per_item: Object.fromEntries(Object.entries(byItem).map(([k, v]) => [k, Object.keys(v).length])), strings_per_item: byItem };
      out.recorded_html = nameCounts(list, (a) => (a.html_lang !== null && a.html_lang !== undefined ? `${a.html_lang}/${a.html_dir}` : null));
    }
    conditions.push(out);
    cellOf[`${cond.surface}/${cond.market}`] = { cond, list, out };
  }

  // ---- cross-surface consistency per market (E12-D-6, RQ4) ---------------------------------------------------------------
  const cross = [];
  for (const market of MARKETS) {
    const web = cellOf[`web/${market}`]; const api = cellOf[`api/${market}`];
    if (!web || !api) { violations.push(`${market}: a web or an api condition is missing`); continue; }
    const byEx = (cell) => Object.fromEntries(cell.list.map((a) => [a.execution_id, a]));
    const w = byEx(web); const p = byEx(api);
    const categories = { CONSISTENT: 0, WEB_ONLY_DEVIATES: 0, API_ONLY_DEVIATES: 0, BOTH_DEVIATE: 0, NOT_EVALUABLE: 0 };
    for (let n = 1; n <= N; n += 1) {
      const a = w[exId(n)]; const b = p[exId(n)];
      if (!a || !b || !classified(a.outcome_category) || !classified(b.outcome_category)) { categories.NOT_EVALUABLE += 1; continue; }
      const webOk = holds(a, ['P-NAMES', 'P-PRICE']); const apiOk = holds(b, ['A2']);
      categories[webOk && apiOk ? 'CONSISTENT' : !webOk && apiOk ? 'WEB_ONLY_DEVIATES' : webOk && !apiOk ? 'API_ONLY_DEVIATES' : 'BOTH_DEVIATE'] += 1;
    }
    const evaluable = N - categories.NOT_EVALUABLE;
    const webReached = web.list.filter((a) => classified(a.outcome_category)); const apiReached = api.list.filter((a) => classified(a.outcome_category));
    cross.push({
      market, web_condition: web.cond.condition_id, api_condition: api.cond.condition_id,
      pairing: 'execution k of the web condition with execution k of the api condition (a reporting convention; the executions are independent)',
      pairs_evaluable: evaluable, pair_categories: categories, consistent: core.rate(categories.CONSISTENT, evaluable, WILSON_Z),
      marginals: { web_P_NAMES_and_P_PRICE: core.rate(webReached.filter((a) => holds(a, ['P-NAMES', 'P-PRICE'])).length, webReached.length, WILSON_Z),
                   api_A2: core.rate(apiReached.filter((a) => holds(a, ['A2'])).length, apiReached.length, WILSON_Z) }
    });
  }

  // ---- locale selection controllability, one value per ecosystem and surface (E12-D-21) ----------------------------------------
  const controllability = [];
  for (const surface of SURFACES) {
    const cells = cfg.conditions.filter((c) => c.surface === surface).map((c) => conditions.find((x) => x.condition_id === c.condition_id));
    const failing = cells.filter((x) => !(x.reached_the_surface_D > 0 && x.controllability_criterion_holds.x === x.reached_the_surface_D)).map((x) => x.condition_id);
    controllability.push({
      sut_id: 'SUT-01', surface, selection_mechanism: MECHANISM[surface],
      selection_mechanism_note: 'the market is chosen by an explicit input; this is a design fact recorded in the campaign configuration ("One execution"), not a computed quantity',
      controllability_predicates: CONTROLLABILITY_PREDICATES[surface], cells: cells.length,
      per_cell: cells.map((x) => ({ condition_id: x.condition_id, market: x.market, criterion_holds: x.controllability_criterion_holds })),
      cells_where_the_criterion_does_not_hold_in_every_classified_execution: failing,
      value: cells.length === MARKETS.length && failing.length === 0 ? 'explicit selectable' : 'NOT_DETERMINED_BY_SCRIPT',
      language_criterion_reported_separately: cells.map((x) => ({ condition_id: x.condition_id, market: x.market, predicates: x.language_predicates, holds: x.language_criterion_holds }))
    });
  }
  return { conditions, cross_surface_consistency: cross, controllability, toolchain_drift_confounds: drift, violations };
}

function main() {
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
  if (git('status', '--porcelain', '--', CONDITIONS, 'analysis/h3-analysis/h3-metrics.js')) fail('uncommitted changes in the conditions file or the pure core');
  const manifestStatus = fs.readFileSync(path.join(REPO, 'manifests/study-manifest.yaml'), 'utf8').match(/- id: E12-localization-i18n\n\s+status: (\w+)/);
  if (!manifestStatus || manifestStatus[1] !== 'FROZEN') fail('E12 is not FROZEN in the study manifest');

  const raw = JSON.parse(condBuf.toString('utf8'));
  if (raw.conditions.length !== 10 || raw.n_per_condition !== N) fail('the conditions file is not the locked one (10 conditions, N = 50)');
  const cfg = { ...raw, conditions: raw.conditions.map((c) => ({ ...c, n_planned: raw.n_per_condition })) };

  // ---- the 500 bundles and the 10 job directories --------------------------------------------------------------------------
  const present = fs.readdirSync(path.join(REPO, RAW)).filter((d) => !d.startsWith('.')).sort();
  if (JSON.stringify(present) !== JSON.stringify(SUT_DIRS)) fail('the SUT directories are not ' + SUT_DIRS.join(', '));
  const expectedRuns = []; const expectedJobs = [];
  for (const c of cfg.conditions) {
    expectedJobs.push(`${c.sut_id}/${c.condition_id}__job__A1`);
    for (let n = 1; n <= N; n++) expectedRuns.push(`${c.sut_id}/${c.condition_id}__${exId(n)}__A1`);
  }
  const foundRuns = []; const foundJobs = [];
  for (const sut of SUT_DIRS) {
    for (const d of fs.readdirSync(path.join(REPO, RAW, sut)).filter((x) => !x.startsWith('.')).sort()) {
      (/__job__A\d+$/.test(d) ? foundJobs : foundRuns).push(`${sut}/${d}`);
    }
  }
  if (JSON.stringify([...foundRuns].sort()) !== JSON.stringify([...expectedRuns].sort())) fail('the set of run directories is not the 500 expected');
  if (JSON.stringify([...foundJobs].sort()) !== JSON.stringify([...expectedJobs].sort())) fail('the set of job directories is not the 10 expected');

  const attempts = []; const rows = []; let filesRead = 0;
  for (const c of cfg.conditions) {
    for (let n = 1; n <= N; n++) {
      const ex = exId(n);
      const d = `${c.condition_id}__${ex}__A1`;
      const base = path.join(REPO, RAW, c.sut_id, d);
      const man = readJson(path.join(base, 'run-manifest.json'));
      const recBuf = fs.readFileSync(path.join(base, 'attempt-record.json'));
      const rec = JSON.parse(recBuf.toString('utf8'));
      filesRead += 2;
      if (man.run_id !== d || man.condition !== c.condition_id || man.campaign_id !== 'E12-localization-i18n' || man.sut_id !== c.sut_id || man.attempt !== 1) fail(d + ': identity fields of the run manifest disagree');
      if (man.platform !== c.surface) fail(d + ': the platform of the run manifest is not the surface of the condition');
      if (rec.run_id !== d || rec.condition !== c.condition_id || rec.execution_id !== ex || rec.attempt !== 1) fail(d + ': identity fields of the attempt record disagree');
      if (rec.record_class !== 'MEASURED_EXPERIMENT') fail(d + ': the attempt record is not a MEASURED_EXPERIMENT record');
      const listed = (man.artifacts || []).find((a) => a.path === `${RAW}/${c.sut_id}/${d}/attempt-record.json`);
      if (!listed || listed.sha256 !== sha(recBuf)) fail(d + ': the attempt record is not the one listed in the run manifest');
      if (!man.outcome || man.outcome.outcome_category !== rec.outcome_category) fail(d + ': the outcome category of the run manifest and of the attempt record disagree');
      if (!declaredCategory(rec.outcome_category)) fail(d + ': the category ' + JSON.stringify(rec.outcome_category) + ' is not in the declared set');
      if (man.outcome.status !== statusOf(rec.outcome_category)) fail(d + ': the status of the run manifest disagrees with the category');
      const predicates = {};
      for (const p of rec.predicates || []) predicates[p.id] = p.result;
      // the web facts, for the recorded text only (a web execution that reached the catalog)
      let facts = null;
      if (c.surface === 'web') {
        const f = fs.readdirSync(path.join(base, 'evidence')).find((x) => x.endsWith('-web-facts.json'));
        if (f) { facts = readJson(path.join(base, 'evidence', f)); filesRead += 1; }
      }
      const matches = man.outcome.matches_expected === undefined ? null : man.outcome.matches_expected;
      attempts.push({ condition_id: c.condition_id, run_id: d, execution_id: ex, attempt: 1, outcome_category: rec.outcome_category, matches_expected: matches,
                      predicates, failing_predicates: rec.failing_predicates || [], toolchain: man.toolchain,
                      price_strings: facts ? facts.item_prices || null : null, html_lang: facts && facts.html ? facts.html.lang : null, html_dir: facts && facts.html ? facts.html.dir : null });
      const row = { run_id: d, condition_id: c.condition_id, sut_id: c.sut_id, surface: c.surface, market: c.market, execution_id: ex, attempt: 1, outcome_category: rec.outcome_category,
                    matches_expected: matches, workflow_outcome_status: man.outcome.status, last_phase: rec.last_phase, reason: rec.reason, failing_predicates: (rec.failing_predicates || []).join(';') };
      for (const id of PREDICATE_COLUMNS) row['predicate_' + id] = id in predicates ? predicates[id] : null;
      rows.push(row);
    }
  }

  const evaluated = evaluate(cfg, attempts);
  if (evaluated.violations.length) { console.error(evaluated.violations.join('\n')); fail(evaluated.violations.length + ' consistency violation(s)'); }
  const conditions = evaluated.conditions;
  const sumOf = (f) => conditions.reduce((a, x) => a + f(x), 0);
  const result = {
    record: 'Descriptive analysis, E12-localization-i18n (derived dataset; produced by analysis/e12-localization-analysis/compute-localization-e12.js from the frozen raw-data/E12-localization-i18n)',
    campaign_id: 'E12-localization-i18n',
    hypothesis_id: null,
    hypothesis_note: 'No hypothesis label applies: the statistical analysis plan (protocol/statistical-analysis-plan-v1.md, section 4.3) covers no hypothesis for E12, so every comparison is EXPLORATORY and no support or non-support criterion exists or is invented (E12-D-16).',
    metric_source: 'experiments/E12-localization-i18n/README.md, "Campaign configuration" ("Predicates, rules, categories"; "Order, records, reporting"); decisions E12-D-6, E12-D-9, E12-D-16, E12-D-17, E12-D-21 (manifests/campaign-execution-decisions-v30.yaml)',
    estimators: {
      observed: 'executions with the category OBSERVED over the executions that reached the surface and were classified (OBSERVED and NOT_OBSERVED); START_SURFACE_NOT_READY, INTERRUPTED_<PHASE> and STUB_NO_BUNDLE are reported beside with their counts and never added to that denominator',
      observed_over_all_executions_run: 'the same numerator over every execution run of the condition, reported apart',
      interval: 'Wilson score interval without continuity correction, z = ' + WILSON_Z,
      NOT_ESTIMABLE: 'the rate of an empty denominator; never reported as 0',
      controllability_criterion_holds: 'executions in which every predicate of the E12-D-21 criterion that is configured for the cell is recorded true (api: A0, A1; web: P-LANG, P-PRICE, P-CHECKOUT), over the executions that reached the surface',
      language_criterion_holds: 'executions in which every other predicate of the cell is recorded true (api: A2, and A3 for CH; web: P-DIR, P-NAV, P-NAMES, and P-TOGGLE for CH)',
      cross_surface_consistency: 'per market, the pairs (execution k of the web condition, execution k of the api condition) in which web P-NAMES and P-PRICE and api A2 are all true, over the pairs in which both executions were classified'
    },
    inputs: { raw_tree: RAW, raw_git_tree: treeHead, pinned_at_commit: FREEZE_COMMIT, campaign_state: 'FROZEN', bundles: rows.length, job_directories_ignored: foundJobs.length,
              conditions_file: CONDITIONS, conditions_file_sha256: CONDITIONS_SHA256, campaign_configuration_sha256: CONFIG_SHA256,
              web_facts_files_read_for_recorded_text_only: attempts.filter((a) => a.price_strings).length },
    totals: { conditions: conditions.length, executions_run: sumOf((x) => x.T), executions_observed: sumOf((x) => x.category_counts.OBSERVED), executions_not_observed: sumOf((x) => x.category_counts.NOT_OBSERVED),
              executions_stopped_early: sumOf((x) => x.stopped_early_beside_the_results.START_SURFACE_NOT_READY + x.stopped_early_beside_the_results.INTERRUPTED + x.stopped_early_beside_the_results.STUB_NO_BUNDLE),
              note: 'counts of executions only; no pooling of rates across conditions, surfaces or markets is computed' },
    conditions,
    route_default_A1: { note: 'A1, GET /api/pizzas without X-Language, reported on its own (E12-D-17): the pinned source declares the header default en, so English is pre-registered for every market; the sentence of the E01 record SUT01-EV-0027 is not reassessed and no E01 record is edited', per_market: conditions.filter((x) => x.surface === 'api').map((x) => ({ condition_id: x.condition_id, market: x.market, A1: x.route_default_A1 })) },
    cross_surface_consistency: evaluated.cross_surface_consistency,
    locale_selection_controllability: evaluated.controllability,
    cells_without_data: { reason_source: CONDITIONS + ' (other_ecosystems_cells, sut01_other_surfaces_cells)', ecosystems: reasonsOnly(raw.other_ecosystems_cells), sut01_other_surfaces: reasonsOnly(raw.sut01_other_surfaces_cells),
                          note: 'each is reported as no data with its reason and the evidence_id that the conditions file names; none is a zero and none is a result; the E01 capability level and its structural scope note are not restated here (E12-D-7: the E01 level stays untouched; see the E01 records by evidence_id)' },
    reading_limits: 'The campaign checks the selection of a market and its observable effects against expectations pre-registered from the pinned SUT-01 source, so a near-certain result is controllability evidence of the locale selection and of the measurement, never discriminating power (campaign configuration, "Reporting"). The E12 observations and the E01 capability level are separate evidence layers and are not combined (E12-D-7). The criterion groupings above follow the text of E12-D-21; they were written into this script after the 500 executions had been recorded (all OBSERVED in the table above), and every predicate is also reported on its own, so no grouping decides a value.',
    toolchain_drift_confounds: evaluated.toolchain_drift_confounds,
    consistency_violations: evaluated.violations,
    not_computed: 'No composite score, ranking, hypothesis label, test, p-value, effect size, pooled rate across conditions, cross-ecosystem comparison or combination with the E01 level; no value of the controllability other than "explicit selectable" is assigned by the script; the two observations of the DRY_RUN screenshots of CH after the toggle (E12-D-26) are not computed from the 50 measured CH screenshots, which stay in the raw data.'
  };
  const jsonText = JSON.stringify(result, null, 2) + '\n';
  const header = ['run_id', 'condition_id', 'sut_id', 'surface', 'market', 'execution_id', 'attempt', 'outcome_category', 'matches_expected', 'workflow_outcome_status', 'last_phase', 'reason', 'failing_predicates', ...PREDICATE_COLUMNS.map((id) => 'predicate_' + id)];
  const csvText = header.join(',') + '\n' + rows.map((r) => header.map((h) => csvCell(r[h])).join(',')).join('\n') + '\n';

  if (process.argv.includes('--check')) {
    const same = (p, text) => fs.existsSync(path.join(REPO, p)) && fs.readFileSync(path.join(REPO, p), 'utf8') === text;
    const ok = same(OUT_JSON, jsonText) && same(OUT_CSV, csvText);
    console.log(ok ? 'CHECK OK: the files on disk equal the recomputation' : 'CHECK FAILED: the files on disk differ from the recomputation');
    process.exit(ok ? 0 : 3);
  }
  fs.mkdirSync(path.dirname(path.join(REPO, OUT_JSON)), { recursive: true });
  fs.writeFileSync(path.join(REPO, OUT_JSON), jsonText);
  fs.writeFileSync(path.join(REPO, OUT_CSV), csvText);
  console.log(`wrote ${OUT_JSON} (sha256 ${sha(Buffer.from(jsonText))}) and ${OUT_CSV} (sha256 ${sha(Buffer.from(csvText))}); bundles ${rows.length}, files read ${filesRead}`);
  console.log(`conditions ${conditions.length}: executions ${result.totals.executions_run}, observed ${result.totals.executions_observed}, not observed ${result.totals.executions_not_observed}; violations ${evaluated.violations.length}`);
}

module.exports = { evaluate, reasonsOnly, WILSON_Z, CONTROLLABILITY_PREDICATES };
if (require.main === module) main();
