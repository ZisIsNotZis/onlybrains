"""Depth-22 full-path versus blocked-state recovery experiment."""
from __future__ import annotations
import concurrent.futures as cf
import json, math, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import ob_holdout as api
from ob_complexity import task

api.CAP = 1024
OUT = ROOT / 'runs/p2/blocking'
SEEDS = tuple(range(800, 820))
ARMS = ('full_path', 'blocked')
BLOCKS = (7, 7, 8)
BOOT = 20000
BOOT_SEED = 220822


def apply(maps, pos):
    for p in maps:
        pos = p[pos]
    return pos


def maps_text(maps):
    return json.dumps(maps, separators=(',', ':'))


def messages(t, side, arm, step, history):
    route = t['paths'][side]
    base = f'Route {side}. Positions are integers 0 through {t["n"]-1}. '
    if arm == 'full_path':
        prompt = (base + f'Initial position: {route["start"]}. Apply all positional maps in order. '
                  'Return only JSON {"values":[one integer]}.'
                  '\nMaps: ' + maps_text(route['permutations']))
        msgs = [{'role': 'system', 'content': api.SYSTEM}, {'role': 'user', 'content': prompt}]
        if history:
            msgs.append({'role': 'assistant', 'content': history[-1]})
            action = ('Recheck the complete route and return the final position.' if step == 1 else
                      'Make a final determination of the route position after checking your earlier answers.')
            msgs.append({'role': 'user', 'content': action + ' Return only JSON {"values":[one integer]}.'})
        return msgs
    lo = sum(BLOCKS[:step]); hi = lo + BLOCKS[step]
    block = route['permutations'][lo:hi]
    if step == 0:
        context = f'Initial position: {route["start"]}. '
    else:
        context = f'The prior model answer, passed unchanged, is the current position: {history[-1]}. '
    prompt = (base + context + f'Apply this next block of maps in order (maps {lo+1} through {hi} of 22). '
              'Do not revisit or change earlier maps. Return only JSON {"values":[one integer]}.'
              '\nMaps: ' + maps_text(block))
    return [{'role': 'system', 'content': api.SYSTEM}, {'role': 'user', 'content': prompt}]


def parse(text):
    try:
        d = json.loads(text)
        if set(d) == {'values'} and type(d['values']) is list and len(d['values']) == 1 and type(d['values'][0]) is int:
            return d['values'][0]
    except (ValueError, TypeError):
        pass
    return None


def route_run(t, seed, arm, side):
    key = f'S{seed}-{arm}-R{side}'
    raw = OUT / 'raw' / (key + '.jsonl')
    logs = [json.loads(x) for x in raw.read_text().splitlines()] if raw.exists() else []
    answers = []
    truths = []
    route = t['paths'][side]
    for step in range(3):
        history = [x.get('content', '') if x.get('ok') else '[missing prior response]' for x in logs]
        msgs = messages(t, side, arm, step, history)
        if step < len(logs):
            row = logs[step]
            if row.get('messages') != msgs or row.get('step') != step:
                raise RuntimeError(f'resume request mismatch {key} step {step}')
        else:
            row = api.request(raw, msgs, 1, step)
            logs.append(row)
        if not row.get('ok'):
            answers.append(None)
        else:
            if row.get('model') != api.MODEL:
                raise RuntimeError('unexpected deployment model')
            answers.append(None if row.get('finish') == 'length' else parse(row.get('content', '')))
        if arm == 'blocked':
            lo = sum(BLOCKS[:step]); hi = lo + BLOCKS[step]
            if step == 0:
                start = route['start']
            else:
                start = answers[step-1]
            truths.append(None if start is None else apply(route['permutations'][lo:hi], start))
        else:
            truths.append(route['target'])
        if not row.get('ok'):
            # Preserve the prescribed six-call budget even after a failed response.
            # Subsequent blocked prompts pass a missing prior as an explicit missing state.
            continue
    true_states = []
    pos = route['start']
    for size in BLOCKS:
        pos = apply(route['permutations'][sum(BLOCKS[:len(true_states)]):sum(BLOCKS[:len(true_states)])+size], pos)
        true_states.append(pos)
    return dict(answers=answers, truths=truths, true_states=true_states, logs=logs)


