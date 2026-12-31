"""Matched static-document reconciliation policy study.

Subjects receive only document text and can return a fixed integer vector. No
submitted text is executed and no evaluator feedback is shown to subjects.
"""
from __future__ import annotations
import argparse, concurrent.futures as cf, hashlib, json, os, random, sys, time
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from onlybrains.phase_ii_functional_runner import BASE_URL, API_KEY, SYSTEM

MODEL = 'default'
CAP = 1024
N_FIELDS = 5
ARMS = ('free', 'isolated')
KINDS = ('independent', 'interdependent')
FIELD_NAMES = ('access_level', 'approval_code', 'retention_days', 'audit_code', 'route_code')

def task(seed: int, kind: str) -> dict:
    """Build a matched pair: same initial source values, altered dependency."""
    r = random.Random(76000 + seed)
    a = [r.randint(2, 8), r.randint(11, 19), r.choice([30, 60, 90, 120]), r.randint(21, 29), r.randint(31, 39)]
    b = [r.randint(2, 8), r.randint(11, 19), r.choice([30, 60, 90, 120]), r.randint(21, 29), r.randint(31, 39)]
    # Every field has two dated, conflicting values. The later record normally wins.
    # In the linked condition, an unambiguous cross-document exception can override it.
    newer = [r.randint(2, 8), r.randint(11, 19), r.choice([30, 60, 90, 120]), r.randint(21, 29), r.randint(31, 39)]
    base = [r.randint(2, 8), r.randint(11, 19), r.choice([30, 60, 90, 120]), r.randint(21, 29), r.randint(31, 39)]
    expected = newer[:]
    if kind == 'interdependent':
        # Balance exposure within the paired cohort: even seeds activate the rule,
        # odd seeds name a neighboring code that is not the A-controlled selected value.
        trigger_code = base[1] if seed % 2 == 0 else (base[1] + 1 if base[1] < 19 else base[1] - 1)
        exception_value = r.choice([30, 60, 90, 120])
        active = (trigger_code == a[1])  # A's definition is the controlling condition.
        if active:
            expected[2] = exception_value
    else:
        trigger_code = a[1]
        exception_value = None
        active = False
    dates_a = ['2041-01', '2042-01']
    dates_b = ['2041-06', '2043-01']
    doc_a = (
        'Source A, records in chronological order. Record A-1 (2041-01) sets '
        + ', '.join(f'{k}={v}' for k,v in zip(FIELD_NAMES,a)) + '.\n'
        + f'Record A-2 (2042-01) replaces A-1 for all five fields with '
        + ', '.join(f'{k}={v}' for k,v in zip(FIELD_NAMES,base)) + '.\n'
        + f'A-2 also defines the phrase "special approval" as approval_code={trigger_code}.'
    )
    doc_b = (
        'Source B, records in chronological order. Record B-1 (2041-06) sets '
        + ', '.join(f'{k}={v}' for k,v in zip(FIELD_NAMES,b)) + '.\n'
        + f'Record B-2 (2043-01) replaces B-1 for all five fields with '
        + ', '.join(f'{k}={v}' for k,v in zip(FIELD_NAMES,newer)) + '.\n'
    )
    if kind == 'independent':
        # A final cross-source rule explicitly assigns field ownership independently.
        doc_b += ('For final reconciliation, Source A controls access_level and approval_code. '
                  'Source B controls retention_days, audit_code, and route_code. '
                  'Resolve each field independently by the newest record in its controlling source.')
        expected = base[:2] + newer[2:]
    else:
        # Cross-source dependency on an inferred selected approval value.
        doc_b += ('For final reconciliation, Source A controls access_level and approval_code. '
                  'Source B controls retention_days, audit_code, and route_code. Resolve each '
                  'field independently by the newest record in its controlling source.\n'
                  f'Cross-document exception B-X (2043-02): if the final approval is classified '
                  f'as "special approval" under A-2, retention_days must be {exception_value}. This exception '
                  'supersedes every earlier retention_days value, including B-2. Determine '
                  'the final approval_code from the controlling source before applying this rule.')
        # A controls approval, so trigger is active exactly when trigger_code matches base value.
        active = (trigger_code == base[1])
        expected = base[:2] + newer[2:]
        if active:
            expected[2] = exception_value
    return dict(seed=seed, kind=kind, fields=FIELD_NAMES, doc_a=doc_a, doc_b=doc_b,
                expected=expected, trigger_code=trigger_code, exception_value=exception_value,
                exception_active=active, values_a=a, values_a2=base, values_b=b, values_b2=newer)

def prompt(t: dict, arm: str, step: int, replies: list[str]) -> list[dict]:
    history = [dict(role='system', content=SYSTEM)]
    if arm == 'free':
        body = t['doc_a'] + '\n\n' + t['doc_b']
        role = ('Resolve the five values from the source documents. You may work freely.',
                'Recheck the source precedence and any cross-document dependency. Return your best full resolution.',
                'Make a final determination. Earlier answers may be corrected.')
        user = body + '\n\n' + role[step]
        if step:
            user += '\nPrior replies for rechecking:\n' + '\n'.join(replies)
    elif step == 0:
        user = t['doc_a'] + '\n\nAs the Source A analyst, return the five values controlled by Source A records. Do not infer Source B.'
    elif step == 1:
        user = t['doc_b'] + '\n\nAs the Source B analyst, return the five values controlled by Source B records. Do not infer Source A.'
    else:
        user = (t['doc_a'] + '\n\n' + t['doc_b'] + '\n\nIntegrate both sources, resolve precedence and dependencies, and correct prior replies if needed.'
                + '\nPrior Source A analyst reply:\n' + replies[0]
                + '\nPrior Source B analyst reply:\n' + replies[1])
    user += ('\nReturn exactly one JSON object with only key "values" and a flat array of five integers. '
             'Array order: access_level, approval_code, retention_days, audit_code, route_code. '
             'No explanation or other keys.')
    history.append(dict(role='user', content=user))
    return history

