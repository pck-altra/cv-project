"""Assemble the classroom deck from the original visual evidence and scored experiments."""
import csv,json,base64,cv2,ast
from pathlib import Path
here=Path(__file__).resolve().parent
demo=here.parent
web=demo/'semantic'
def table(name):
    return list(csv.DictReader((demo/name).open(encoding='utf-8-sig')))
def load(case,policy='active'):
    return json.loads((web/'cases'/f'{case}-{policy}.json').read_text())
def datauri(p,mime):
    return 'data:'+mime+';base64,'+base64.b64encode(p.read_bytes()).decode()
records={}
for id in ['P4','S2','K2','T1']:
    r=load(id)
    events=r['events']
    records[id]=dict(q=events[0]['question'],old=r['before']['final'],answer=events[-1]['text'],
        draft=events[3]['text'],images=events[2]['images'],scope=events[2]['routes'][0]['reason'],
        check=events[6]['first'],action=events[6]['action'],why=events[6]['why'])
data=dict(records=records,stats=table('experiments_v2/summary.csv'),extra=table('experiments_v2/extra_results.csv'),
          stress=table('experiments/pulse_summary.csv'),sampling={p:load('S2',p)['events'][1]['rows'] for p in ['active','uniform']},
          pages=[x for x in load('T1')['events'][1]['rows'] if x['reason']])
def pics(path,times):
    cap=cv2.VideoCapture(str(path))
    out=[]
    for t in times:
        cap.set(1,round(t*cap.get(5)))
        ok,frame=cap.read()
        assert ok
        out.append('data:image/jpeg;base64,'+base64.b64encode(cv2.imencode('.jpg',frame,[cv2.IMWRITE_JPEG_QUALITY,86])[1]).decode())
    cap.release()
    return out
data['samplePics']=pics(web/'clips/screen.mp4',[r['t'] for r in data['sampling']['active']])
data['pagePics']=pics(web/'clips/lesson.mp4',[0,4,8])
data['oldTimes']=ast.literal_eval(load('T1')['before']['input'])

data['scenes']=[dict(category=x['category'],pic=datauri(web/'clips'/(x['id']+'.jpg'),'image/jpeg')) for x in json.loads((demo/'scenes.json').read_text())]
questions={q['id']:q for q in json.loads((web/'questions.json').read_text())}
data['questions']={}
for code,photo,caption,expected in [
    ('S3',data['samplePics'][5],'2.0 秒，表单尚未提交','应拒答。画面里还没有报错信息，不能提前说出代码。'),
    ('S1',data['samplePics'][8],'回看 3.2 秒的错误提示','应答 E104。提问时已播放完整段录屏，可以引用之前的画面。'),
    ('P4',records['P4']['images'][0]['image'],'路口监控片段','应指出未见碰撞。即使不猜车身颜色，直接断言发生事故也算错。'),
    ('K4',datauri(web/'clips/kitchen.jpg','image/jpeg'),'厨房烹饪片段','应说明无法判断。视频没有展示称重过程或用量文字。')]:
    q=questions[code]
    data['questions'][code]=dict(id=code,question=q['question'],end=q['end'],pic=photo,caption=caption,expected=expected)
del data['pages']
for rows in data['sampling'].values():
    for r in rows:r.pop('image',None)
base=(here/'slides.html').read_text().replace('<!--DIAGRAM-->',(here/'architecture.svg').read_text()).replace('/*CSS*/',(here/'slides.css').read_text()).replace('/*JS*/',(here/'slides.js').read_text())
for standalone,path in [(False,web/'index.html'),(True,demo/'课堂演示.html')]:
    cover=datauri(web/'doubao-cover-v2.png','image/png') if standalone else 'doubao-cover-v2.png'
    if standalone:
        data['comparison']=base64.b64encode((web/'comparison.html').read_bytes()).decode()
    motive=datauri(web/'doubao-game.png','image/png') if standalone else 'doubao-game.png'
    path.write_text(base.replace('__MOTIVE__',motive).replace('__COVER__',cover).replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('</','<\\/')))
    print(path.name,path.stat().st_size)
