"""Check bundled traces and time isolation. --live reruns six questions, without overwriting archives."""
import argparse
import json
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler

import cv2
from verification import plan, final_text

ROOT = Path(__file__).resolve().parent
client = build_opener(ProxyHandler({}))
BASE = 'http://127.0.0.1:18645'


def post(route, data):
    return client.open(Request(BASE + route, data=json.dumps(data).encode(),
                               headers={'Content-Type': 'application/json'}), timeout=240)


def check(events, cutoff):
    assert [e['stage'] for e in events[:4]] == ['memory','retrieval','draft','claims']
    assert events[-1]['stage'] == 'final' and events[-1]['text']
    mem = events[0]
    assert mem['t'] <= cutoff + 1e-6
    assert all(row['t'] <= cutoff + 1e-6 for row in mem['rows'])
    assert all(f['t'] <= cutoff + 1e-6 for e in events for f in e.get('images', []))
    assert [r['i'] for r in mem['rows'] if r['reason']] == [i for g in mem['events'] for i in g['ids']]
    facts = events[3]['facts']
    assert 1 <= len(facts) <= 3
    for i in range(len(facts)):
        steps = [e for e in events if e.get('index') == i]
        assert steps[0]['images']
        expected = ['evidence', 'check']
        if steps[1]['action'] not in ('等待','无需回看'):
            expected += ['replay','recheck']
        assert [e['stage'] for e in steps] == expected
    print(len(mem['rows']), 'candidates,', len(facts), 'claims,', events[-1]['ms'], 'ms', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args()
    for scene in json.loads((ROOT/'scenes.json').read_text()):
        name = scene['id']
        clip = ROOT/('studio/plaza.mp4' if name=='plaza' else 'semantic/clips/'+name+'.mp4')
        cap = cv2.VideoCapture(str(clip))
        duration = cap.get(cv2.CAP_PROP_FRAME_COUNT)/cap.get(cv2.CAP_PROP_FPS)
        cap.release()
        print(name, end=' ', flush=True)
        if args.live:
            with post('/ask', dict(id=name, time=duration, question=scene['question'])) as response:
                events = [json.loads(line) for line in response]
            assert events[0]['stage']=='start'
            events = events[1:]
        else:
            data = json.loads((ROOT/'semantic/runs'/(name+'.json')).read_text())
            assert data['scene']==scene
            events = data['events']
        check(events, duration)
    for t in (15, 4.5, 0):
        with post('/sample', dict(id='screen',time=t)) as response:
            mem=json.load(response)
        assert mem['t'] <= t and max(r['t'] for r in mem['rows']) <= t
    for kind, expected in [('未发生','等待'),('场景','语义回溯'),('细节','空间放大'),('动作时序','时间加密')]:
        assert plan({'kind':kind},{'status':'不足'},False)[0]==expected
    test=dict(fact={'claim':'虚构事实'},action='空间放大',first={'status':'支持'},second={'status':'冲突'})
    assert final_text([test]).startswith('暂不能确认')
    print('Prefix isolation and replay branches passed.')


if __name__ == '__main__':
    main()
