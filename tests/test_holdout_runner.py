import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ob_holdout as s

def test_split_visibility():
    t={'events':[1,2], 'spec':'EXCLUSIVE_SPEC','code':'EXCLUSIVE_CODE','fields':['a','b','c','d']}
    first,n=s.messages(t,'blind',[])
    assert n==4 and 'EXCLUSIVE_SPEC' in str(first) and 'EXCLUSIVE_CODE' not in str(first)
    second,n=s.messages(t,'blind',['EARLIER'])
    assert n==4 and 'EXCLUSIVE_CODE' in str(second) and 'EXCLUSIVE_SPEC' not in str(second) and 'EARLIER' not in str(second)
    for arm in s.ARMS:
        final,n=s.messages(t,arm,['FIRST','SECOND'])
        assert n==8 and all(x in str(final) for x in ['FIRST','SECOND','EXCLUSIVE_CODE','EXCLUSIVE_SPEC'])

def test_vector_delivery():
    assert s.parse('{"values":[1,2,3,4]}',4)==[1,2,3,4]
    assert s.parse('{"values":[1,2,3,true]}',4) is None
    assert s.parse('{"values":[1,2,3,4],"values":[1,2,3,4]}',4) is None
    assert s.relaxed('answer [1,2,3,4]',4)==[1,2,3,4]
    assert s.relaxed('[1,2,3,4][1,2,3,5]',4) is None
    assert s.parse('answer [1,2,3,4]',4) is None
