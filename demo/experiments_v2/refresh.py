from urllib.request import Request,build_opener,ProxyHandler
import json,cv2,sys
from pathlib import Path
client=build_opener(ProxyHandler({}))
url='http://127.0.0.1:18645'
for scene in json.load(client.open(url+'/scenes')):
 name=scene['id']
 if len(sys.argv)>1 and name not in sys.argv[1:]:continue
 cap=cv2.VideoCapture('studio/plaza.mp4' if name=='plaza' else 'semantic/clips/'+name+'.mp4')
 total=cap.get(cv2.CAP_PROP_FRAME_COUNT)/cap.get(cv2.CAP_PROP_FPS)
 cap.release()
 payload=dict(id=name,policy='active',question=scene['question'],time=total)
 events=[]
 with client.open(Request(url+'/ask',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'}),timeout=150) as reply:
  for line in reply:
   event=json.loads(line)
   if event['stage']=='error':raise ValueError(event)
   for f in event.get('images',[]):assert f['t']<=total
   events.append(event)
 assert events[-1]['stage']=='final'
 mem=events[1]
 assert len([e for e in events if e['stage']=='check'])==len(events[4]['facts'])
 print(name,len(mem['rows']),sum(bool(f['reason']) for f in mem['rows']),len(mem['events']),[e['action'] for e in events if e['stage']=='check'],events[-1],flush=True)
 Path('semantic/runs/'+name+'.json').write_text(json.dumps({'scene':scene,'events':events[1:]},ensure_ascii=False))

