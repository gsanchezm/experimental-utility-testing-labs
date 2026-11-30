"""E12-localization-i18n executor: the realization interface and the attempt loop.

DRAFT (operation OP-PREP-E12), derived from the E10 attempt loop. One job runs the N executions of one condition sequentially on one shared
instance. One execution is the block order starting-state (the surface is reached), method (the reads of the surface), classification (the
predicates and their conjunction), record. A starting-state that does not hold stops that execution with START_SURFACE_NOT_READY; an
exception of the harness or of the client is INTERRUPTED_<PHASE>; a predicate that does not hold is a recorded NOT_OBSERVED, never an
interruption. The job goes on with the next execution; only a failure of the job itself stops the job. Every execution writes its bundle
completely, run-manifest.json last, before the next one starts.
"""
import json
import os
import signal
import traceback

from . import classify, common, config, instance


class Realization:
    """One condition's realization (api or web). `PLATFORM` is the manifest platform; `SURFACE` names the surface in instance.json."""
    PLATFORM = None
    SURFACE = None
    PAIRS = ()

    def __init__(self, job):
        self.job = job

    def open(self):
        """Once per job, before the first execution (the web realization starts the browser here)."""

    def bind(self, run):
        """Start of an execution."""

    def starting_state(self, run, rec):
        """Raise common.StartNotReady when the surface cannot be reached."""
        raise NotImplementedError

    def method(self, run, rec):
        """The reads of the surface. Returns the observations that evaluate() needs."""
        raise NotImplementedError

    def evaluate(self, observations):
        """The predicates of the condition, in the configured order (predicates.py)."""
        raise NotImplementedError

    def end(self, run):
        """End of an execution, whatever its outcome."""

    def close(self):
        """End of the job."""

    def components(self, run):
        return instance.components(run, list(self.PAIRS))


def _arm(seconds):
    """Per-execution budget: armed only when run.py installed the handler (a test or a bare import has none, and the default action would kill the process)."""
    if callable(signal.getsignal(signal.SIGALRM)):
        signal.alarm(seconds)


def _write_bundle(job, real, run, label, predicates, reason):
    c = job.c
    manifest_outcome = classify.manifest_outcome(c, label, predicates, reason)
    run.write_records(label, predicates, reason)
    run.copy_provenance()
    run.log('run-end', category=label)
    run.close()  # executor.log is complete before the manifest hashes it
    manifest = common.build_manifest(run, manifest_outcome, real.PLATFORM, real.components(run), c.get('related_evidence_ids') or [], c.get('behavior_class'))
    common.write_manifest(run, manifest)


def _stub(job, real, index, reason):
    """An execution that began and left no bundle gets a stub record (STUB_NO_BUNDLE), kept in the condition's counts. Written only when the
    ordinary bundle could not be written; if the stub fails too, the job reports it and exits non-zero."""
    run = common.Run(job, index)
    try:
        _write_bundle(job, real, run, classify.STUB, [], reason)
    finally:
        run.close()
    return classify.STUB


def execute(job, real, index):
    """One execution of the condition: returns the category label. The manifest of the execution exists whenever this function returns."""
    run = common.Run(job, index)
    label, predicates, reason = None, [], None
    try:
        instance.write_evidence(run)
        real.bind(run)
        _arm(config.WATCHDOG_S[real.PLATFORM])
        try:
            with run.phase('starting-state', 'the surface of the condition is reached') as rec:
                real.starting_state(run, rec)
            with run.phase('method', 'the reads of the surface in the fixed order of the condition') as rec:
                observations = real.method(run, rec)
            with run.phase('classification', 'the predicates of the condition and their conjunction') as rec:
                predicates = real.evaluate(observations)
                label = classify.cell_label(predicates)
                rec['observation'] = {'category': label, 'failing': classify.failing_ids(predicates)}
                run.jsonfile('predicates', {'predicate_version': _predicate_version(), 'predicates': predicates})
        except common.StartNotReady as e:
            label, reason = classify.START_NOT_READY, str(e)
        except common.PhaseFailure as f:
            label, reason = classify.interrupted(f.phase), f.cause
        except Exception as e:  # noqa: BLE001 - the watchdog or a harness fault between two blocks: an interruption of the phase running
            run.log('error', traceback=traceback.format_exc())
            label = classify.interrupted(run.phase_name or 'starting-state')
            reason = f'interrupted between blocks in {run.phase_name}: {e.__class__.__name__}: {e}'
        finally:
            _arm(0)
        try:
            real.end(run)
        except Exception as e:  # noqa: BLE001 - evidence only
            run.notes.append(f'end of execution: {e.__class__.__name__}: {e}')
        _write_bundle(job, real, run, label, predicates, reason)
        return label
    except Exception as e:  # noqa: BLE001 - the bundle itself could not be written
        run.close()
        why = f'the bundle of {run.run_id} could not be completed: {e.__class__.__name__}: {e}'
        print(why, flush=True)
        return _stub(job, real, index, why)


def _predicate_version():
    from . import predicates
    return predicates.PREDICATE_VERSION


def summarize(job, results):
    counts, phases = {}, {}
    for r in results:
        counts[r['category']] = counts.get(r['category'], 0) + 1
        phases[r['phase']] = phases.get(r['phase'], 0) + 1
    in_denominator = sum(1 for r in results if classify.counted_in_denominator(r['category']))
    return {'record': 'condition summary (counts only; no interpretation)', 'condition': job.env.condition, 'sut': job.env.sut,
            'record_class': job.env.record_class, 'attempt': job.env.attempt, 'executions_planned': job.planned,
            'executions_run': len(results), 'categories': counts, 'phases': phases, 'reached_the_surface': in_denominator,
            'executions': results, 'notes': job.notes}


def run_job(job, real):
    """Run the executions first..last of the condition. Returns the list of per-execution results."""
    results = []
    real.open()
    try:
        for index in range(job.first, job.last + 1):
            label = execute(job, real, index)
            results.append({'run_id': job.env.run_id(index), 'category': label, 'phase': classify.phase_of(label)})
            print(f'{job.env.run_id(index)}: {label}', flush=True)
    finally:
        real.close()
        instance.collect_logs(job, os.path.join(job.env.output_dir, 'sut-logs'))
        summary = summarize(job, results)
        with open(os.path.join(job.env.output_dir, 'condition-summary.json'), 'w', encoding='utf-8') as f:
            f.write(job.scrub(json.dumps(summary, indent=2, ensure_ascii=False)))
    return results
