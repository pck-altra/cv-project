"""Local studio. The video stays in the browser; only sampled JPEGs cross localhost."""
import json
import os
from pathlib import Path
import re
from socketserver import TCPServer
import subprocess
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, build_opener, ProxyHandler
import webbrowser
from threading import Thread

from vision import process, LABELS

ROOT = Path(__file__).resolve().parent
URL = 'http://127.0.0.1:18643'
MODEL = 'http://127.0.0.1:18644'
urlopen = build_opener(ProxyHandler({})).open
ALIASES = {'行人': ['行人', '人', 'people', 'person', 'pedestrian'],
           '车辆': ['车辆', '辆车', '汽车总数', 'vehicles'],
           '汽车': ['汽车', '轿车', '小车', 'car'], '自行车': ['自行车', '单车', 'bicycle'],
           '狗': ['狗', 'dog'], '猫': ['猫', 'cat']}
VEHICLES = {'汽车', '卡车', '公交车', '摩托车'}


def infer(frames, prompt):
    content = []
    for frame in frames:
        if not frame['image'].startswith('data:image/jpeg;base64,'):
            raise ValueError('图片格式有误')
        content.append({'type': 'text', 'text': f"视频 {frame['t']:.2f} 秒"})
        content.append({'type': 'image_url', 'image_url': {'url': frame['image']}})
    content.append({'type': 'text', 'text': prompt})
    body = dict(messages=[{'role': 'user', 'content': content}], temperature=0,
                max_tokens=180, cache_prompt=False)
    request = Request(MODEL+'/v1/chat/completions', json.dumps(body).encode(),
                      {'Content-Type': 'application/json'})
    with urlopen(request, timeout=100) as response:
        return json.load(response)['choices'][0]['message']['content'].strip()


def category(question):
    # Do not compare a subset (e.g. people in red) with the whole frame count.
    if re.search('穿|戴|色|左|右|中间|旁边|路上|移动|走|跑|骑|坐|之前|刚才|出现过|总共出现|同时|和|分别|以及|behind|wearing', question):
        return None
    matches = [name for name, words in ALIASES.items() if any(w in question for w in words)]
    matches += [name for name in LABELS if name not in ALIASES and name in question]
    if len(matches)==1:
        return matches[0]
    return None


def parse_number(raw):
    matches = re.findall(r'(\d+|[零一二两三四五六七八九十])\s*(?:个|位|名|辆|只|台|人|把|瓶|张|条|头|本|person|people|cars?|vehicles?|$)', raw.lower().strip('。 .'))
    if len(set(matches)) != 1:
        return None
    text = matches[0].replace('两','二')
    return int(text) if text.isdigit() else '零一二三四五六七八九十'.index(text)


def verify_count(label, recent, raw, counting):
    allowed = VEHICLES if label=='车辆' else {label}
    counts = [sum(o['label'] in allowed for o in f['objects']) for f in recent]
    evidence = f"最近 {len(counts)} 帧检出的{label}数为 " + ' → '.join(map(str, counts))
    n = counts[-1]
    stable = len(counts)==3 and len(set(counts))==1
    if not counting:
        stable = len(counts)==3 and all(counts)
    if not stable or not n:
        return '证据不足', evidence, f'当前检出 {n} 个{label}。遮挡、漏检或数量波动都可能影响判断。'
    if counting:
        claim = parse_number(raw)
        value = n
    else:
        claim = None
        if re.search('没有|未见|未发现|看不到|不存在|无|^no\\b',raw.lower()):
            claim = False
        elif re.search('有|可见|看到|存在|^yes\\b',raw.lower()):
            claim = True
        value = True
    if claim is None:
        return '待复核', evidence, '未能提取单一断言，请对照原答与检测框。'
    if claim==value:
        return '检测支持', evidence, raw
    return '检测冲突', evidence, f'当前检出 {n} 个{label}，与原答不一致。建议核对画面中的框。'


def verify_target(obj, question, raw, start_time):
    trail = [point for point in obj['trail'] if point[0] >= start_time]
    start, end = trail[0], trail[-1]
    x = end[1]
    description = f"#{obj['id']} {obj['label']} · 横坐标 {start[1]:.0%} → {x:.0%}，跨度 {end[0]-start[0]:.1f} 秒"
    if re.search('移动方向|往哪|向哪|朝哪|怎么走|怎么动|往左|往右|向左|向右|moving|direction', question):
        delta = x-start[1]
        if end[0]-start[0]<.5 or abs(delta)<.035 or any(b[0]-a[0]>.5 for a,b in zip(trail,trail[1:])):
            return '证据不足', description, '连续水平位移不足或轨迹有中断，无法确认移动方向。'
        side = '右' if delta>0 else '左'
        answer = f"#{obj['id']} 在画面中整体向{side}移动。"
        found = re.findall(r'(?:朝|向|往|移至|走到|移到|偏向)\s*([左右])',raw)
    elif re.search('哪侧|哪边|哪里|位置|在哪|左边|右边|左侧|右侧|where|side',question):
        side = '左' if x<.43 else '右' if x>.57 else '中'
        answer = f"#{obj['id']} 的中心在画面" + ('中部。' if side=='中' else side+'侧。')
        found = re.findall('[左右]|中(?=央|间|部)',raw)
    else:
        return None
    if len(set(found)) != 1:
        return '轨迹参照', description, answer
    return ('轨迹支持' if found[0]==side else '轨迹冲突'), description, answer


