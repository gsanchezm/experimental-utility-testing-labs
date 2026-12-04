# derived-data/ — Reproducible Transformations of Raw Data

Study: Experimental Utility of Software-Testing Laboratory Ecosystems (EUS-2026-001). Protocol v1/v2 FROZEN-PRE-DATA (protocol/change-control-v1.md). This directory holds datasets derived from raw-data/ for each campaign and system under test (SUT).

## Rules

1. **Derived datasets are reproducible transformations of raw data.** Every file here can be regenerated from raw-data/ by running the named transformation script. A file that cannot be regenerated that way is not a derived dataset and does not belong here.
2. **Transformation scripts must be version controlled** and live in analysis/ (analysis/README.md). A dataset produced by an unversioned or ad-hoc step is invalid.
3. **Every derived dataset must identify its source campaign and raw inputs.** Each dataset carries a provenance header (a leading comment block, for formats that allow one) or a sidecar file `<dataset>.provenance.yaml` listing:
   - raw input paths, relative to the repository root, under raw-data/
   - campaign id(s) and SUT id(s) covered
   - transformation script path (under analysis/) and its version identifier
   - date generated (YYYY-MM-DD)
   - protocol version the inputs were collected under
   - correction records applied, if any (raw-data/README.md, "Correction records")
4. Derived data never replaces raw evidence (AGENT-INSTRUCTIONS.md rules 6–8). Regenerating a derived dataset overwrites only the derived file; raw inputs are untouched.
5. Derived datasets are per-dimension. No file here may contain a composite, weighted, or aggregated Experimental Utility score, index, or ranking (protocol/statistical-analysis-plan-v1.md).

## Layout (candidate — not frozen)

- derived-data/<campaign-id>/... — datasets derived from the corresponding raw-data/<campaign-id>/ tree.
- derived-data/adjudication/ — output of ADJUDICATOR-EU-01 (protocol/agent-governance-v1.md); created when adjudication starts, not before.
- derived-data/corrections/ — candidate location for correction records (raw-data/README.md).

Exact layout: TBD before freeze.

## Current status

- E01 derived data exists and is closed to ordinary modification (E01 campaign FROZEN 2026-09-18): `derived-data/adjudication/<SUT>/adjudication.json` (six first-run ADJUDICATOR-EU-01 outputs), `derived-data/adjudication-rulings/E01-HR-01.json` and `E01-HR-02.json` (human rulings), `derived-data/e01-adjudicated-matrix/E01-adjudicated-matrix.json` (sha256 88a062ebac5af2a659c8396d70b36137c8a8d4d9c30569a325b742f98ccbe589) with its provenance sidecar, and `derived-data/h1-analysis/H1-result.json` (sha256 8684deefc09faa4ba209546c4223f0cd1ec969de0a4d091bb92e3b6dbf137be5) with its sidecar. E03 derived data exists since 2026-10-29, after the E03 campaign freeze: `derived-data/E03-resetability/required-actions-reset-per-attempt.csv` (one row per imported attempt bundle, 350 rows) and `derived-data/h2-analysis/H2-reset-result.json` (H2, reset side), each with its provenance sidecar, both produced by `analysis/h2-analysis/compute-h2.js` from the frozen `raw-data/E03-resetability/`. E02 derived data exists since 2026-11-12, after the E02 campaign freeze: `derived-data/E02-state-establishment/required-actions-establish-per-attempt.csv` (one row per imported attempt bundle, 500 rows) and `derived-data/h2-analysis/H2-establish-result.json` (H2, establish side), each with its provenance sidecar, both produced by `analysis/h2-analysis/compute-h2-establish.js` from the frozen `raw-data/E02-state-establishment/`. Transformation scripts live in analysis/.
- E09 derived data (H5, E09 contribution): `derived-data/h5-analysis/H5-e09-result.json` and `derived-data/E09-accessibility/detections-per-attempt.csv`, each with a provenance sidecar naming the raw tree, the script and its blob sha (analysis/h5-analysis/compute-h5-e09.js).
- E11 derived data (H5, E11 contribution, descriptive): `derived-data/h5-analysis/H5-e11-result.json` and `derived-data/E11-security/outcomes-per-attempt.csv` (one row per imported attempt bundle, 700 rows), each with a provenance sidecar naming the raw tree, the script and its blob sha (analysis/h5-analysis/compute-h5-e11.js; it requires the pure core analysis/h3-analysis/h3-metrics.js for the Wilson interval and does not modify it).

