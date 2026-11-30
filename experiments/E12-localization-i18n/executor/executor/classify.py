"""E12 classification: the cell outcome of an execution and its mapping onto the run manifest outcome (schemas/run-manifest.schema.v2.json).

DRAFT (operation OP-PREP-E12). The outcome categories are the ones of the conditions file (outcome_values) and are fixed before any run:

  OBSERVED                  every predicate of the cell holds (E12-D-9)
  NOT_OBSERVED              at least one predicate fails; the failing predicate ids are recorded and no cause is inferred
  START_SURFACE_NOT_READY   the surface could not be reached, so the execution is outside the denominator and is reported beside the results
  INTERRUPTED_<PHASE>       an exception of the harness or of the client stopped the execution inside the phase named
  STUB_NO_BUNDLE            an execution began and its bundle could not be completed; the stub keeps it in the counts

No attribution is introduced (campaign-configuration-draft.md, section 3g).
"""
OBSERVED = 'OBSERVED'
NOT_OBSERVED = 'NOT_OBSERVED'
START_NOT_READY = 'START_SURFACE_NOT_READY'
STUB = 'STUB_NO_BUNDLE'
PHASES = ('starting-state', 'method', 'classification')


def interrupted(phase):
    return 'INTERRUPTED_' + phase.upper().replace('-', '_')


def cell_label(predicates):
    """Conjunction of the predicates of the cell; a NOT_APPLICABLE predicate is left out. An empty conjunction is not an observation."""
    judged = [p for p in predicates if p['result'] in (True, False)]
    if not judged:
        return NOT_OBSERVED
    return OBSERVED if all(p['result'] is True for p in judged) else NOT_OBSERVED


def failing_ids(predicates):
    return [p['id'] for p in predicates if p['result'] is False]


def phase_of(label):
    if label in (OBSERVED, NOT_OBSERVED):
        return 'classification'
    if label == START_NOT_READY:
        return 'starting-state'
    if label.startswith('INTERRUPTED_'):
        return label[len('INTERRUPTED_'):].lower().replace('_', '-')
    return 'none'


def counted_in_denominator(label):
    """The denominator of the proportion observed: executions that reached the surface (E12-D-9). A stop before the surface is read stays out."""
    return label in (OBSERVED, NOT_OBSERVED)


def expected_text(c):
    return (f'every predicate of the cell holds ({", ".join(c["predicates"])}): the market {c["market"]} shows its currency {c["currency"]} with '
            f'{c["decimal_places"]} decimals and the text in its language ({c["default_language"]}) as read from the pinned SUT-01 source '
            f'(expected-outcomes file); {"api" if c["surface"] == "api" else "web"} surface')


def observed_text(label, predicates, reason=None):
    if label in (OBSERVED, NOT_OBSERVED):
        failed = failing_ids(predicates)
        return f'{label}: {len(predicates) - len(failed)} of {len(predicates)} predicates hold' + (f'; failing: {", ".join(failed)}' if failed else '')
    return f'{label}: {reason}' if reason else label


def manifest_outcome(c, label, predicates, reason=None):
    """The outcome object of the run manifest. status follows the schema: SUCCESS and FAILURE describe the cell outcome, ABORTED a stop before
    the surface was read, ERROR an interruption or a stub."""
    if label == OBSERVED:
        status, matches = 'SUCCESS', True
    elif label == NOT_OBSERVED:
        status, matches = 'FAILURE', False
    elif label == START_NOT_READY:
        status, matches = 'ABORTED', None
    else:
        status, matches = 'ERROR', None
    return {'status': status, 'expected': expected_text(c), 'observed': observed_text(label, predicates, reason),
            'matches_expected': matches, 'outcome_category': label}
