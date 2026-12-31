"""Frozen permutation-composition crossover: free solver versus isolated specialists."""
from __future__ import annotations
import concurrent.futures as cf
import hashlib, json, random, sys, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import ob_holdout as api
api.CAP=1024
OUT=ROOT/'runs/p2/complexity'
LEVELS=(3,10,22)
WIDTH=10
SEEDS=tuple(range(12))

def compose(perms, start):
    x=start
    for p in perms:x=p[x]
    return x

def task(level, seed):
    depth=LEVELS[level]
    n=WIDTH
    rng=random.Random(570031+seed*101+level*10007)
    paths=[]
    for side in range(2):
        perms=[]
        for _ in range(depth):
            p=list(range(n));rng.shuffle(p);perms.append(p)
        start=rng.randrange(n)
        paths.append(dict(start=start,permutations=perms,target=compose(perms,start)))
    return dict(level=level,seed=seed,n=n,depth=depth,paths=paths,
                target=[p['target'] for p in paths])

def path_prompt(t,side):
    p=t['paths'][side]
    return ('A token begins at position '+str(p['start'])+'. Apply the following positional maps in order. '
            'Each map lists the destination for positions 0 through '+str(t['n']-1)+'. '
            'Return the final position as an integer.\nMaps: '+json.dumps(p['permutations']))

def parse(s, count):
    try:
        d=json.loads(s)
        if set(d)=={'values'} and type(d['values']) is list and len(d['values'])==count and all(type(x) is int for x in d['values']):return d['values']
    except (ValueError,TypeError):pass
    return None

def call(logpath,msgs,count,step):
    return api.request(logpath,msgs,count,step)

def run_cell(level,seed,arm):
    t=task(level,seed);key=f'L{level}-S{seed:02}-{arm}'
    raw=OUT/'raw'/(key+'.jsonl');dest=OUT/'cells'/(key+'.json')
    if dest.exists():return key
    logs=[json.loads(x) for x in raw.read_text().splitlines()] if raw.exists() else []
    replies=[];parsed=[]
    system={'role':'system','content':api.SYSTEM}
    for step in range(3):
        if arm=='free':
            prompt=('Solve both independent routes. '+json.dumps([path_prompt(t,0),path_prompt(t,1)])+
                    '\nReturn only JSON {"values":[answer_for_route_0,answer_for_route_1]}.')
            msgs=[system,{'role':'user','content':prompt}]
            if replies:msgs += [z for r in replies for z in ({'role':'assistant','content':r},{'role':'user','content':'Recheck and return both answers using the same JSON schema.'})]
            count=2
        else:
            if step<2:
                side=step
                msgs=[system,{'role':'user','content':path_prompt(t,side)+'\nReturn only JSON {"values":[one integer]}.'}]
                count=1
            else:
                prompt=('Integrate the two specialist results for the corresponding independent routes. '
                        'You may recompute. Route 0: '+path_prompt(t,0)+'\nSpecialist 0: '+replies[0]+
                        '\nRoute 1: '+path_prompt(t,1)+'\nSpecialist 1: '+replies[1]+
                        '\nReturn only JSON {"values":[route_0_answer,route_1_answer]}.')
                msgs=[system,{'role':'user','content':prompt}];count=2
        if step<len(logs):row=logs[step]
        else:
            row=call(raw,msgs,count,step);logs.append(row)
        if not row.get('ok'):break
        replies.append(row.get('content',''));parsed.append(parse(replies[-1],count))
    parsed += [None]*(3-len(parsed))
    handoff=None
    if arm=='isolated' and len(parsed)>=2 and parsed[0] and parsed[1]:handoff=parsed[0]+parsed[1]
    usage=[x.get('usage',{}) for x in logs if x.get('ok')]
    result=dict(level=level,seed=seed,arm=arm,target=t['target'],first=parsed[0],second=parsed[1],final=parsed[2],
                handoff=handoff,calls=len(logs),failures=sum(not x.get('ok') for x in logs),
                completion_tokens=sum(x.get('completion_tokens',0) for x in usage),
                prompt_tokens=sum(x.get('prompt_tokens',0) for x in usage),seconds=sum(x.get('seconds',0) for x in logs))
    dest.write_text(json.dumps(result)+'\n');return key

