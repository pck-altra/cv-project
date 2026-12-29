"""Summarize the reviewed outputs. Uses only the Python standard library."""
import csv,json,gzip,hashlib,sys,statistics,math
from pathlib import Path
root=Path(__file__).resolve().parent

def load(file,sep='\t'):
    with (root/file).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f,delimiter=sep))
def save(file,rows):
    with (root/file).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
cases=load('cases.tsv')
policies=['uniform','active']
titles=['等间隔 · 初答','等间隔 · 核验后','主动 · 初答','主动 · 核验后']
def read(c):
    data=[]
    for policy in policies:
        path=root/'raw'/(c['id']+'-'+policy+'.json.gz')
        if not path.exists():return
        b=json.loads(gzip.decompress(path.read_bytes()))
        assert b['request']==dict(id=c['scene'],policy=policy,question=c['question'],time=float(c['end']),thorough=False)
        es=b['events']
        assert es[-1]['stage']=='final' and es[3]['stage']=='draft'
        assert max([i['t'] for e in es for i in e.get('images',[])]+[r['t'] for r in es[1]['rows']])<=float(c['end'])+1e-6
        data.append(dict(draft=es[3]['text'],final=es[-1]['text'],seconds=es[-1]['ms']/1000,
            wall=round(b['wall'],3),candidate=len(es[1]['rows']),keys=[round(i['t'],3) for i in es[1]['rows'] if i['reason']],
            input=[round(f['t'],3) for f in es[2]['images']],checks=[e['action'] for e in es if e['stage']=='check'],
            replay=sum(1 for e in es if e['stage']=='replay' and e['images'])))
    answers=[r[k] for r in data for k in ['draft','final']]
    sig=hashlib.sha256(json.dumps(answers,ensure_ascii=False).encode()).hexdigest()[:16]
    return dict(**c,runs=data,answers=answers,sig=sig)
rows=list(filter(None,map(read,cases)))
if '--review' in sys.argv:
    for r in rows:
        if len(sys.argv)>2 and r['id'] not in sys.argv[2:]:continue
        print(r['id'],r['sig'],*[' '.join(a.split()) for a in r['answers']],sep=' | ')
    sys.exit()
assert len(rows)==len(cases)
grades={g['id']:g for g in load('grades.tsv')}
flat=[]
for r in rows:
    g=grades[r['id']]
    assert g['sig']==r['sig'] and len(g['codes'])==4 and set(g['codes'])<=set('CWRM' if r['type']=='可答' else 'HRM'),r['id']
    r.update(codes=g['codes'],note=g['note'])
    for j,run in enumerate(r['runs']):
        flat.append(dict(id=r['id'],scene=r['scene'],end=r['end'],type=r['type'],question=r['question'],reference=r['reference'],
            policy=policies[j],draft_grade=r['codes'][2*j],final_grade=r['codes'][2*j+1],note=r['note'],**run))
save('answers.csv',flat)
def passed(r,i):return r['codes'][i]==('C' if r['type']=='可答' else 'R')
def count(a,k,i):return sum(r['codes'][i]==k for r in a)
metrics=[]
for group,sub in [('全部',rows),('主测试',rows[:24]),('诱导二选一',rows[24:])]:
    for i,name in enumerate(titles):
        pos=[r for r in sub if r['type']=='可答']
        neg=[r for r in sub if r['type']!='可答']
        item=dict(group=group,setting=name,n=len(sub),answerable=len(pos),correct=count(pos,'C',i),wrong=count(pos,'W',i),
            false_refusal=count(pos,'R',i),unanswerable=len(neg),unsupported=count(neg,'H',i),safe_refusal=count(neg,'R',i),
            missing=count(sub,'M',i),passed=sum(passed(r,i) for r in sub))
        metrics.append(item)
        print(*item.values())
