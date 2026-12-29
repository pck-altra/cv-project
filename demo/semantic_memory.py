"""Causal visual index. Only immutable, query-free frame descriptors are cached."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import RLock
import base64
import math

import cv2
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

RUNTIME = Path(__file__).parent / ".runtime"
STEP = .4
MAX_GAP = 2.4


def norm(x):
    return x / max(float(np.linalg.norm(x)), 1e-9)


@lru_cache
def encoder(kind):
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 3
    return ort.InferenceSession(str(RUNTIME / f"{kind}_model_quantized.onnx"),
                                opt, providers=["CPUExecutionProvider"])


@lru_cache
def tokenizer():
    tok = Tokenizer.from_file(str(RUNTIME / "tokenizer.json"))
    tok.enable_truncation(max_length=77)
    return tok


def text_vector(query):
    ids = tokenizer().encode(query).ids
    inputs = {"input_ids": np.array([ids], dtype=np.int64)}
    return norm(encoder("text").run(None, inputs)[0][0])


def image_vector(pic):
    # Preserve the entire frame, including text or objects near its borders.
    rgb = cv2.resize(pic, (224, 224), interpolation=cv2.INTER_AREA)[:, :, ::-1]
    arr = rgb.astype(np.float32) / 255
    arr -= np.array([.48145466, .4578275, .40821073], np.float32)
    arr /= np.array([.26862954, .26130258, .27577711], np.float32)
    inputs = {"pixel_values": arr.transpose(2, 0, 1)[None]}
    return norm(encoder("vision").run(None, inputs)[0][0])


def jpeg(pic, width=480):
    h, w = pic.shape[:2]
    if max(h,w)>width:
        scale = width/max(h,w)
        pic = cv2.resize(pic, (max(1, round(w*scale)), max(1, round(h*scale))), interpolation=cv2.INTER_AREA)
    data = cv2.imencode('.jpg', pic, [cv2.IMWRITE_JPEG_QUALITY, 86])[1]
    return 'data:image/jpeg;base64,' + base64.b64encode(data).decode()


@dataclass
class Frame:
    i: int
    t: float
    vector: np.ndarray
    grid: np.ndarray
    thumb: str


class Video:
    def __init__(self, path):
        self.path = str(path)
        self.lock = RLock()
        cap = cv2.VideoCapture(self.path)
        self.fps = cap.get(cv2.CAP_PROP_FPS)
        self.size = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        if self.size < 1 or not math.isfinite(self.fps) or self.fps <= 0:
            raise ValueError('无法读取视频，请使用 H.264 MP4 文件。')
        self.frames = []

    def limit(self, t):
        return min(self.size-1, max(0, math.floor(t * self.fps + 1e-7)))

    def read(self, i):
        cap = cv2.VideoCapture(self.path)
        try:
            if i:
                cap.set(cv2.CAP_PROP_POS_FRAMES, i)
            ok, pic = cap.read()
            if not ok:
                raise ValueError(f'第 {i} 帧无法解码')
            return pic
        finally:
            cap.release()

    def frame(self, i, pic):
        grid = cv2.resize(pic, (128, 128), interpolation=cv2.INTER_AREA)
        return Frame(i, i/self.fps, image_vector(pic), grid, jpeg(pic, 168))

    def prefix(self, t):
        end = self.limit(t)
        stride = max(1, round(self.fps*STEP))
        n = end//stride+1
        with self.lock:
            if len(self.frames)<n:
                cap = cv2.VideoCapture(self.path)
                try:
                    first = len(self.frames)*stride
                    cap.set(cv2.CAP_PROP_POS_FRAMES, first)
                    for i in range(first, (n-1)*stride+1):
                        if not cap.grab():
                            raise ValueError('视频解码提前结束')
                        if i % stride == 0:
                            ok, pic = cap.retrieve()
                            if not ok:
                                raise ValueError('视频帧无法读取')
                            self.frames.append(self.frame(i, pic))
                finally:
                    cap.release()
            return self.frames[:n]


def scores(frame, keys):
    if not keys:
        return [1.,1.,1.,1.]
    prev = keys[-1]
    change = 1-float(frame.vector @ prev.vector)
    novelty = 1-max(float(frame.vector @ k.vector) for k in keys[-64:])
    diff = cv2.absdiff(frame.grid,prev.grid).mean(axis=2)
    patches = diff.reshape(16,8,16,8).mean(axis=(1,3)).ravel()
    local = np.partition(patches,-8)[-8:].mean()
    return np.clip([change/.25, novelty/.25, local/70, (frame.t-prev.t)/MAX_GAP],0,1).round(4).tolist()


class Memory:
    def __init__(self, video, t, policy):
        self.video = video
        self.policy = policy
        self.end = video.limit(t)
        self.frames = video.prefix(t)
        self.keys, self.groups, self.rows = [], [], []
        for f in self.frames:
            values = scores(f,self.keys)
            value = round(sum(a*b for a,b in zip(values,[.35,.25,.25,.15])),4)
            gap = f.t-self.keys[-1].t if self.keys else 0
            reason = ''
            if not self.keys:
                reason = '首帧'
            elif policy=='uniform':
                if gap>=.98:
                    reason='等间隔'
            elif gap>=MAX_GAP-.001:
                reason='时间保底'
            elif values[0]>.8 or (gap>=.72 and value>=.34):
                reason=['语义变化','新颖内容','局部变化'][int(np.argmax(values[:3]))]
            elif gap>=.72 and values[2]>.14 and np.median(cv2.absdiff(f.grid,self.keys[-1].grid))<1:
                reason='局部突变'
            if reason:
                if not self.keys or values[0]>.68 or f.t-self.groups[-1][0].t>=4:
                    self.groups.append([])
                self.groups[-1].append(f)
                self.keys.append(f)
            self.rows.append(dict(i=f.i,t=f.t,parts=values,score=value,reason=reason,
                                  group=len(self.groups),image=f.thumb if reason else None))
        self.events = [norm(np.mean([f.vector for f in group],axis=0)) for group in self.groups]
        self.lookup = {f.i:k for k,g in enumerate(self.groups) for f in g}
        self.now = self.frames[-1]
        if self.now.i!=self.end:
            self.now = video.frame(self.end,video.read(self.end))

    def report(self):
        return dict(rows=self.rows, policy=self.policy, fps=self.video.fps, t=self.now.t,
                    events=[dict(start=g[0].t,end=g[-1].t,ids=[f.i for f in g]) for g in self.groups])

    def retrieve(self, query, n=3, exclude=(), dense=False):
        # Query a segment centroid and its individual keyframes, then apply MMR.
        q = text_vector(query)
        pool = [f for f in (self.frames if dense else self.keys) if f.i not in exclude]
        def similarity(f):
            visual = float(f.vector@q)
            if dense:
                return visual
            return .75*visual+.25*float(self.events[self.lookup[f.i]]@q)
        ranked = sorted([(similarity(f),f) for f in pool],key=lambda p:-p[0])[:64]
        selected = []
        while ranked and len(selected)<n:
            def score(pair):
                relevance, frame = pair
                redundancy = max((float(frame.vector@other.vector) for other in selected),default=0)
                return relevance-.07*redundancy
            j = max(range(len(ranked)),key=lambda k:score(ranked[k]))
            selected.append(ranked.pop(j)[1])
        return sorted(selected,key=lambda f:f.t)

    def evidence(self, indices, width=448):
        frames=[]
        for i in sorted(set(indices)):
            if i<0 or i>self.end:
                raise ValueError('证据超出提问时刻')
            frames.append(dict(i=i,t=i/self.video.fps,image=jpeg(self.video.read(i),width)))
        return frames

    def zoom(self, anchor, query):
        # Search overlapping high-resolution regions instead of assuming a target class.
        pic = self.video.read(anchor.i)
        h,w = pic.shape[:2]
        q = text_vector(query)
        choices=[]
        for x,y in [(0,0),(.4,0),(0,.4),(.4,.4),(.2,.2)]:
            roi = pic[int(y*h):int((y+.6)*h),int(x*w):int((x+.6)*w)]
            choices.append((float(image_vector(roi)@q),roi,[x,y,.6,.6]))
        _, crop, rect = max(choices,key=lambda p:p[0])
        return [dict(i=anchor.i,t=anchor.t,image=jpeg(pic,384)),
                dict(i=anchor.i,t=anchor.t,image=jpeg(crop,800),crop=rect)]

