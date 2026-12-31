"""Paired incident dev. Inherit dev implementation with separately frozen task generator."""
from ob_trace_dev import root, api, spec, schema, cf, random, json, time, Path, parse
out=root/'runs/p2/trace_pair'
def ledger(i):
    r=random.Random(7700+i)
    events=[-10,5,-4]+[r.choice([2,5,8,-3,-5,-9,-10]) for _ in range(6*(2+i//8)-3)]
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
            ask=[full+'Predict both the intended result and actual Python return value. Solve freely.','Recheck both intended result and actual Python return value freely.','Give your final prediction of both the intended result and actual Python return value.'][step]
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
            ask+='As integrator give both the intended result and actual Python return value. You may correct earlier mistakes.'
        history.append(dict(role='user',content=ask+'\n'+(schema if arm!='free' and step<2 else 'Return only a flat JSON array of eight integers: intended balance,fees,declines,peak then actual balance,fees,declines,peak.')))
        msgs.append(history[:])
        rec=client.call(history,max_tokens=2048,tag=str(step))
        if not rec['ok']:break
        usage=rec['usage']
        tokens+=usage['completion_tokens'];prompt+=usage['prompt_tokens']
        reply=rec['content'] or ''
        replies.append(reply)
        history.append(dict(role='assistant',content=reply))
    values=[parse(s) for s in replies]+[None]*3
    try:
        v=json.loads(replies[2].strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip())
    except (IndexError,ValueError):v=None
    values[2]=v if type(v)==list and len(v)==8 and all(type(x)==int for x in v) else None
    dest.write_text(json.dumps(dict(task=i,arm=arm,target=target,truth=truth,first=values[0] if arm!='free' else None,second=values[1] if arm!='free' else None,final=values[2],tokens=tokens,prompt=prompt,seconds=round(time.monotonic()-start,2),calls=len(replies),messages=msgs)))
    print(key,tokens,len(replies),values[2],truth,flush=True)
if __name__=='__main__':
    out.mkdir(parents=True,exist_ok=True)
    jobs=[(i,a) for i in range(24) for a in ['free','shared','blind']]
    random.Random(7700).shuffle(jobs)
    for i in range(24):ledger(i)
    with cf.ThreadPoolExecutor(12) as pool:list(pool.map(run,jobs))
