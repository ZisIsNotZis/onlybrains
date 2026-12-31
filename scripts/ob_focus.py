from ob_complexity import task,api,parse,ROOT
import json,random,concurrent.futures as cf,sys
from ob_confirm_routes import exact_p,ci
D=ROOT/'runs/p2/focus'
SEEDS=range(1200,1248)
arms=['self','sent','hidden','free']
def ask(m):return dict(role='user',content=m)
def reply(v):return dict(role='assistant',content=v)
def setup(i):
 p=task(2,i)['paths'][0]
 maps=p['permutations'][:12]
 base=f"Start at {p['start']}. Apply 12 maps in sequence. A map lists destinations of positions 0 through 9. First six maps: {maps[:6]}. Last six maps: {maps[6:]}. "
 x=p['start']; states=[]
 for m in maps:
  x=m[x]; states.append(x)
 return base,states[5],states[-1]
def call(i,k,msg):
 p=D/f'{i}-{k}.jsonl'
 if p.exists():
  r=json.loads(p.read_text());assert r['messages']==msg
 else:r=api.request(p,msg,1,0 if k in ['checkpoint','guess'] else 1)
 if r['ok']:assert r['model']=='default'
 return r
def run(i):
 base,_,_=setup(i)
 sysmsg=dict(role='system',content=api.SYSTEM)
 prefix,suffix=base.split('Last six maps: ')
 pre=prefix+'Report the position after these six maps only.'
 a=call(i,'checkpoint',[sysmsg,ask(pre)]).get('content','')
 b=call(i,'guess',[sysmsg,ask(base+'Solve freely. Report only the final position.')]).get('content','')
 finish='Last six maps: '+suffix+'Return only the final position after all 12 maps. Use the checkpoint if available, otherwise compute it yourself.'
 inputs={'self':[ask(pre),reply(a),ask(finish)],'sent':[ask(prefix+'\nPosition after six maps from peer: '+a+'\n'+finish)],'hidden':[ask(prefix+'\nPosition after six maps from peer: unavailable.\n'+finish)],'free':[ask(base+'Solve freely. Report only the final position.'),reply(b),ask('Return only the final position after all 12 maps. You may check prior work.')]}
 order=arms[:];random.Random(220+i).shuffle(order)
 for k in order:call(i,k,[sysmsg]+inputs[k])
def analyze():
 data={k:[] for k in arms}
 for i in SEEDS:
  _,mid,end=setup(i)
  logs={k:json.loads((D/f'{i}-{k}.jsonl').read_text()) for k in arms+['guess','checkpoint']}
  for k in arms:
   prior=logs['guess' if k=='free' else 'checkpoint'];r=logs[k]
   data[k].append(dict(seed=i,passed=parse(r.get('content',''),1)==[end],prior=parse(prior.get('content',''),1)==[end if k=='free' else mid],fail=sum(not x['ok'] for x in [prior,r]),cut=sum(x.get('finish')=='length' for x in [prior,r]),gen=sum(x.get('usage',{}).get('completion_tokens',0) for x in [prior,r]),prompt=sum(x.get('usage',{}).get('prompt_tokens',0) for x in [prior,r])))
 stats={k:{key:sum(r[key] for r in rows) for key in rows[0] if key!='seed'}|{'lost':sum(r['prior'] and not r['passed'] for r in rows)} for k,rows in data.items()}
 tests={}
 for k in ['hidden','self','free']:
  a=[r['passed'] for r in data[k]];b=[r['passed'] for r in data['sent']]
  p,w,l=exact_p(a,b)
  tests[k]=dict(p=p,w=w,l=l,ci=ci([int(y)-int(x) for x,y in zip(a,b)],330))
 adj=0
 for ix,k in enumerate(sorted(tests,key=lambda k:tests[k]['p'])):
  adj=max(adj,min(1,(3-ix)*tests[k]['p']));tests[k]['holm']=adj
 return dict(stats=stats,sent_vs=tests,rows=data)
if __name__=='__main__':
 if '--run' in sys.argv:
  D.mkdir(exist_ok=True)
  with cf.ThreadPoolExecutor(12) as p:list(p.map(run,SEEDS))
 print(json.dumps(analyze(),indent=2))
