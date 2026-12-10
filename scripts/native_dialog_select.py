"""Fail-closed selection of a real Windows common-dialog action."""


def action_id(labels):
    if labels == {'cancel'}:
        return '2'
    if labels in ({'open'}, {'save'}):
        return '1'
    raise ValueError('unsupported native dialog action')


def normalized_label(value):
    return value.replace('&', '').strip().casefold()


def eligible(record, labels):
    return (record['type'] in ('Button', 'SplitButton')
            and record['visible'] and record['enabled']
            and normalized_label(record['name']) in labels)


def select_action(records, labels):
    """Return unique matching index; prefer standard dialog IDs to name alone."""
    expected = action_id(labels)
    valid = [i for i, r in enumerate(records) if eligible(r, labels)]
    exact = [i for i in valid if records[i]['id'] == expected]
    if exact:
        return exact[0] if len(exact) == 1 else None
    return valid[0] if len(valid) == 1 else None
