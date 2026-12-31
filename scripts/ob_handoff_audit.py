"""Counterfactual two-call readout and within-worker integration audit."""
from ob_confirm_routes import OUT, SEEDS, task, parse, exact_p, ci
import json
from collections import Counter
by={}
for s in SEEDS:
    t=task(s)
    for arm in ['free','integrated','packaged']:
        name=f'S{s}-{arm}'
        raw=list(map(json.loads,(OUT/'raw'/(name+'.jsonl')).read_text().splitlines()))
        c=json.loads((OUT/'cells'/(name+'.json')).read_text())
        assert all(r['ok'] and r['finish']=='stop' for r in raw)
        assert len(raw)==(2 if arm=='packaged' else 3)
        assert c['target']==t['target']
        before=(parse(raw[1]['content'],2) if arm=='free' else parse(raw[0]['content'],1)+parse(raw[1]['content'],1))
        after=before if arm=='packaged' else parse(raw[2]['content'],2)
        assert after==c['final']
        by[s,arm]=(before==t['target'],after==t['target'],sum(r['usage']['completion_tokens'] for r in raw[:2]))
out={}
for arm in ['free','integrated','packaged']:
    a,b,c=zip(*(by[s,arm] for s in SEEDS))
    out[arm]=dict(two_calls=sum(a),final=sum(b),mean_tokens_two_calls=sum(c)/len(c),
                  ruined=sum(x and not y for x,y in zip(a,b)),rescued=sum(y and not x for x,y in zip(a,b)))
for arm in ['integrated','packaged']:
    a=[by[s,'free'][0] for s in SEEDS]
    b=[by[s,arm][0] for s in SEEDS]
    out[arm]['two_call_vs_free']=dict(exact=exact_p(a,b),ci95=ci([int(y)-int(x) for x,y in zip(a,b)],7358))
print(json.dumps(out,indent=2))
