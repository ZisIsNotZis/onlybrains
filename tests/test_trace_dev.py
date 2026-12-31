from scripts.ob_trace_dev import ledger,parse
from scripts.ob_trace_summary import exact_mcnemar,record_metrics

def test_states():
    for i in range(12):
        events,code,target,truth=ledger(i)
        assert len(events)==6*(1+i//4)
        if i%4==0: assert target==truth
    assert ledger(1)[2:]==([10,2,1,15],[9,2,1,10])

def test_schema():
    assert parse('[1,2,3,4]')==[1,2,3,4]
    for s in ['[false,2,3,4]','[1,2,3]','oops','[1,2,3,4.0]']:
        assert parse(s) is None

def test_paired():
    assert exact_mcnemar([1]*6,[0]*6)['two_sided_exact_p']==0.03125
    assert not record_metrics(dict(arm='free',truth=[1],final=[1]))['recovered_vs_second']

def test_paired_directions(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'scripts'))
    from ob_pair_summary import substitutions,component_scores
    t=[1,2,3,4]
    r=[0,1,2,3]
    row=dict(target=t,truth=r,first=t,second=r,final=t+t)
    assert substitutions([row])==dict(discrepant=1,scorable=1,actual_answer_is_intended=1,intended_answer_is_actual=0)
    assert component_scores(row)['transfer']['second']['regressed']
    assert substitutions([dict(row,final=t+r)])["actual_answer_is_intended"]==0
    assert substitutions([dict(row,final=None)])["scorable"]==0
    assert substitutions([dict(row,truth=t)])["discrepant"]==0
