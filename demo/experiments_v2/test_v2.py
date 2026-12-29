"""Offline checks of routing and final-answer invariants, including cached full-video -> prefix."""
import sys,unittest,gzip,json
from pathlib import Path
from unittest.mock import patch
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from semantic_memory import Video, Memory
from evidence_router import route
import verification as v

class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.video=Video(root.parent/'semantic/clips/lesson.mp4')
        cls.mem=Memory(cls.video,12,'active')
    def test_page(self):
        for policy in ['uniform','active']:
            m=Memory(self.video,12,policy)
            s=route(m,'第2页的内容是什么？','page')
            self.assertTrue(all(4<=f.t<8 for f in s.frames))
            self.assertTrue(route(m,'第七页是什么？','page').wait)
    def test_causal(self):
        m=Memory(self.video,2,'active')
        for q in ('后面出现了什么？','第2页写了什么？','第5秒时的内容？'):
            s=route(m,q,'text')
            self.assertTrue(s.wait)
            self.assertTrue(all(f.t<=2 for f in s.frames))
        with self.assertRaises(ValueError):m.evidence([m.end+1])
    def test_prefix_protection(self):
        with patch.object(v,'translate',return_value='topic'),patch.object(v,'model',side_effect=AssertionError):
            es=list(v.pipeline(Memory(self.video,2,'active'),'最后一页写了什么？'))
            self.assertEqual(es[-2]['action'],'等待')
    def test_negation(self):
        with patch.object(v,'translate',return_value='text'),patch.object(v,'direct',return_value='无法确认。明天一定下雨。'),patch.object(v,'validate',side_effect=AssertionError):
            es=list(v.pipeline(self.mem,'第一页的文字是什么？',True))
            self.assertEqual(es[-1]['text'],'画面证据不足，无法确认。')
            self.assertEqual(len(es[3]['facts']),1)
    def test_fusion(self):
        for a,b,keep in [('支持','不足',True),('不足','支持',True),('支持','冲突',False),('冲突','支持',False),('不足','不足',False)]:
            x=dict(fact={'claim':'原文'},first=dict(status=a),second=dict(status=b,observation='新断言'))
            answer=v.final_text([x])
            self.assertEqual('原文' in answer,keep)
            self.assertNotIn('新断言',answer)
    def test_exact(self):
        self.assertEqual(v.judge({'claim':'A123'},'显示 A123。')['status'],'支持')
        with patch.object(v,'model',return_value=dict(status='支持')):
            self.assertEqual(v.judge({'claim':'A123'},'显示 A1234。')['status'],'不足')
    def test_claims(self):
        self.assertEqual(v.atoms('未显示。无法确认。'),['未显示。无法确认。'])
        self.assertEqual(len(v.question_parts('什么颜色？后来发生什么？')),2)
        self.assertNotIn('相撞',v.neutral('两辆相撞的汽车是什么颜色？'))
    def test_records(self):
        records=list((root/'raw').glob('*.json.gz'))
        self.assertEqual(len(records),60)
        for path in records:
            b=json.loads(gzip.decompress(path.read_bytes()))
            es=b['events']
            self.assertEqual(es[-1]['stage'],'final')
            self.assertEqual(es[1]['version'],2)
            self.assertTrue(all(f['t']<=b['request']['time'] for e in es for f in e.get('images',[])))
            for i,fact in enumerate(es[4]['facts']):
                evidence=[x for x in es if x.get('index')==i]
                self.assertIn(fact['claim'],es[3]['text'])
                self.assertEqual(evidence[0]['stage'],'evidence')
                self.assertEqual(evidence[1]['stage'],'check')
                if fact['protected']:
                    self.assertEqual(len(evidence),2)
                if len(evidence)>2:
                    self.assertEqual(evidence[-1]['stage'],'recheck')
                    self.assertTrue(set(f['t'] for f in evidence[0]['images'])<=set(evidence[-1]['joint']))
                if not fact['protected'] and es[-1]['decisions'][i]['text']!=fact['claim']:
                    self.assertIn('确认',es[-1]['decisions'][i]['text'])

if __name__=='__main__':unittest.main()

