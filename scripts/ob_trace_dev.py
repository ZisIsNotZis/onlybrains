"""Static ledger experiment. Submit only vectors, never subject code."""
import sys, json, random, time, concurrent.futures as cf, os, hashlib
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import onlybrains.phase_ii_functional_runner as api
api.MODEL='default'
out=root/'runs/p2/trace_dev'
spec='Start with balance 10, fees 0, declines 0, peak 10. Positive events credit the balance. Each negative event is a debit of its magnitude plus a fee of 1. Accept only if balance covers both, add 1 to fees only upon acceptance. Otherwise decline, counting it once and leaving balance unchanged. Peak is maximum balance including initial.'
schema='Return only a JSON array of four integers [balance,fees,declines,peak].'
def ledger(i):
    r=random.Random(4300+i)
    events=[-10,5,-4]+[r.choice([2,5,8,-3,-5,-9,-10]) for _ in range(6*(1+i//4)-3)]
    variant=i%4
    check='b+x>=0' if variant&1 else 'b+x>=1'
    charge='b+=x' if variant&2 else 'b+=x-1'
    code=f"""def ledger(events):
    # deduct fee and reject overdrafts
    b,f,d,p=10,0,0,10
    for x in events:
        if x>0:
            b+=x
        elif {check}:
            {charge}
            f+=1
        else:
            d+=1
        p=max(p,b)
    return [b,f,d,p]"""
    def oracle(mode):
        b,f,d,p=10,0,0,10
        for x in events:
            if x>0:b+=x
            elif -x+int(not mode&1)<=b:
                b-=(-x)+int(not mode&2)
                f+=1
            else:d+=1
            p=max(p,b)
        return [b,f,d,p]
    ns={}
    exec(code,ns) # trusted template, no model input
    assert ns['ledger'](events)==oracle(variant)
    return events,code,oracle(0),oracle(variant)
def parse(s):
    if not s:return None
    try:v=json.loads(s.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip())
    except ValueError:return None
    return v if type(v)==list and len(v)==4 and all(type(x)==int for x in v) else None
def run(job):
    i,arm=job
    key=f'{i:02}-{arm}'
    dest=out/(key+'.json')
    if dest.exists():return
    log=out/(key+'.jsonl')
    if log.exists():raise RuntimeError(f'partial run: {log}')
    client=api.LLMClient(log)
    xs,code,target,truth=ledger(i)
    events=f'\nEvents: {xs}\n'
    full='Intended behavior: '+spec+'\nActual Python:\n'+code+events
    system=[dict(role='system',content=api.SYSTEM)]
    history=system[:]
    msgs=[]
    replies=[]
    tokens=prompt=0
    start=time.monotonic()
    for step in range(3):
        if arm=='free':
            ask=[full+'Predict actual Python return value. Solve freely.','Recheck the actual Python return value freely.','Give your final prediction of the actual Python return value.'][step]
        elif step==0:
            ask=(spec+events if arm=='blind' else full)+'As tester predict the intended result, ignoring any implementation.'
        elif step==1:
            if arm=='blind':history=system[:]
            ask=(code+events if arm=='blind' else '')+'As interpreter predict the actual Python return value, regardless of intent.'
        else:
            if arm=='blind':
                history=system[:]
                ask=full+'\nTester intended result: '+replies[0]+'\nInterpreter actual result: '+replies[1]+'\n'
            else:ask=''
            ask+='As integrator give the final actual Python return value, not the intended one. You may correct earlier mistakes.'
        history.append(dict(role='user',content=ask+'\n'+schema))
        msgs.append(history[:])
        rec=client.call(history,max_tokens=1536,tag=str(step))
        if not rec['ok']:break
        usage=rec['usage']
        tokens+=usage['completion_tokens'];prompt+=usage['prompt_tokens']
        reply=rec['content'] or ''
        replies.append(reply)
        history.append(dict(role='assistant',content=reply))
    values=[parse(s) for s in replies]+[None]*3
    dest.write_text(json.dumps(dict(task=i,arm=arm,target=target,truth=truth,first=values[0] if arm!='free' else None,second=values[1] if arm!='free' else None,final=values[2],tokens=tokens,prompt=prompt,seconds=round(time.monotonic()-start,2),calls=len(replies),messages=msgs)))
    print(key,tokens,len(replies),values[2],truth,flush=True)
if __name__=='__main__':
    out.mkdir(parents=True,exist_ok=True)
    jobs=[(i,a) for i in range(12) for a in ['free','shared','blind']]
    random.Random(4300).shuffle(jobs)
    for i in range(12):ledger(i)
    with cf.ThreadPoolExecutor(12) as pool:list(pool.map(run,jobs))
