"""COCO detections and short-lived, camera-local tracks."""
import base64
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from scipy.optimize import linear_sum_assignment

LABELS = """行人 自行车 汽车 摩托车 飞机 公交车 火车 卡车 船 红绿灯 消防栓 停车牌 停车计时器 长椅
鸟 猫 狗 马 羊 牛 大象 熊 斑马 长颈鹿 背包 雨伞 手提包 领带 行李箱 飞盘 滑雪板 单板滑雪板
球 风筝 棒球棒 棒球手套 滑板 冲浪板 网球拍 瓶子 酒杯 杯子 叉子 刀 勺子 碗 香蕉 苹果 三明治
橙子 西兰花 胡萝卜 热狗 披萨 甜甜圈 蛋糕 椅子 沙发 盆栽 床 餐桌 马桶 电视 笔记本电脑 鼠标
遥控器 键盘 手机 微波炉 烤箱 烤面包机 水槽 冰箱 书 钟 花瓶 剪刀 泰迪熊 吹风机 牙刷""".split()


@lru_cache
def detector():
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    path = Path(__file__).parent / ".runtime/yolov10n.onnx"
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def detect(image):
    height, width = image.shape[:2]
    scale = 640 / max(height, width)
    w, h = round(width * scale), round(height * scale)
    dx, dy = (640-w)//2, (640-h)//2
    padded = np.full((640, 640, 3), 114, np.uint8)
    padded[dy:dy+h, dx:dx+w] = cv2.resize(image, (w, h))
    tensor = cv2.dnn.blobFromImage(padded, 1/255, swapRB=True)
    net = detector()
    boxes = net.run(None, {net.get_inputs()[0].name: tensor})[0][0]
    found = []
    for x1, y1, x2, y2, score, cls in boxes:
        if score < .32:
            continue
        x1, x2 = np.clip([(x1-dx)/w, (x2-dx)/w], 0, 1)
        y1, y2 = np.clip([(y1-dy)/h, (y2-dy)/h], 0, 1)
        if x2 <= x1 or y2 <= y1:
            continue
        box = [(x1+x2)/2, (y1+y2)/2, x2-x1, y2-y1]
        found.append(dict(label=LABELS[int(cls)], conf=round(float(score), 3),
                          box=[round(float(v), 5) for v in box]))
    return found


def cost(track, obj, time):
    if track['label'] != obj['label']:
        return 10
    x, y, w, h = track['box']
    dt = min(.55, time - track['t'])
    x += track['vx'] * dt
    y += track['vy'] * dt
    u, v, a, b = obj['box']
    distance = np.hypot((x-u)/max(.04, w, a), (y-v)/max(.04, h, b))
    iw = max(0, min(x+w/2, u+a/2) - max(x-w/2, u-a/2))
    ih = max(0, min(y+h/2, v+b/2) - max(y-h/2, v-b/2))
    iou = iw*ih / max(1e-8, w*h+a*b-iw*ih)
    return .55*(1-iou) + .45*distance


def associate(objects, time, state):
    # The browser owns this state so different videos and tabs never share IDs.
    previous = [o for o in state.get('tracks', []) if 0 < time-o['t'] <= .85]
    next_id = state.get('next', 1)
    matches = {}
    if previous and objects:
        costs = np.array([[cost(p, o, time) for o in objects] for p in previous])
        for i, j in zip(*linear_sum_assignment(np.minimum(costs, .96))):
            if costs[i, j] < .96:
                matches[j] = previous[i]
    for j, obj in enumerate(objects):
        old = matches.get(j)
        x, y = obj['box'][:2]
        obj.update(t=time, vx=0, vy=0, trail=[])
        if old:
            obj['id'] = old['id']
            dt = max(.04, time-old['t'])
            for axis, k in enumerate(('vx', 'vy')):
                obj[k] = round(.45*old[k] + .55*(obj['box'][axis]-old['box'][axis])/dt, 5)
            obj['trail'] = [p for p in old['trail'] if time-p[0] <= 3][-29:]
        else:
            obj['id'] = next_id
            next_id += 1
        obj['trail'].append([time, x, y])
    seen = {o['id'] for o in objects}
    return dict(next=next_id, tracks=objects + [p for p in previous if p['id'] not in seen])


def process(data):
    blob = base64.b64decode(data['jpeg'].split(',', 1)[1], validate=True)
    image = cv2.imdecode(np.frombuffer(blob, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError('无法解码画面')
    return associate(detect(image), data['time'], data['state'])