def smoke():
    for level in range(3):
        for seed in range(2):
            t=task(level,seed)
            for p in t['paths']:
                assert 0<=p['target']<t['n'] and compose(p['permutations'],p['start'])==p['target']
    return True

def analyze():
    rows=[json.loads(p.read_text()) for p in sorted((OUT/'cells').glob('*.json'))]
    summary={};rng=random.Random(904221)
    for level in range(3):
        f={r['seed']:r for r in rows if r['level']==level and r['arm']=='free'}
        c={r['seed']:r for r in rows if r['level']==level and r['arm']=='isolated'}
        def ok(v,t):return v==t
        ids=sorted(set(f)&set(c));fa=[ok(f[i]['final'],f[i]['target']) for i in ids];ca=[ok(c[i]['final'],c[i]['target']) for i in ids]
        diffs=[float(y)-float(x) for x,y in zip(fa,ca)]
        boot=sorted(sum(rng.choice(diffs) for _ in diffs)/len(diffs) for _ in range(10000)) if diffs else []
        prior=[ok(c[i]['first']+c[i]['second'],c[i]['target']) if c[i]['first'] is not None and c[i]['second'] is not None else None for i in ids]
        hand=[ok(c[i]['handoff'],c[i]['target']) for i in ids]
        final=[ca[j] for j in range(len(ids))]
        discord01=sum(not x and y for x,y in zip(fa,ca));discord10=sum(x and not y for x,y in zip(fa,ca))
        summary[level]=dict(n=len(ids),free_pass=sum(fa),isolated_pass=sum(ca),
            free_rate=sum(fa)/max(1,len(fa)),isolated_rate=sum(ca)/max(1,len(ca)),
            isolated_minus_free=sum(diffs)/max(1,len(diffs)),ci95=[boot[249],boot[9749]] if boot else [None,None],
            discordant_isolated_gain=discord01,discordant_free_gain=discord10,
            specialist_joint_pass=sum(x is True for x in prior),specialist_joint_n=sum(x is not None for x in prior),
            handoff_pass=sum(ok(c[i]['handoff'],c[i]['target']) for i in ids),
            handoff_correct_lost=sum(hand[j] and not final[j] for j in range(len(ids))),
            handoff_wrong_recovered=sum(not hand[j] and final[j] for j in range(len(ids))),
            specialist_correct_retained=sum(x is True and final[j] for j,x in enumerate(prior)),
            specialist_correct_lost=sum(x is True and not final[j] for j,x in enumerate(prior)),
            specialist_wrong_recovered=sum(x is False and final[j] for j,x in enumerate(prior)),
            mean_tokens_free=sum(f[i]['completion_tokens'] for i in ids)/max(1,len(ids)),
            mean_tokens_isolated=sum(c[i]['completion_tokens'] for i in ids)/max(1,len(ids)),
            api_failures=sum(f[i]['failures']+c[i]['failures'] for i in ids))
    return dict(levels=summary,n_cells=len(rows),n_complete_pairs=sum(x['n'] for x in summary.values()))

def main():
    assert smoke()
    for d in ('raw','cells'):(OUT/d).mkdir(parents=True,exist_ok=True)
    jobs=[(l,s,a) for l in range(3) for s in SEEDS for a in ('free','isolated')]
    with cf.ThreadPoolExecutor(max_workers=12) as pool:
        for f in cf.as_completed([pool.submit(run_cell,*j) for j in jobs]):print(f.result(),flush=True)
    (OUT/'summary.json').write_text(json.dumps(analyze(),indent=2)+'\n')
if __name__=='__main__':main()