def run_cell(seed, arm):
    key = f'S{seed}-{arm}'
    dest = OUT / 'cells' / (key + '.json')
    if dest.exists():
        return key
    t = task(2, seed)
    routes = [route_run(t, seed, arm, side) for side in range(2)]
    result = dict(seed=seed, arm=arm, target=t['target'], routes=routes)
    dest.write_text(json.dumps(result) + '\n')
    return key


def exact_mcnemar(gain, loss):
    n = gain + loss
    if not n:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(min(gain, loss) + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def exact_signflip(diffs):
    observed = abs(sum(diffs))
    counts = [0]
    for d in diffs:
        counts = [x + sign*d for x in counts for sign in (-1, 1)]
    return sum(abs(x) >= observed for x in counts) / len(counts)


def bootstrap_ci(diffs, rng):
    if not diffs:
        return [None, None]
    vals = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(BOOT))
    return [vals[int(.025 * BOOT)], vals[int(.975 * BOOT) - 1]]


def analyze():
    cells = {(json.loads(p.read_text())['seed'], json.loads(p.read_text())['arm']): json.loads(p.read_text())
             for p in (OUT / 'cells').glob('*.json')}
    paired = []
    metrics = {'joint': [], 'route': []}
    outcomes = {}
    totals = {a: dict(calls=0, failures=0, truncated=0, prompt_tokens=0, completion_tokens=0, seconds=0.0) for a in ARMS}
    for seed in SEEDS:
        per_arm = {}
        for arm in ARMS:
            c = cells.get((seed, arm))
            if c is None:
                per_arm[arm] = dict(joint=False, routes=[False, False], handoffs=[], retained=[], recovered=[])
                continue
            routeok = []
            handoffs = []
            retained = []
            recovered = []
            for side, r in enumerate(c['routes']):
                fin = r['answers'][2] if len(r['answers']) > 2 else None
                routeok.append(fin == c['target'][side])
                if arm == 'blocked':
                    hs = [r['answers'][i] == r['truths'][i] if r['answers'][i] is not None and r['truths'][i] is not None else False for i in range(3)]
                    handoffs.append(hs)
                    retained.append(hs[1] and routeok[-1])
                    recovered.append((not hs[1]) and routeok[-1])
                for row in r['logs']:
                    totals[arm]['calls'] += 1
                    totals[arm]['failures'] += int(not row.get('ok'))
                    totals[arm]['truncated'] += int(row.get('finish') == 'length')
                    totals[arm]['seconds'] += row.get('seconds', 0)
                    usage = row.get('usage') or {}
                    totals[arm]['prompt_tokens'] += usage.get('prompt_tokens', 0)
                    totals[arm]['completion_tokens'] += usage.get('completion_tokens', 0)
            per_arm[arm] = dict(joint=all(routeok), routes=routeok, handoffs=handoffs, retained=retained, recovered=recovered)
        paired.append((seed, per_arm))
    for metric in ('joint', 'route'):
        avals=[]; bvals=[]; diffs=[]; gain=loss=0
        for _, p in paired:
            if metric == 'route':
                a=sum(p['full_path']['routes'])/2; b=sum(p['blocked']['routes'])/2
            else:
                a=p['full_path']['joint']; b=p['blocked']['joint']
            avals.append(a); bvals.append(b); diffs.append(b-a)
            if a == 0 and b == 1: gain += 1
            if a == 1 and b == 0: loss += 1
        rng=random.Random(BOOT_SEED + (0 if metric == 'joint' else 1))
        if metric == 'route':
            gain=loss=0
            for _,p in paired:
                for x,y in zip(p['full_path']['routes'],p['blocked']['routes']):
                    gain += int(not x and y); loss += int(x and not y)
        test_p=exact_mcnemar(gain,loss) if metric == 'joint' else exact_signflip([
            sum(p['blocked']['routes'])-sum(p['full_path']['routes']) for _,p in paired])
        metrics[metric]=dict(n=len(paired), full_path=sum(avals)/max(1,len(avals)), blocked=sum(bvals)/max(1,len(bvals)),
            paired_difference=sum(diffs)/max(1,len(diffs)), ci95=bootstrap_ci(diffs,rng),
            discordant_gain=gain, discordant_loss=loss, exact_p=test_p,
            exact_test='McNemar' if metric == 'joint' else 'task-cluster sign-flip permutation')
    blocked_rows=[]
    for seed,p in paired:
        for full,blocked in zip(cells.get((seed,'full_path'),{}).get('routes',[]),cells.get((seed,'blocked'),{}).get('routes',[])):
            blocked_rows.append((full,blocked))
    handoff_stats=[]
    for step in range(3):
        fidelity=[]; global_correct=[]
        for _,r in blocked_rows:
            ans=r['answers'][step] if step < len(r['answers']) else None
            truth=r['truths'][step] if step < len(r['truths']) else None
            true=r['true_states'][step] if step < len(r['true_states']) else None
            fidelity.append(ans is not None and truth is not None and ans == truth)
            global_correct.append(ans is not None and true is not None and ans == true)
        handoff_stats.append(dict(step=step+1, n=len(fidelity), local_fidelity_correct=sum(fidelity),
                                  local_fidelity_rate=sum(fidelity)/max(1,len(fidelity)),
                                  true_state_correct=sum(global_correct), true_state_rate=sum(global_correct)/max(1,len(global_correct))))
    # Route-level values and single-route pass counts include all paired tasks.
    route_n=2*len(paired)
    single={a:sum(bool(x) for _,p in paired for x in p[a]['routes']) for a in ARMS}
    transitions = dict(correct_handoff_final_correct=0, correct_handoff_final_wrong=0, wrong_handoff_final_correct=0, wrong_handoff_final_wrong=0)
    for _,r in blocked_rows:
        prior_ok = len(r['answers']) > 1 and r['answers'][1] is not None and r['truths'][1] is not None and r['answers'][1] == r['truths'][1]
        # Route target is the final true state, also stored as the last true_states entry.
        final_ok = len(r['answers']) > 2 and r['answers'][2] is not None and r['answers'][2] == r['true_states'][-1]
        label = ('correct_handoff_' if prior_ok else 'wrong_handoff_') + ('final_correct' if final_ok else 'final_wrong')
        transitions[label] += 1
    return dict(protocol='depth22-blocking-v1', seeds=list(SEEDS), paired_tasks=len(paired), metrics=metrics,
        handoff_to_final=transitions,
        route_level=dict(n=route_n, full_path_correct=single['full_path'], blocked_correct=single['blocked'],
                         full_path_rate=single['full_path']/max(1,route_n), blocked_rate=single['blocked']/max(1,route_n)),
        blocked_handoff_by_block=handoff_stats, totals=totals,
        joint_missing_cells=sum(1 for s in SEEDS for a in ARMS if (s,a) not in cells),
        cell_files=len(cells))


def validate():
    assert len(SEEDS) == 20 and SEEDS[0] == 800 and SEEDS[-1] == 819
    t = task(2, 800)
    assert t['depth'] == 22 and len(t['paths']) == 2
    for route in t['paths']:
        assert apply(route['permutations'], route['start']) == route['target']
        assert sum(BLOCKS) == 22
        pos = route['start']
        off = 0
        for size in BLOCKS:
            pos = apply(route['permutations'][off:off+size], pos)
            off += size
        assert pos == route['target']
    assert parse('{"values":[4]}') == 4 and parse('{"values":[true]}') is None
    return True


def main():
    assert validate()
    for d in ('raw','cells'):(OUT/d).mkdir(parents=True,exist_ok=True)
    jobs=[(s,a) for s in SEEDS for a in ARMS]
    with cf.ThreadPoolExecutor(max_workers=12) as pool:
        futures=[pool.submit(run_cell,*j) for j in jobs]
        for f in cf.as_completed(futures): print(f.result(),flush=True)
    summary=analyze()
    (ROOT/'analysis/blocking.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2),flush=True)

if __name__=='__main__': main()
