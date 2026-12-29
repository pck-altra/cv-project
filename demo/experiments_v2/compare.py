"""Build a static comparison view, trace replays and paired tables from reviewed runs."""
import json,csv,gzip,hashlib,shutil
from pathlib import Path
root=Path(__file__).resolve().parent
v1=root.parent/'experiments'
web=root.parent/'semantic'

def read(path,sep=','):
    with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f,delimiter=sep))
def save(name,rows):
    with (root/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
def js(obj):
    return json.dumps(obj,ensure_ascii=False).replace('</','<\\/')
for line in (root/'baseline.sha256').read_text().splitlines():
    sha,filename=line.split('  ',1)
    assert hashlib.sha256((root.parent/filename).read_bytes()).hexdigest()==sha
assert (v1/'cases.tsv').read_bytes()==(root/'cases.tsv').read_bytes()
cases=read(root/'cases.tsv','\t')
index=lambda path:{(r['id'],r['policy']):r for r in read(path)}
before=index(v1/'answers.csv')
after=index(root/'answers.csv')
assert before.keys()==after.keys() and len(after)==60
(web/'cases').mkdir(exist_ok=True)
overview=[]
versions=[]
comparisons=[]
for policy in ['uniform','active']:
    for c in cases:
        name=c['id']
        a,b=before[name,policy],after[name,policy]
        assert a['question']==b['question']==c['question'] and a['end']==b['end']==c['end']
        c['note']=b['note']
        trace=json.loads(gzip.decompress((root/'raw'/(name+'-'+policy+'.json.gz')).read_bytes()))['events']
        assert trace[1]['version']==2
        assert trace[3]['text']==b['draft'] and trace[-1]['text']==b['final']
        path=web/'cases'/(name+'-'+policy+'.json')
        path.write_text(js(dict(before=a,events=trace)))
        overview.append(dict(**c,policy=policy,before=a,after=b))
    for version,data,base in [('V1',before,v1),('V2',after,root)]:
        part=[data[c['id'],policy] for c in cases]
        windows=[x for x in read(base/'windows.csv') if x['policy']==policy]
        n=lambda stage,code,positive:sum(r[stage+'_grade']==code and (r['type']=='可答')==positive for r in part)
        added=[x['id'] for x in part if x['draft_grade']!='H' and x['final_grade']=='H']
        removed=[x['id'] for x in part if x['draft_grade']=='H' and x['final_grade']!='H']
        for stage in ('draft','final'):
            versions.append(dict(policy=policy,version=version,stage=stage,
                unsupported=n(stage,'H',False),safe=n(stage,'R',False),correct=n(stage,'C',True),
                refusal=n(stage,'R',True),wrong=n(stage,'W',True),missing=sum(r[stage+'_grade']=='M' for r in part),
                passed=n(stage,'R',False)+n(stage,'C',True),introduced=len(added),removed=len(removed),
                input_hit=sum(int(x['input_hit']) for x in windows),check_hit=sum(int(x['check_hit']) for x in windows)))
    for c in cases:
        i=c['id']
        a,b=before[i,policy],after[i,policy]
        target='C' if c['type']=='可答' else 'R'
        delta=int(b['final_grade']==target)-int(a['final_grade']==target)
        comparisons.append(dict(id=i,policy=policy,question=c['question'],type=c['type'],reference=c['reference'],
            old=a['final'],old_grade=a['final_grade'],new=b['final'],new_grade=b['final_grade'],pass_delta=delta,
            old_input=a['input'],new_input=b['input'],note=b['note']))
save('comparison.csv',comparisons)
save('summary.csv',versions)
(web/'questions.json').write_text(js(cases))
extra=read(root/'extra_results.csv') if (root/'extra_results.csv').exists() else []
report=(root/'compare_template.html').read_text().replace('__DATA__',js(dict(runs=overview,stats=versions,extra=extra)))
(root/'改进前后对照.html').write_text(report)
(web/'comparison.html').write_text(report)
for x in versions:print(*x.values())
for policy in ['uniform','active']:
    for delta in [1,-1]:print(policy,delta,[x['id'] for x in comparisons if x['policy']==policy and x['pass_delta']==delta])

branches=[]
for c in cases:
    for policy in ('uniform','active'):
        path=root/'raw'/(c['id']+'-'+policy+'.json.gz')
        events=json.loads(gzip.decompress(path.read_bytes()))['events']
        checks=[e for e in events if e['stage']=='check']
        branch=('等待' if all(e['action']=='等待' for e in checks) else
                '拒答保护' if all(e['first']['status']=='保留' for e in checks) else '视觉核验')
        branches.append(dict(id=c['id'],policy=policy,type=c['type'],branch=branch,
                             scope=' / '.join(r['reason'] for r in events[2]['routes']),
                             before=before[c['id'],policy]['final_grade'],after=after[c['id'],policy]['final_grade']))
save('branches.csv',branches)
for p in ('uniform','active'):
    for branch in ('等待','拒答保护','视觉核验'):
        print(p,branch,[r['id'] for r in branches if r['policy']==p and r['branch']==branch])
