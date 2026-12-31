"""Paired, constrained static report study. No submitted code is executed."""
from __future__ import annotations
import argparse, concurrent.futures as cf, hashlib, json, os, random, re, sys, time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from onlybrains.phase_ii_functional_runner import BASE_URL, API_KEY, SYSTEM
from ob_holdout_tasks import task

ARMS = ('free', 'shared', 'blind')
CAP = 3072
MODEL = 'default'
FREE = (
    'Predict both the intended end state and the actual Python return value. Solve freely.',
    'Check both states independently as needed. Revise your answer if warranted.',
    'Make a final determination of both the intended and the actual state. You may correct any earlier mistakes.',
)
ROLE = (
    'As tester, predict only the intended state. Ignore any implementation.',
    'As interpreter, predict only the actual Python return value. Ignore intent.',
    'As integrator, predict the intended state and actual Python return value. You may correct earlier mistakes.',
)

def shape(n):
    schema = dict(type='object', properties={'values':dict(type='array', items={'type':'integer'}, minItems=n, maxItems=n)},
                  required=['values'], additionalProperties=False)
    return dict(type='json_schema', json_schema=dict(name='state', strict=True, schema=schema))

def vector(x,n):
    return isinstance(x,list) and len(x)==n and all(type(v) is int for v in x)

def parse(text,n):
    def unique(items):
        if len(items)!=len(dict(items)):
            raise ValueError('duplicate key')
        return dict(items)
    try:
        item=json.loads(text,object_pairs_hook=unique)
    except (TypeError, ValueError):
        return None
    if isinstance(item,dict) and set(item)=={'values'} and vector(item['values'],n):
        return item['values']

def relaxed(text,n):
    # A syntax-tolerant metric, never used to repair submissions.
    arrays = set()
    for expr in re.findall(r'\[[^\[\]]*\]',text):
        try: candidate=json.loads(expr)
        except ValueError: continue
        if vector(candidate,n):arrays.add(tuple(candidate))
    return list(next(iter(arrays))) if len(arrays)==1 else None

def messages(t,arm,replies):
    events='\nEvents: '+json.dumps(t['events'])+'\n'
    intent='Intended behavior: '+t['spec']+'\n'
    impl='Actual Python:\n'+t['code']+'\n'
    both=intent+impl+events
    history=[dict(role='system',content=SYSTEM)]
    step=len(replies)
    for i in range(step+1):
        if arm=='blind' and i<step:continue
        prompt=both if i==0 else ''
        if arm=='blind':
            if i==0:prompt=intent+events
            if i==1:prompt=impl+events
            if i==2:prompt=both+'Tester intended: '+replies[0]+'\nInterpreter actual: '+replies[1]+'\n'
        prompt+=(FREE if arm=='free' else ROLE)[i]
        n=8 if i==2 or arm=='free' else 4
        order=', '.join(t['fields'])
        instructions='first intended then actual, four entries each' if n==8 else 'for the requested state'
        prompt+=f'\nReturn a JSON object with only key "values" containing a flat array of {n} integers, {instructions}. Field order per state: {order}.'
        history.append(dict(role='user',content=prompt))
        if i<step:history.append(dict(role='assistant',content=replies[i]))
    return history,n

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def freeze():
    for row in (ROOT/'experiments/phase_ii/HOLDOUT.sha256').read_text().splitlines():
        h,p=row.split()
        if digest(ROOT/p)!=h:raise RuntimeError('freeze mismatch '+p)

def record(path,data):
    with path.open('a') as fh:
        fh.write(json.dumps(data,ensure_ascii=False)+'\n')
        fh.flush()
        os.fsync(fh.fileno())

def request(path,msgs,n,step):
    body=dict(model=MODEL,messages=msgs,stream=False,max_tokens=CAP,reasoning_effort='high',response_format=shape(n))
    t0=time.monotonic()
    row=dict(step=step,messages=msgs,n=n,ok=False)
    try:
        with requests.Session() as s:
            s.trust_env=False
            r=s.post(BASE_URL+'/chat/completions',headers={'Authorization':'Bearer '+API_KEY},json=body,timeout=(15,900))
        row['status']=r.status_code
        r.raise_for_status()
        response=r.json()
        choice=response['choices'][0]
        row.update(content=choice['message'].get('content') or '',finish=choice.get('finish_reason'),
                   model=response['model'],usage=response['usage'],ok=True)
    except (requests.RequestException,ValueError,IndexError,KeyError,TypeError) as exc:
        row['error']=type(exc).__name__
    row['seconds']=round(time.monotonic()-t0,3)
    record(path,row)
    return row

def run(out,job):
    i,arm=job
    t=task(i)
    key=f'{i:03}-{arm}'
    dest=out/'cells'/(key+'.json')
    if dest.exists():return
    path=out/'raw'/(key+'.jsonl')
    logs=[json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []
    replies=[]
    vals=[]
    for step in range(3):
        msgs,n=messages(t,arm,replies)
        if len(logs)>step:
            row=logs[step]
            assert row['step']==step and row['messages']==msgs and row['n']==n
        else:
            row=request(path,msgs,n,step)
            logs.append(row)
        if not row['ok']:break
        if row['model']!=MODEL:raise ValueError('unexpected deployment')
        replies.append(row['content'])
        vals.append(parse(row['content'],n))
    vals += [None]*3
    result={k:t[k] for k in ['id','family','length','variant','target','truth']}
    result.update(arm=arm,first=vals[0],second=vals[1],final=vals[2],
                  semantic=relaxed(replies[2],8) if len(replies)==3 else None,
                  tokens=sum(l['usage']['completion_tokens'] for l in logs if l['ok']),
                  prompt=sum(l['usage']['prompt_tokens'] for l in logs if l['ok']),
                  seconds=round(sum(l['seconds'] for l in logs),3), calls=len(logs),
                  failures=sum(not l['ok'] for l in logs),truncated=sum(l.get('finish')=='length' for l in logs))
    tmp=dest.with_suffix('.tmp')
    tmp.write_text(json.dumps(result)+'\n')
    tmp.replace(dest)
    return key

def main():
    import fcntl
    parser=argparse.ArgumentParser()
    parser.add_argument('--smoke',action='store_true')
    args=parser.parse_args()
    out=ROOT/'runs/p2'/('holdout-smoke' if args.smoke else 'holdout')
    for sub in ['cells','raw']:(out/sub).mkdir(parents=True,exist_ok=True)
    lock=(out/'lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if not args.smoke:freeze()
    ids=[144,147,158,161] if args.smoke else list(range(144))
    jobs=[(i,a) for i in ids for a in ARMS]
    random.Random(81913).shuffle(jobs)
    with cf.ThreadPoolExecutor(12) as pool:
        futures=[pool.submit(run,out,j) for j in jobs]
        for k,f in enumerate(cf.as_completed(futures),1):
            key=f.result()
            if key and (args.smoke or k%24==0):print(k,len(jobs),flush=True)
    print('cells',len(list((out/'cells').glob('*.json'))))
if __name__=='__main__':main()