- E08 derived data (H5, E08 contribution, descriptive): `derived-data/h5-analysis/H5-e08-result.json` and `derived-data/E08-performance/outcomes-per-attempt.csv` (one row per imported attempt bundle, 200 rows), each with a provenance sidecar naming the raw tree, the script and its blob sha (analysis/h5-analysis/compute-h5-e08.js; it requires the pure core analysis/h3-analysis/h3-metrics.js for the Wilson interval and does not modify it).
- E10 derived data (H5, E10 contribution, descriptive): `derived-data/h5-analysis/H5-e10-result.json` and `derived-data/E10-visual/outcomes-per-attempt.csv` (one row per imported attempt bundle, 200 rows), each with a provenance sidecar naming the raw tree, the script and its blob sha (analysis/h5-analysis/compute-h5-e10.js; it requires the pure core analysis/h3-analysis/h3-metrics.js for the Wilson interval and does not modify it).
- E05 derived data (H3, E05 contribution): `derived-data/h3-analysis/H3-e05-result.json` and `derived-data/E05-determinism/outcomes-per-attempt.csv` (one row per imported attempt bundle, 650 rows), each with a provenance sidecar naming the raw tree, the script and its blob sha (analysis/h3-analysis/compute-h3-e05.js; the pure core is analysis/h3-analysis/h3-metrics.js).
- E04 derived data (TSRR, descriptive, no hypothesis label): `derived-data/E04-repeatability/TSRR-e04-result.json` and `derived-data/E04-repeatability/outcomes-per-attempt.csv` (one row per imported attempt bundle, 650 rows), each with a provenance sidecar naming the raw tree, the script and its blob sha (analysis/e04-tsrr-analysis/compute-tsrr-e04.js; it requires the pure core analysis/h3-analysis/h3-metrics.js for the Wilson interval and does not modify it).
- Tracked by git; .gitignore re-includes derived-data/** after its noise patterns.
- E07 derived data (continuity proportions, descriptive; the continuity variable belongs to the cross-layer part of H4, but no confirmatory comparison is evaluable, so no hypothesis is evaluated): `derived-data/E07-cross-layer-continuity/continuity-e07-result.json` and `derived-data/E07-cross-layer-continuity/outcomes-per-attempt.csv` (one row per imported attempt bundle, 200 rows), each with a provenance sidecar naming the raw tree, the script and its blob sha (analysis/e07-continuity-analysis/compute-continuity-e07.js; it requires the pure core analysis/h3-analysis/h3-metrics.js for the Wilson interval and does not modify it).

- E06 derived data (parity proportions, descriptive; the cross-platform part of H4, with the one comparison of the campaign configuration, SUT-01 versus SUT-02, by risk difference and Fisher exact test, descriptive in weight and with no verdict): `derived-data/E06-cross-platform-parity/parity-e06-result.json`, `derived-data/E06-cross-platform-parity/outcomes-per-execution.csv` (one row per imported execution, 200 rows) and `derived-data/E06-cross-platform-parity/parity-pairs.csv` (one row per pair by index, 100 rows), each with a provenance sidecar naming the raw tree, the script and its blob sha (analysis/e06-parity-analysis/compute-parity-e06.js; it requires the pure core analysis/h3-analysis/h3-metrics.js for the Wilson interval and does not modify it).
- E12 derived data (descriptive, no hypothesis label): `derived-data/E12-localization-i18n/localization-e12-result.json` and `derived-data/E12-localization-i18n/outcomes-per-attempt.csv` (one row per imported attempt bundle, 500 rows), each with a provenance sidecar naming the raw tree, the script and its blob sha (analysis/e12-localization-analysis/compute-localization-e12.js; it requires the pure core analysis/h3-analysis/h3-metrics.js for the Wilson interval and does not modify it).
