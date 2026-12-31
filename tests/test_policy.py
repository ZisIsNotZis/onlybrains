import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ob_policy as p

def test_matched_tasks_and_oracle_dependencies():
    for seed in range(16):
        independent = p.task(seed, 'independent')
        linked = p.task(seed, 'interdependent')
        assert independent['values_a'] == linked['values_a']
        assert independent['values_a2'] == linked['values_a2']
        assert independent['values_b'] == linked['values_b']
        assert independent['values_b2'] == linked['values_b2']
        assert len(independent['expected']) == len(linked['expected']) == 5
        assert independent['expected'] == linked['values_a2'][:2] + linked['values_b2'][2:]
        if linked['exception_active']:
            assert linked['expected'][2] == linked['exception_value']
        else:
            assert linked['expected'][2] == linked['values_b2'][2]
        assert str(linked['expected'][1]) == str(linked['trigger_code']) or not linked['exception_active']
        assert 'Source A controls access_level and approval_code' in independent['doc_b']
        assert 'Source A controls access_level and approval_code' in linked['doc_b']
        assert 'Source B controls retention_days, audit_code, and route_code' in linked['doc_b']
    assert sum(p.task(seed, 'interdependent')['exception_active'] for seed in range(100, 116)) == 8
    assert all(p.task(seed, 'interdependent')['exception_active'] == (seed % 2 == 0)
               for seed in range(100, 116))

def test_information_boundaries_and_final_evidence():
    t=p.task(3,'interdependent')
    a=p.prompt(t,'isolated',0,[])[1]['content']
    b=p.prompt(t,'isolated',1,['A reply'])[1]['content']
    final=p.prompt(t,'isolated',2,['A reply','B reply'])[1]['content']
    assert t['doc_a'] in a and t['doc_b'] not in a
    assert t['doc_b'] in b and t['doc_a'] not in b
    assert t['doc_a'] in final and t['doc_b'] in final
    assert 'A reply' in final and 'B reply' in final and str(t['trigger_code']) in final
    assert 'special approval' in t['doc_a'] and 'special approval' in t['doc_b']
    assert p.CAP == 1024 and p.N_FIELDS == 5

def test_parse_is_exact_and_rejects_boolean_or_extra_keys():
    assert p.parse('{"values":[1,2,3,4,5]}') == [1,2,3,4,5]
    assert p.parse('{"values":[1,2,3,4,true]}') is None
    assert p.parse('{"values":[1,2,3,4,5],"note":"x"}') is None
