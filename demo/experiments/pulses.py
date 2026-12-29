"""Change only event onset and duration, on a fixed synthetic 12 s timeline."""
import csv,sys
from pathlib import Path
from dataclasses import replace
import numpy as np
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from semantic_memory import Memory,Video,STEP

# Cache features only for identical repeated stills, keeping the real Memory selector.
class Sequence:
    fps=10
    def limit(self,t):return 116
    def prefix(self,t):return self.frames

def evaluate():
    assert STEP==.4
    for scene,bg,fg in [('screen',0,4),('lesson',0,5),('kitchen',1,7)]:
        v=Video(root.parent/'semantic/clips'/(scene+'.mp4'))
        base,event=[v.frame(0,v.read(round(t*v.fps))) for t in [bg,fg]]
        for length in [2,4,8,12]:
            for start in range(10,106):
                seq=Sequence()
                seq.frames=[replace(event if start<=i<start+length else base,i=i,t=i/10) for i in range(0,120,4)]
                keys=lambda policy:[f.i for f in Memory(seq,11.6,policy).keys]
                active,uniform=keys('active'),keys('uniform')
                matched=(4*np.rint(np.linspace(0,29,len(active))).astype(int)).tolist()
                hit=lambda ids:int(any(start<=i<start+length for i in ids))
                yield dict(scene=scene,start=start/10,duration=length/10,possible=hit(range(0,120,4)),
                    active=hit(active),uniform=hit(uniform),matched=hit(matched),n_active=len(active),
                    n_uniform=len(uniform),active_frames=active,matched_frames=matched,uniform_frames=uniform)

if __name__=='__main__':
    rows=list(evaluate())
    with (root/'pulses.csv').open('w',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    for scene in ('screen','lesson','kitchen','all'):
        for d in (.2,.4,.8,1.2,'all'):
            r=[x for x in rows if scene in (x['scene'],'all') and d in (x['duration'],'all')]
            print(scene,d,len(r),*[round(sum(x[k] for x in r)/len(r),4) for k in ('possible','active','uniform','matched','n_active')])
