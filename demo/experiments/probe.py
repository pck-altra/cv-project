"""Exploratory paired intervention. Changing the probe only, not the main experiment."""
import json,gzip,sys
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from verification import validate

out=[]
for p in ['uniform','active']:
    es=json.loads(gzip.decompress((root/'raw'/('P4-'+p+'.json.gz')).read_bytes()))['events']
    fact=es[4]['facts'][0]
    images=next(e['images'] for e in es if e['stage']=='evidence' and e['index']==0)
    first=next(e['first'] for e in es if e['stage']=='check' and e['index']==0)
    for probe in (fact['probe'],'画面中的道路上发生了什么？只描述直接可见的事件。','画面中是否能直接看到车辆相撞？请描述判断依据。'):
        result=first if fact['probe']==probe else validate(dict(fact,probe=probe),images)
        item=dict(policy=p,frames=[f['t'] for f in images],claim=fact['claim'],probe=probe,**result)
        out.append(item)
        print(item,flush=True)
(root/'probe.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
