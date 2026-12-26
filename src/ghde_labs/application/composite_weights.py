"""Common compatibility rule for extending composite evaluator membership."""
from ..learning.evaluation.engine import measurement_selection


def resolve_weights(full_selection, selection, custom, saved_token):
    ids={c['id'] for c in selection['evaluators'] if c['enabled']}
    if custom is not None and saved_token==selection['token'] and set(custom)==ids:
        return custom,'custom'
    if custom is not None:
        legacy=measurement_selection(full_selection,purpose='legacy')
        legacy_ids={c['id'] for c in legacy['evaluators'] if c['enabled']}
        if saved_token==legacy['token'] and set(custom)==legacy_ids and legacy_ids<ids:
            # Existing explicit weights remain unchanged until the trainer
            # assigns a weight to newly integrated evaluators.
            return {eid:custom.get(eid,0) for eid in ids},'preserved_weights'
    return {eid:1 for eid in ids},'selection_changed' if custom is not None else 'equal'
