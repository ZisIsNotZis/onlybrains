"""Offline, exploratory check of suffix-consistent errors in both checkpoint cohorts."""
import json
import tarfile

import ob_focus
import ob_message
from ob_complexity import ROOT, compose, parse, task
from ob_confirm_routes import ci

ARMS = ('sent', 'hidden', 'self', 'free')


def audit(archive, name, protocol):
    rows = []
    for seed in protocol.SEEDS:
        _, mid, end = protocol.setup(seed)
        answers = {}
        for arm in ('checkpoint', 'guess', *ARMS):
            path = f'runs/p2/{name}/{seed}-{arm}.jsonl'
            record = json.load(archive.extractfile(path))
            value = parse(record['content'], 1)
            if not (record['ok'] and record['model'] == 'default'
                    and record['finish'] == 'stop' and value):
                raise ValueError(f'Unscorable response in {path}')
            answers[arm] = value[0]
            if arm == 'checkpoint':
                checkpoint = record['content']
            if arm in ('sent', 'hidden'):
                label = ('Peer checkpoint answer: ' if name == 'message'
                         else 'Position after six maps from peer: ')
                expected = checkpoint if arm == 'sent' else 'unavailable.'
                prompt = record['messages'][-1]['content']
                if f'\n{label}{expected}\n' not in prompt:
                    raise ValueError(f'Unexpected checkpoint in {path}')
        suffix = task(2, seed)['paths'][0]['permutations'][6:12]
        predicted = compose(suffix, answers['checkpoint']) if answers['checkpoint'] in range(10) else None
        if compose(suffix, mid) != end or (predicted == end) != (answers['checkpoint'] == mid):
            raise ValueError(f'Inconsistent permutation for {seed}')
        rows.append(dict(seed=seed, mid=mid, end=end, predicted=predicted, **answers))

    wrong = [r for r in rows if r['predicted'] is not None and r['predicted'] != r['end']]
    matches = {k: [int(r[k] == r['predicted']) for r in wrong] for k in ARMS}
    delta = [a-b for a, b in zip(matches['sent'], matches['hidden'])]
    invalid = {k: sum(r[k] not in range(10) for r in rows) for k in ('checkpoint', 'guess', *ARMS)}
    valid_delta = [int(r['sent'] in range(10)) - int(r['hidden'] in range(10)) for r in rows]
    correct = {k: sum(r[k] == r['end'] for r in rows) for k in ARMS}
    return dict(n=len(rows), invalid=invalid, correct=correct,
                valid_sent_only=valid_delta.count(1), valid_hidden_only=valid_delta.count(-1),
                valid_delta_ci=ci(valid_delta, 330),
                wrong=len(wrong), matches={k: sum(v) for k, v in matches.items()},
                sent_only=delta.count(1), hidden_only=delta.count(-1),
                paired_ci=ci(delta, 330), rows=rows)


if __name__ == '__main__':
    with tarfile.open(ROOT / 'analysis/checkpoints.tar.gz') as archive:
        print(json.dumps({name: audit(archive, name, protocol)
                          for name, protocol in [('message', ob_message), ('focus', ob_focus)]},
                         indent=2))