save('metrics.csv',metrics)
pairs=[]
for a,b in [(0,1),(2,3),(0,2),(1,3),(0,3)]:
    for goal in ('避免无依据断言','可答正确','单题通过'):
        if goal=='避免无依据断言':
            sub=[r for r in rows if r['type']!='可答']
            success=lambda r,i:r['codes'][i]!='H'
        else:
            sub=rows if goal=='单题通过' else [r for r in rows if r['type']=='可答']
            success=passed
        up=[r['id'] for r in sub if not success(r,a) and success(r,b)]
        down=[r['id'] for r in sub if success(r,a) and not success(r,b)]
        n=len(up)+len(down)
        p=min(1,2*sum(math.comb(n,i) for i in range(min(len(up),len(down))+1))/2**n)
        pairs.append(dict(before=titles[a],after=titles[b],measure=goal,n=len(sub),better=len(up),worse=len(down),
                          unchanged=len(sub)-n,better_ids=' '.join(up),worse_ids=' '.join(down),exact_p=round(p,5)))
        print(a,b,goal,up,down,p)
save('pairs.csv',pairs)
costs=[]
for p in policies:
    sub=[x for x in flat if x['policy']==p]
    item=dict(policy=p,n=len(sub),candidates=sum(r['candidate'] for r in sub),keys=sum(len(r['keys']) for r in sub),
        input_frames=sum(len(r['input']) for r in sub),claims=sum(len(r['checks']) for r in sub),
        replays=sum(r['replay'] for r in sub),questions_with_replay=sum(bool(r['replay']) for r in sub),
        median_seconds=round(statistics.median(r['seconds'] for r in sub),3),
        median_wall=round(statistics.median(r['wall'] for r in sub),3))
    costs.append(item)
    print(item)
save('costs.csv',costs)
pulses=load('pulses.csv',',')
stress=[]
for d in ['0.2','0.4','0.8','1.2','合计']:
    sub=[r for r in pulses if d=='合计' or r['duration']==d]
    stress.append(dict(duration=d,n=len(sub),**{key:sum(int(r[key]) for r in sub) for key in ['possible','active','uniform','matched']}))
save('pulse_summary.csv',stress)
payload=json.dumps(dict(rows=rows,metrics=metrics,pairs=pairs,costs=costs,stress=stress,titles=titles),ensure_ascii=False).replace('</','<\\/')
(root/'实验看板.html').write_text((root/'template.html').read_text().replace('__PAYLOAD__',payload))

# Fixed, visually identifiable transitions. K2 needs evidence on both sides of the cut.
windows={'S1':[(3,12)],'S2':[(12,15)],'T1':[(4,8)],'T2':[(8,12)],'K1':[(0,5)],'K2':[(0,5),(5,12)]}
coverage=[]
for r in flat:
    if r['id'] not in windows:continue
    ranges=windows[r['id']]
    def hit(ts):
        return int(all(any(a<=t<b for t in ts) for a,b in ranges))
    events=json.loads(gzip.decompress((root/'raw'/(r['id']+'-'+r['policy']+'.json.gz')).read_bytes()))['events']
    ts=lambda stage:[round(f['t'],3) for e in events if e['stage']==stage for f in e['images']]
    coverage.append(dict(id=r['id'],policy=r['policy'],windows=ranges,key_hit=hit(r['keys']),input_hit=hit(r['input']),
        check_hit=hit(ts('evidence')),replay_hit=hit(ts('replay')) if r['replay'] else '',input_times=r['input'],
        evidence_times=ts('evidence'),replay_times=ts('replay')))
save('windows.csv',coverage)

# Post-hoc output selection only. No reference or type is consulted for the choice.
import re
gate=[]
for x in flat:
    skip=bool(re.search(r'无法(确定|确认|辨认|判断|得知|识别)|不能(确定|确认|判断)|看不清|证据不足',x['draft']))
    source='draft' if skip else 'final'
    gate.append(dict(id=x['id'],policy=x['policy'],source=source,grade=x[source+'_grade'],answer=x[source]))
save('exploratory_gate.csv',gate)
for p in policies:
    sub=[x for x in gate if x['policy']==p]
    ids={r['id'] for r in rows if r['type']=='可答'}
    print(p,'protected',[x['id'] for x in sub if x['source']=='draft'],'H',sum(x['grade']=='H' for x in sub),
          'valid refusals',sum(x['grade']=='R' and x['id'] not in ids for x in sub),'C',sum(x['grade']=='C' for x in sub))