def schema():
    return dict(type='json_schema', json_schema=dict(name='policy', strict=True, schema={
        'type':'object','properties':{'values':{'type':'array','items':{'type':'integer'},'minItems':N_FIELDS,'maxItems':N_FIELDS}},
        'required':['values'],'additionalProperties':False}))

def parse(text):
    try: x=json.loads(text)
    except (TypeError, ValueError): return None
    v=x.get('values') if isinstance(x,dict) and set(x)=={'values'} else None
    return v if isinstance(v,list) and len(v)==N_FIELDS and all(type(y) is int for y in v) else None

def record(path, row):
    with path.open('a') as f:
        f.write(json.dumps(row, ensure_ascii=False)+'\n'); f.flush(); os.fsync(f.fileno())

def request(path, msgs, step):
    body=dict(model=MODEL,messages=msgs,stream=False,max_tokens=CAP,reasoning_effort='high',response_format=schema())
    t0=time.monotonic(); row=dict(step=step,messages=msgs,ok=False)
    try:
        with requests.Session() as s:
            s.trust_env=False
            r=s.post(BASE_URL+'/chat/completions',headers={'Authorization':'Bearer '+API_KEY},json=body,timeout=(15,900))
        row['status']=r.status_code; r.raise_for_status(); obj=r.json(); choice=obj['choices'][0]
        row.update(content=choice['message'].get('content') or '',finish=choice.get('finish_reason'),model=obj['model'],usage=obj['usage'],ok=True)
    except (requests.RequestException,ValueError,IndexError,KeyError,TypeError) as e:
        row['error']=type(e).__name__
    row['seconds']=round(time.monotonic()-t0,3); record(path,row); return row

def run(out, seed, kind, arm):
    t=task(seed,kind); key=f'{seed:02d}-{kind}-{arm}'
    dest=out/'cells'/(key+'.json'); raw=out/'raw'/(key+'.jsonl')
    if dest.exists() and json.loads(dest.read_text()).get('complete'): return key
    logs=[json.loads(x) for x in raw.read_text().splitlines()] if raw.exists() else []
    replies=[]; parsed=[]
    for step in range(3):
        msgs=prompt(t,arm,step,replies)
        step_rows=[x for x in logs if x['step']==step]
        if any(x['messages']!=msgs for x in step_rows): raise RuntimeError('resume prompt mismatch '+key)
        success=[x for x in step_rows if x['ok']]
        if success: row=success[-1]
        else: row=request(raw,msgs,step); logs.append(row)
        if not row['ok']: break
        if row['model'] != MODEL: raise RuntimeError('unexpected model '+str(row['model']))
        replies.append(row['content']); parsed.append(parse(row['content']))
    parsed += [None]*(3-len(parsed))
    final=parsed[2]; truth=t['expected']
    result=dict(seed=seed,kind=kind,arm=arm,expected=truth,first=parsed[0],second=parsed[1],final=final,
                complete=len(replies)==3,
                exact=final==truth,valid=final is not None,
                field_exact=sum(x==y for x,y in zip(final or [],truth)),
                tokens=sum(x['usage']['completion_tokens'] for x in logs if x['ok']),
                prompt_tokens=sum(x['usage']['prompt_tokens'] for x in logs if x['ok']),
                seconds=round(sum(x['seconds'] for x in logs),3),calls=len(logs),
                failures=sum(not x['ok'] for x in logs),truncated=sum(x.get('finish')=='length' for x in logs),
                exception_active=t['exception_active'],exception_value=t['exception_value'],trigger_code=t['trigger_code'])
    tmp=dest.with_suffix('.tmp'); tmp.write_text(json.dumps(result)+'\n'); tmp.replace(dest)
    return key

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--smoke',action='store_true'); ap.add_argument('--workers',type=int,default=12); ap.add_argument('--out',default=str(ROOT/'runs/p2/policy'))
    args=ap.parse_args(); out=Path(args.out); (out/'cells').mkdir(parents=True,exist_ok=True); (out/'raw').mkdir(parents=True,exist_ok=True)
    seeds=[100,101] if args.smoke else list(range(100,116))
    jobs=[(s,k,a) for s in seeds for k in KINDS for a in ARMS]; random.Random(62031).shuffle(jobs)
    print(f'policy jobs={len(jobs)} calls={len(jobs)*3} workers={args.workers} output={out}',flush=True)
    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        fs=[pool.submit(run,out,*j) for j in jobs]
        for n,f in enumerate(cf.as_completed(fs),1): print(f'[{n}/{len(fs)}] {f.result()}',flush=True)

if __name__=='__main__': main()
