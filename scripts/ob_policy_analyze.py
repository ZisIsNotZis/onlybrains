"""Analyze the fixed policy study and emit tables plus an audit JSON."""
from __future__ import annotations
import csv, json, random
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'runs/p2/policy'; AD=ROOT/'analysis'
SEEDS=range(100,116)

def mean(xs): return sum(xs)/len(xs) if xs else None
def boot(xs, seed=26031, reps=100000):
    r=random.Random(seed); n=len(xs); vals=[]
    for _ in range(reps): vals.append(mean([xs[r.randrange(n)] for __ in range(n)]))
    vals.sort(); return [vals[int(.025*reps)],vals[int(.975*reps)]]
def load():
    rows=[]
    for p in sorted((OUT/'cells').glob('*.json')):
        rows.append(json.loads(p.read_text()))
    return rows
def main():
    rows=load(); by={(x['seed'],x['kind'],x['arm']):x for x in rows}
    expected_n=16*2*2
    if len(rows)!=expected_n: raise SystemExit(f'expected {expected_n} cells, found {len(rows)}')
    summary={}; interactions=[]; all_exact={}
    for kind in ('independent','interdependent'):
        diffs=[]; fs=[]; ins=[]
        for seed in SEEDS:
            f=by[(seed,kind,'free')]; i=by[(seed,kind,'isolated')]
            fs.append(int(f['exact'])); ins.append(int(i['exact'])); diffs.append(int(i['exact'])-int(f['exact']))
        summary[kind]=dict(n=16,free_exact=sum(fs),isolated_exact=sum(ins),
            free_rate=mean(fs),isolated_rate=mean(ins),paired_gain=mean(diffs),paired_gain_ci95=boot(diffs),
            free_field_exact=mean([by[(s,kind,'free')]['field_exact'] for s in SEEDS]),
            isolated_field_exact=mean([by[(s,kind,'isolated')]['field_exact'] for s in SEEDS]),
            free_tokens=mean([by[(s,kind,'free')]['tokens'] for s in SEEDS]),
            isolated_tokens=mean([by[(s,kind,'isolated')]['tokens'] for s in SEEDS]),
            free_prompt_tokens=mean([by[(s,kind,'free')]['prompt_tokens'] for s in SEEDS]),
            isolated_prompt_tokens=mean([by[(s,kind,'isolated')]['prompt_tokens'] for s in SEEDS]),
            free_seconds=mean([by[(s,kind,'free')]['seconds'] for s in SEEDS]),
            isolated_seconds=mean([by[(s,kind,'isolated')]['seconds'] for s in SEEDS]),
            free_failures=sum(by[(s,kind,'free')]['failures'] for s in SEEDS),
            isolated_failures=sum(by[(s,kind,'isolated')]['failures'] for s in SEEDS),
            free_truncated=sum(by[(s,kind,'free')]['truncated'] for s in SEEDS),
            isolated_truncated=sum(by[(s,kind,'isolated')]['truncated'] for s in SEEDS))
        all_exact[kind]=(fs,ins,diffs)
    interactions=[all_exact['interdependent'][2][s]-all_exact['independent'][2][s] for s in range(16)]
    summary['interaction']=dict(n=16,mean=mean(interactions),ci95=boot(interactions),
                                paired_seed_values=interactions)
    exposure={}
    import sys; sys.path.insert(0,str(ROOT/'scripts')); import ob_policy
    for active in (False,True):
        seeds=[s for s in SEEDS if ob_policy.task(s,'interdependent')['exception_active']==active]
        diffs=[int(by[(s,'interdependent','isolated')]['exact'])-int(by[(s,'interdependent','free')]['exact']) for s in seeds]
        exposure['active' if active else 'inactive']=dict(n=len(seeds),seeds=seeds,
            free_exact=sum(by[(s,'interdependent','free')]['exact'] for s in seeds),
            isolated_exact=sum(by[(s,'interdependent','isolated')]['exact'] for s in seeds),
            paired_gain=mean(diffs),paired_gain_ci95=boot(diffs,seed=26031+int(active)))
    summary['interdependent_exception_exposure']=exposure
    # Analyst/error flow metrics use source-current vectors as each isolated analyst's
    # task-local target. For final, the proper merged oracle is used.
    flow={}
    for kind in ('independent','interdependent'):
        aok=[]; bok=[]; final=[]; propagated=0; recovered=0; both_ok_final_wrong=0; any_wrong=0
        for s in SEEDS:
            x=by[(s,kind,'isolated')]
            details=json.loads((OUT/'cells'/f'{s:02d}-{kind}-isolated.json').read_text())
            # Recover oracle source targets from deterministic generator, avoiding hidden data duplication.
            t=ob_policy.task(s,kind)
            aok.append(details['first']==t['values_a2']); bok.append(details['second']==t['values_b2'])
            final.append(details['exact'])
            prior_bad=(details['first']!=t['values_a2'] or details['second']!=t['values_b2'])
            if prior_bad:
                any_wrong += 1
                if details['exact']: recovered += 1
                else: propagated += 1
            elif not details['exact']:
                both_ok_final_wrong += 1
        flow[kind]=dict(source_a_exact=sum(aok),source_b_exact=sum(bok),final_exact=sum(final),
                        source_reply_any_wrong=any_wrong,
                        final_exact_after_any_wrong_source=recovered,
                        final_error_after_any_wrong_source=propagated,
                        final_error_when_both_source_replies_exact=both_ok_final_wrong)
    summary['isolated_information_flow']=flow
    summary['delivery']=dict(cells=len(rows),failed_cells=sum(x['failures']>0 for x in rows),
                             invalid_final=sum(not x['valid'] for x in rows),total_calls=sum(x['calls'] for x in rows),
                             total_failures=sum(x['failures'] for x in rows),total_truncated=sum(x['truncated'] for x in rows))
    (AD/'policy_results.json').write_text(json.dumps(summary,indent=2)+'\n')
    with (AD/'policy_cells.csv').open('w',newline='') as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(['seed','kind','arm','expected','first','second','final','exact','field_exact',
                         'tokens','prompt_tokens','seconds','calls','failures','truncated'])
        for x in sorted(rows,key=lambda q:(q['seed'],q['kind'],q['arm'])):
            writer.writerow([x['seed'],x['kind'],x['arm'],json.dumps(x['expected']),
                json.dumps(x['first']),json.dumps(x['second']),json.dumps(x['final']),x['exact'],
                x['field_exact'],x['tokens'],x['prompt_tokens'],x['seconds'],x['calls'],
                x['failures'],x['truncated']])
    lines=['kind,n,free_exact,isolated_exact,free_rate,isolated_rate,isolated_minus_free,ci95_low,ci95_high,free_tokens,isolated_tokens,free_seconds,isolated_seconds']
    for k in ('independent','interdependent'):
        q=summary[k]; lo,hi=q['paired_gain_ci95']; lines.append(','.join(map(str,[k,q['n'],q['free_exact'],q['isolated_exact'],q['free_rate'],q['isolated_rate'],q['paired_gain'],lo,hi,q['free_tokens'],q['isolated_tokens'],q['free_seconds'],q['isolated_seconds']])))
    (AD/'policy_summary.csv').write_text('\n'.join(lines)+'\n')
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
