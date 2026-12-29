"""Query-dependent time windows on top of the existing causal frame index."""
from dataclasses import dataclass
import re
import numpy as np
from semantic_memory import text_vector

@dataclass
class Route:
    frames: list
    reason: str
    start: int
    end: int
    wait: str = ''
    anchor: int = 0

def page_starts(memory):
    # A large layout change bordered by still frames. Ignore small UI edits.
    frames=memory.frames
    starts=[0]
    for i in range(1,len(frames)):
        diff=np.abs(frames[i].grid.astype(float)-frames[i-1].grid)
        if diff.mean()<2 or (diff.mean(axis=2)>12).mean()<.04:
            continue
        if i>=2 and np.abs(frames[i-1].grid.astype(float)-frames[i-2].grid).mean()>2:
            continue
        if frames[i].t-frames[starts[-1]].t>=.7:
            starts.append(i)
    return [frames[i].i for i in starts]

def route(memory,question,query):
    now=memory.now
    end=memory.end
    keys=memory.keys
    def make(fs,why,left=0,right=end,wait='',anchor=None):
        frames=sorted({f.i:f for f in fs}.values(),key=lambda x:x.i)
        assert frames and all(left<=f.i<=right<=end for f in frames)
        return Route(frames,why,left,right,wait,frames[-1].i if anchor is None else anchor)
    def waiting(why):
        return make([now],why,wait=why)
    exact=re.search(r'(\d+(?:\.\d+)?)\s*秒(?:时|处|的画面)',question)
    if exact:
        t=float(exact[1])
        if t>now.t+.001:return waiting('指定时刻尚未播放')
        i=memory.video.limit(t)
        return make([memory.video.frame(i,memory.video.read(i))],'指定时刻',i,i)
    if end<memory.video.size-1 and re.search('片尾|视频(?:的)?(?:结尾|最后|末尾)|最后一页|下一页|接下来|后面|之后会|最终|结束时|将会',question):
        return waiting('当前仍在播放，所问后续结果尚未核实')
    page=re.search(r'第([一二三四五六七八九十]|\d+)\s*页',question)
    if page or '最后一页' in question:
        starts=page_starts(memory)
        n=(int(page[1]) if page[1].isdigit() else '一二三四五六七八九十'.index(page[1])+1) if page else len(starts)
        if n<1 or n>len(starts):return waiting('可见页面不足以定位所问页码')
        left=starts[n-1]
        right=starts[n]-1 if n<len(starts) else end
        pool=[f for f in keys if left<=f.i<=right] or [f for f in memory.frames if left<=f.i<=right]
        return make([pool[0],pool[-1]],f'第 {n} 个稳定页面 · 仅在本页取证',left,right)
    if re.search('先后|先出现|哪个先|顺序|先做|谁先|之前还是|后来|分别发生',question):
        # Two endpoints plus a representative from within the stream.
        center=min(keys,key=lambda f:abs(f.i-end/2))
        return make([keys[0],center,now],'顺序问题 · 首段、中段和当前时刻')
    if re.search('开头|最开始|起初|一开始',question):
        right=min(end,round(memory.video.fps*2))
        pool=[f for f in keys if f.i<=right]
        return make([pool[0],pool[-1]],'开头 · 限前两秒',0,right)
    if re.search('第一次|首次|最早',question):
        for r in memory.rows[1:]:
            if r['parts'][2]>.14 and r['parts'][0]<.3 and r['t']>.7:
                left=r['i']
                right=min(end,left+int(memory.video.fps*2))
                pool=[f for f in keys if left<=f.i<=right]
                if pool:return make([pool[0],pool[-1]],'首次局部变化 · 优先查看变化后两秒',left,right)
    if re.search('结尾|最后|末尾|最终|片尾|现在|此刻|当前',question):
        left=max(0,end-round(memory.video.fps*1.2))
        pool=[f for f in keys if left<=f.i<=end]
        return make(pool[:1]+[now],'末段 · 优先核对当前结果',left,end)
    selected=memory.retrieve(query,2,exclude={end})
    fs=selected+[now]
    q=text_vector(query)
    return make(fs,'语义检索 · 片段与关键帧联合排序，保留当前帧',anchor=max(fs,key=lambda f:float(f.vector@q)).i)

