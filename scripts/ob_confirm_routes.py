"""Fresh matched confirmatory route-composition study."""
from __future__ import annotations
import concurrent.futures as cf
import hashlib, json, math, random, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import ob_holdout as api
api.CAP=1024
OUT=ROOT/'runs/p2/route_confirm'
ARMS=('free','integrated','packaged')
SEEDS=tuple(range(500,548))
DEPTH=10
WIDTH=10

def compose(maps,start):
    x=start
    for p in maps:x=p[x]
    return x

def task(seed):
    rng=random.Random(772021+seed*991)
    paths=[]
    for _ in range(2):
        maps=[]
        for _ in range(DEPTH):
            p=list(range(WIDTH));rng.shuffle(p);maps.append(p)
        start=rng.randrange(WIDTH)
        paths.append(dict(start=start,maps=maps,target=compose(maps,start)))
    return dict(seed=seed,paths=paths,target=[p['target'] for p in paths])

def describe(path):
    return f"Start at position {path['start']}. Apply each map in order. A map lists the destination of positions 0 through 9. Maps: {json.dumps(path['maps'])}"

def parse(content,n):
    try:
        x=json.loads(content)
        if type(x) is dict and set(x)=={'values'} and type(x['values']) is list and len(x['values'])==n and all(type(v) is int for v in x['values']):return x['values']
    except (TypeError,ValueError):pass
    return None

def main_prompt(t):return 'Solve both independent routes and return their terminal positions in order. '+json.dumps([describe(p) for p in t['paths']])
def specialist_prompt(t,side):return 'Compute the terminal position for this route only. '+describe(t['paths'][side])

def cell(seed,arm):
    t=task(seed);key=f'S{seed}-{arm}';raw=OUT/'raw'/(key+'.jsonl');dest=OUT/'cells'/(key+'.json')
    if dest.exists():return key
    logs=[json.loads(x) for x in raw.read_text().splitlines()] if raw.exists() else []
    replies=[];vals=[];system={'role':'system','content':api.SYSTEM}
    count=3 if arm=='free' else (2 if arm=='packaged' else 3)
    for step in range(count):
        if arm=='free':
            prompt=main_prompt(t)+'\nReturn only JSON {"values":[route0,route1]}. You may revise your prior answer.'
            msgs=[system,{'role':'user','content':prompt}]
            for r in replies:msgs += [{'role':'assistant','content':r},{'role':'user','content':'Recheck and return the same schema.'}]
            n=2;role='free'
        elif step<2:
            side=step;msgs=[system,{'role':'user','content':specialist_prompt(t,side)+'\nReturn only JSON {"values":[one integer]}.'}]
            n=1;role=f'worker{side}'
        else:
            prompt='Integrate the worker answers into route order. You may recompute.\n'+describe(t['paths'][0])+'\nWorker 0: '+replies[0]+'\n'+describe(t['paths'][1])+'\nWorker 1: '+replies[1]+'\nReturn only JSON {"values":[route0,route1]}.'
            msgs=[system,{'role':'user','content':prompt}];n=2;role='integrator'
        if step<len(logs):row=logs[step]
        else:row=api.request(raw,msgs,n,step);logs.append(row)
        if row.get('ok') and row.get('model')!='default':raise RuntimeError('unexpected served model')
        if not row.get('ok'):break
        replies.append(row.get('content',''));vals.append(parse(replies[-1],n))
    packaged=None
    if arm=='packaged' and len(vals)>=2 and vals[0] is not None and vals[1] is not None:packaged=vals[0]+vals[1]
    final=(vals[-1] if arm!='packaged' and len(vals)==3 else packaged)
    roles=[]
    for i,x in enumerate(logs):
        tag=('free' if arm=='free' else ('worker0','worker1','integrator')[i])
        roles.append(dict(role=tag,finish=x.get('finish'),truncated=x.get('finish')=='length',ok=bool(x.get('ok'))))
    result=dict(seed=seed,arm=arm,target=t['target'],worker0=vals[0] if arm!='free' else None,
        worker1=vals[1] if arm!='free' else None,integrator=vals[2] if arm=='integrated' and len(vals)>2 else None,
        final=final,roles=roles,calls=len(logs),failures=sum(not x.get('ok') for x in logs),
        completion_tokens=sum(x.get('usage',{}).get('completion_tokens',0) for x in logs),
        prompt_tokens=sum(x.get('usage',{}).get('prompt_tokens',0) for x in logs),seconds=sum(x.get('seconds',0) for x in logs))
    dest.write_text(json.dumps(result)+'\n');return key

def exact_p(a,b):
    plus=sum(not x and y for x,y in zip(a,b));minus=sum(x and not y for x,y in zip(a,b));n=plus+minus
    if not n:return 1.0,plus,minus
    k=min(plus,minus);return min(1.0,2*sum(math.comb(n,j) for j in range(k+1))/2**n),plus,minus

def ci(diffs,seed):
    r=random.Random(seed);x=sorted(sum(r.choice(diffs) for _ in diffs)/len(diffs) for _ in range(20000))
    return [x[499],x[19499]]

def analyze():
    rows=[json.loads(p.read_text()) for p in sorted((OUT/'cells').glob('*.json'))]
    by={(x['seed'],x['arm']):x for x in rows};out={}
    contrasts=[]
    for arm in ('integrated','packaged'):
        a=[by[s,'free']['final']==by[s,'free']['target'] for s in SEEDS]
        b=[by[s,arm]['final']==by[s,arm]['target'] for s in SEEDS]
        p,plus,minus=exact_p(a,b);contrasts.append((arm,p))
        d=[float(y)-float(x) for x,y in zip(a,b)]
        keep=[j for j,s in enumerate(SEEDS) if not any(z['truncated'] for z in by[s,'free']['roles']+by[s,arm]['roles'])]
        na=[a[j] for j in keep];nb=[b[j] for j in keep]
        out[arm]=dict(n=len(a),free=sum(a),arm_pass=sum(b),difference=sum(d)/len(d),ci95=ci(d,9132+len(contrasts)),
            discordant_arm_gain=plus,discordant_free_gain=minus,exact_p=p,
            nontruncated_n=len(keep),nontruncated_free=sum(na),nontruncated_arm=sum(nb))
    ordered=sorted(contrasts,key=lambda z:z[1]);m=len(ordered);adjust={}
    running=0
    for rank,(arm,p) in enumerate(ordered):
        running=max(running,min(1.0,p*(m-rank)));adjust[arm]=running
    out['holm_adjusted_p']=adjust
    out['truncation']={arm:{role:sum(any(z['role']==role and z['truncated'] for z in r['roles']) for r in rows if r['arm']==arm) for role in ('free','worker0','worker1','integrator')} for arm in ARMS}
    out['cost']={arm:dict(calls=sum(r['calls'] for r in rows if r['arm']==arm),mean_calls=sum(r['calls'] for r in rows if r['arm']==arm)/48,
        completion_tokens=sum(r['completion_tokens'] for r in rows if r['arm']==arm),mean_tokens=sum(r['completion_tokens'] for r in rows if r['arm']==arm)/48) for arm in ARMS}
    return dict(n_cells=len(rows),results=out)

if __name__=='__main__':
    for d in ('raw','cells'):(OUT/d).mkdir(parents=True,exist_ok=True)
    jobs=[(s,a) for s in SEEDS for a in ARMS];random.Random(77331).shuffle(jobs)
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        for f in cf.as_completed([ex.submit(cell,*j) for j in jobs]):print(f.result(),flush=True)
    (ROOT/'analysis/route_confirm.json').write_text(json.dumps(analyze(),indent=2)+'\n')
