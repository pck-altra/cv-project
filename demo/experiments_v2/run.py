"""Run paired questions against the unmodified local demo. Existing traces are resumable."""
import csv,json,time,sys,gzip
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler
root=Path(__file__).resolve().parent
cases=list(csv.DictReader((root/'cases.tsv').open(),delimiter='\t'))
client=build_opener(ProxyHandler({}))
def run(case,policy):
    name=case['id']+'-'+policy
    path=root/'raw'/(name+'.json.gz')
    if path.exists():return
    body=dict(id=case['scene'],policy=policy,time=float(case['end']),question=case['question'],thorough=False)
    req=Request('http://127.0.0.1:18645/ask',json.dumps(body).encode(),{'Content-Type':'application/json'})
    start=time.monotonic()
    with client.open(req,timeout=240) as res:
        events=[json.loads(line) for line in res]
    assert events[-1]['stage']=='final',events[-1].get('error','no final')
    assert events[1]['policy']==policy and events[1]['version']==2
    assert max(i['t'] for e in events for i in e.get('images',[]))<=body['time']+1e-6
    assert max(i['t'] for i in events[1]['rows'])<=body['time']+1e-6
    blob=dict(request=body,events=events,wall=time.monotonic()-start)
    tmp=path.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(json.dumps(blob,ensure_ascii=False).encode()))
    tmp.replace(path)
    print(name,events[3]['text'].replace('\n',' '),'→',events[-1]['text'].replace('\n',' '),flush=True)
if __name__=='__main__':
    (root/'raw').mkdir(exist_ok=True)
    for n,c in enumerate(cases):
        if sys.argv[1:] and c['id'] not in sys.argv[1:]:continue
        for policy in (['active','uniform'] if n%2==0 else ['uniform','active']):
            try:run(c,policy)
            except Exception as e:print('ERROR',c['id'],policy,e,flush=True)
