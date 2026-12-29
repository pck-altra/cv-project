"""Run both source snapshots on additional prompts with the same active visual memory."""
import csv, sys, json, gzip, importlib.util
from pathlib import Path
root=Path(__file__).resolve().parent
base=root.parent
sys.path.insert(0,str(base))
import verification as new
from semantic_memory import Video,Memory
spec=importlib.util.spec_from_file_location('original',base/'experiments/baseline/verification.py')
old=importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
out=root/'extra_raw'
out.mkdir(exist_ok=True)
for n,c in enumerate(csv.DictReader((root/'extra.tsv').open(),delimiter='\t')):
    path=base/('studio/plaza.mp4' if c['scene']=='plaza' else 'semantic/clips/'+c['scene']+'.mp4')
    memory=Memory(Video(path),float(c['end']),'active')
    for v in (['v1','v2'] if n%2==0 else ['v2','v1']):
        f=out/(c['id']+'-'+v+'.json.gz')
        if not f.exists():
            events=list((new if v=='v2' else old).pipeline(memory,c['question']))
            assert events[-1]['stage']=='final' and all(i['t']<=float(c['end']) for e in events for i in e.get('images',[]))
            f.write_bytes(gzip.compress(json.dumps(events,ensure_ascii=False).encode()))
        es=json.loads(gzip.decompress(f.read_bytes()))
        print(c['id'],v,es[2]['text'].replace('\n',' '),'→',es[-1]['text'].replace('\n',' '),flush=True)
