"""Independent consistency checks of recorded static messages and scores, offline only."""
import json, hashlib
from collections import Counter
from pathlib import Path
from ob_holdout import messages, parse, relaxed, task, freeze, ARMS, CAP, MODEL, ROOT

def read(path):
    return json.loads(path.read_text())

def audit():
    freeze()
    directory = ROOT/'runs/p2/holdout'
    figures = read(ROOT/'analysis/holdout.json')
    cells = sorted((directory/'cells').glob('*.json'))
    assert len(cells)==len(list((directory/'raw').glob('*.jsonl')))==432
    assert {p.stem for p in cells}=={f'{i:03}-{arm}' for i in range(144) for arm in ARMS}
    h=hashlib.sha256()
    errors={arm:Counter() for arm in ARMS}
    by_task={}
    cohort=Counter()
    for p in cells:
        c=read(p)
        arm=c['arm']
        i=c['id']
        assert p.stem==f'{i:03}-{arm}'
        t=task(i)
        assert all(t[k]==c[k] for k in ('length','family','variant','target','truth'))
        raw=directory/'raw'/p.with_suffix('.jsonl').name
        for doc in [p,raw]:
            h.update(doc.name.encode())
            h.update(doc.read_bytes())
        logs=[json.loads(s) for s in raw.read_text().splitlines()]
        assert len(logs)==c['calls']==3
        replies=[]
        for step,log in enumerate(logs):
            assert log['step']==step and log['ok'] and log['model']==MODEL
            assert log['finish']=='stop'
            visible,n=messages(t,arm,replies)
            assert visible==log['messages'] and n==log['n']
            assert log['usage']['completion_tokens']<=CAP
            assert parse(log['content'],n)==c[('first','second','final')[step]]
            replies.append(log['content'])
        assert relaxed(replies[-1],8)==c['semantic']
        assert c['tokens']==sum(x['usage']['completion_tokens'] for x in logs)
        assert c['prompt']==sum(x['usage']['prompt_tokens'] for x in logs)
        intended,actual=t['target'],t['truth']
        report=c['final']
        assert report==c['semantic']
        ok=report==intended+actual
        assert figures['arms'][arm]['rows'][i]['scores']['strict']['joint']==ok
        by_task.setdefault(i,{})[arm]=ok
        cohort[arm]+=int(ok)
        if intended!=actual:
            errors[arm]['distinct']+=1
            errors[arm]['intended_matches_actual']+=int(report[:4]==actual)
            errors[arm]['actual_matches_intended']+=int(report[4:]==intended)
            if arm!='free':
                errors[arm]['tester_matches_actual']+=int(c['first']==actual)
                errors[arm]['interpreter_matches_intended']+=int(c['second']==intended)
                errors[arm]['tester_correct_but_actual_substituted']+=int(c['first']==intended and report[:4]==actual)
    for arm in ARMS:
        assert cohort[arm]==figures['arms'][arm]['strict']['joint']['passes']
    interrupted=read(ROOT/'analysis/holdout_resume.json')['possible_interrupted']
    possible={int(key.split('-')[0]) for key in interrupted}
    eligible=[i for i in by_task if i not in possible]
    return dict(record_set_sha256=h.hexdigest(),calls=1296,cells=432,passed=cohort,substitutions=errors,
                all_three_wrong=[i for i,v in by_task.items() if not any(v.values())],
                complete_pre_or_post_runs=dict(excluded_tasks=sorted(possible),
                n=len(eligible),passed={arm:sum(by_task[i][arm] for i in eligible) for arm in ARMS}))

if __name__=='__main__':print(json.dumps(audit(),indent=2))
