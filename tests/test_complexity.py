from scripts.ob_complexity import task, compose, parse, smoke


def test_fixed_matched_task_layout_and_oracle():
    assert smoke()
    for level, depth in enumerate((3, 10, 22)):
        for seed in range(12):
            t=task(level,seed)
            assert t['depth']==depth and t['seed']==seed and len(t['paths'])==2
            assert t['target']==[p['target'] for p in t['paths']]
            for p in t['paths']:
                assert all(sorted(q)==list(range(t['n'])) for q in p['permutations'])
                assert compose(p['permutations'],p['start'])==p['target']


def test_output_schema_parser_is_strict():
    assert parse('{"values":[2,4]}',2)==[2,4]
    assert parse('{"answers":[2,4]}',2) is None
    assert parse('{"values":[true,4]}',2) is None
    assert parse('{"values":[2]}',2) is None
