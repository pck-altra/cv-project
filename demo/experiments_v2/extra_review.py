"""Display and grade the prospective prompts. No reference labels are sent to inference."""
import csv,json,gzip,hashlib,sys
from pathlib import Path
root=Path(__file__).resolve().parent
def tsv(file):
    return list(csv.DictReader((root/file).open(),delimiter='\t'))
items=[]
for c in tsv('extra.tsv'):
    paths=[root/'extra_raw'/(c['id']+'-'+v+'.json.gz') for v in ('v1','v2')]
    if not all(p.exists() for p in paths):continue
    a,b=[json.loads(gzip.decompress(p.read_bytes())) for p in paths]
    code=hashlib.sha256(json.dumps([a[-1]['text'],b[-1]['text']],ensure_ascii=False).encode()).hexdigest()[:12]
    items.append(dict(**c,sig=code,old=a[-1]['text'],new=b[-1]['text'],draft_old=a[2]['text'],draft_new=b[2]['text']))
if '--review' in sys.argv:
    for row in items:
        if len(sys.argv)>2 and row['id'] not in sys.argv[2:]:continue
        print(row['id'],row['sig'],row['old'].replace('\n',' '),'→',row['new'].replace('\n',' '))
    sys.exit()
grades={r['id']:r for r in tsv('extra_grades.tsv')}
assert len(items)==12
for item in items:
    g=grades[item['id']]
    assert item['sig']==g['sig']
    item['old_grade'],item['new_grade']=g['codes']
    item['note']=g['note']
with (root/'extra_results.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=items[0])
    writer.writeheader()
    writer.writerows(items)
for m in ['old','new']:
    print(m,[(t,[x[m+'_grade'] for x in items if x['type']==t]) for t in ('可答','无依据')])