def review_result(recent, raw, review):
    # Only test explicit negative claims against classes seen consistently.
    # Lack of detections cannot establish that an object is absent.
    visible = [{o['label'] for o in frame['objects']} for frame in recent]
    stable = set.intersection(*visible) if len(visible) == 3 else set()
    evidence = '同一模型回看最近观测，开放描述仍需人工确认。'
    if not stable:
        return '模型复核', evidence, review
    evidence += ' 连续三帧均检出' + '、'.join(sorted(stable)) + '。'
    if stable & VEHICLES:
        stable.add('车辆')
    warnings = []
    for source, statement in [('原答', raw), ('复核', review)]:
        for name in sorted(stable):
            if re.search(r'(?:没有|未见|未发现|看不到|不存在|未看到|未显示)'
                         r'(?:显示出?|出现|看到|发现)?(?:任何|明显的?|可见的|其他){0,2}'
                         + re.escape(name) + r'(?!在|正在|正在进行|的|经过|通过)', statement):
                warnings.append(f'{source}中关于“{name}”的否定表述与检测记录可能冲突。')
    if warnings:
        return '疑似冲突', evidence, ' '.join(warnings) + '\n模型复核原文：' + review
    return '模型复核', evidence, review


def ask(data):
    begin = time.monotonic()
    question = data['question'].strip()[:500]
    recent = data['recent'][-3:]
    keys = data['keys'][-3:]
    current = recent[-1]
    target = data.get('target')
    obj = next((o for o in current['objects'] if o['id']==target), None)
    if target and not obj:
        return dict(raw='未调用模型', status='证据不足', evidence=f'当前帧没有 #{target} 的检测框。',
                    answer='无法确认该目标当前的位置和状态。', ms=0)
    label = category(question.lower())
    count = bool(re.search('多少|几[个人名位辆只台条张把本头]|how many', question.lower()))
    existence = bool(re.search('有没有|是否有|有无|有.*[吗么]|is there|are there',question.lower()))
    instruction = '用中文简短回答，最多两句。只描述图中可见事实，看不清就说明。'
    if label and count and not target:
        instruction += '仅统计最后一张图，只回答一个阿拉伯数字和单位，不分帧列举。'
    if target:
        instruction += f'只关注彩色框标出的 #{target}，以画面方向为准。'
    raw = infer(keys, instruction+'图片依时间排列，最后一张是最近的关键帧。问题：'+question)
    verdict = verify_target(obj, question.lower(), raw, keys[0]['t']) if obj else None
    if not target and label and (count or existence):
        verdict = verify_count(label, recent, raw, count)
    if not verdict:
        review_frames = recent
        if target:
            review_frames = [f for f in recent if any(o['id']==target for o in f['objects'])]
        review = infer(review_frames, '请独立回看这几帧，用中文回答：'+question+
                       ('。只看彩色框中目标。' if target else '')+
                       '。待核实的原答为「'+raw+'」。用一句话概括可见事实，一句话指出存疑之处。不要逐句重复原答，不推测地点或身份，合计不超过80个汉字。')
        verdict = review_result(recent, raw, review)
    status, evidence, answer = verdict
    return dict(raw=raw, status=status, evidence=evidence, answer=answer,
                ms=round((time.monotonic()-begin)*1000))


class LocalServer(ThreadingHTTPServer):
    def server_bind(self):
        # A local, offline demo does not need reverse DNS during startup.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT/'studio'), **kwargs)

    def respond(self, status, body):
        payload = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == '/health':
            try:
                with urlopen(MODEL+'/health', timeout=2) as response:
                    self.respond(200, {'studio': True, 'model': response.status==200})
            except OSError:
                self.respond(200, {'studio': True, 'model': False})
        else:
            super().do_GET()

    def do_POST(self):
        if self.path not in ('/detect','/ask') or self.headers.get_content_type()!='application/json':
            return self.send_error(400)
        try:
            size = int(self.headers['Content-Length'])
            if not 0 < size <= 12000000:
                return self.send_error(413)
            data = json.loads(self.rfile.read(size))
            self.respond(200, process(data) if self.path=='/detect' else ask(data))
        except Exception as exc:
            self.respond(500, {'error': str(exc)})

    def log_message(self, *args):
        pass


def main():
    os.chdir(ROOT)
    server = LocalServer(('127.0.0.1',18643), Handler)
    command = ['llama-server','--offline','--host','127.0.0.1','--port','18644',
               '-m','.runtime/Qwen3VL-2B-Instruct-Q4_K_M.gguf',
               '--mmproj','.runtime/mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf',
               '-c','8192','-np','1','--no-ui']
    model = subprocess.Popen(command)
    print('循迹 ·', URL, '   Ctrl+C 停止服务', flush=True)
    if not os.getenv('NO_BROWSER'):
        Thread(target=webbrowser.open, args=(URL,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        model.terminate()
        model.wait()


if __name__=='__main__':
    main()

