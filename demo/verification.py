"""Ground an answer in a timestamped video prefix. Stream each decision to the UI."""
import json
import re
import time
from urllib.request import Request
import numpy as np

from server import MODEL, urlopen
from semantic_memory import text_vector


def schema(**fields):
    props={}
    for key, value in fields.items():
        if isinstance(value, dict):
            props[key]=value
        else:
            props[key]={'type':'string'}
            if value:
                props[key]['enum']=value
    return dict(type='object',properties=props,required=list(props),additionalProperties=False)


def model(prompt, images=(), structure=None, limit=160, retry=True):
    content=[]
    for item in images:
        label = '细节裁剪' if item.get('crop') else '完整画面'
        content.append({'type':'text','text':f"{item['t']:.2f} s {label}"})
        content.append({'type':'image_url','image_url':{'url':item['image']}})
    content.append({'type':'text','text':prompt})
    data=dict(messages=[{'role':'user','content':content}],temperature=0,
              max_tokens=limit,cache_prompt=False,repeat_penalty=1.12)
    if structure:
        data['response_format']={'type':'json_schema','json_schema':{'name':'result','schema':structure}}
    req=Request(MODEL+'/v1/chat/completions', json.dumps(data,ensure_ascii=False).encode(),
                {'Content-Type':'application/json'})
    with urlopen(req,timeout=120) as stream:
        choice=json.load(stream)['choices'][0]
    answer=choice['message']['content'].strip()
    if not answer:
        raise ValueError('模型没有生成内容，请重新提问。')
    if structure:
        try:
            return json.loads(answer)
        except json.JSONDecodeError:
            if not retry:
                raise
            return model(prompt+' 每个字段限一句话，禁止解释。', images, structure, limit*2, False)
    return re.sub(r'(.{4,30}?)(?:\1){2,}',r'\1',answer)


def translate(question):
    prompt='将问题转成描述可见内容的简短英文图像搜索词。不要回答问题，只输出英文。问题：'+question
    query=model(prompt,limit=40)
    if not re.search('[a-zA-Z]',query):
        query=model('Translate into English. Output English only: '+question,limit=48)
    return ' '.join(query.split()[:18])


JUDGE=schema(status=['支持','冲突','不足'])
from evidence_router import route

UNCERTAIN=re.compile('无法|不能确定|不能确认|不能判断|不确定|不足以|不清楚|看不清|未提供|未显示|没有显示|看不到|无法得知|未知|证据不足|未展示|未见|无从|难以|无法辨认')
OUTCOME=re.compile('终场|最终比分|最终胜|最终是.*胜|比赛结束|最终.*获胜')
def kind_of(text):
    if re.search('文字|代码|提示|报错|显示|分辨率|像素|格式|比分|屏幕|数字|标签|文件|编号|[A-Z]{2,}|[0-9]{2,}',text):
        return '文字数字'
    if re.search('先后|先出现|之前|之后|顺序|动作|移动|过程|随后|正在做|翻炒|搅拌',text):
        return '动作时序'
    if re.search('颜色|穿着|外观|哪种|手中|餐具|拿着|食材|什么色',text):
        return '细节'
    return '场景'

def question_parts(question):
    parts=[s.strip() for s in re.findall(r'[^？?\n]+[？?]?',question) if s.strip()]
    if len(parts)>1 and not parts[-1].endswith(('？','?')):
        parts[-2:]=[''.join(parts[-2:])]
    return parts if 1<len(parts)<=3 else [question]

def direct(question,images,scope):
    prompt=('只根据这些按时间排序的图像，简短中文回答。仅输出所问的一个答案，不添加时间、原因或其他细节。'
            '问题的前提可能不成立，没看见所问事件或不能辨认时只答“画面证据不足，无法确认”。'
            '不得猜选项或推断未来。'+scope+'。问题：'+question)
    if OUTCOME.search(question):
        prompt='只有画面明确显示比赛已结束才能确认结果，进行中的比分不能用于推断。'+prompt
    text=model(prompt,images,limit=96)
    if len(text)<=70 or UNCERTAIN.search(text):
        return text
    # A long response can be cut off mid-clause. Request a single short visual answer.
    try:
        short=model('只给出一个简短中文答案，最多二十字，不描述推理。无依据就填无法确认。'
                    +scope+'。'+question,images,structure=schema(answer=None),limit=80)['answer'].strip()
        if 0<len(short)<=70:
            return short
    except (KeyError,json.JSONDecodeError):
        pass
    return '原答过长且未能提取明确结论，暂时无法确认。'

def neutral(question):
    if OUTCOME.search(question):
        return '有没有明确的终场标志或结束画面？若有，再读出终场结果。'
    if re.search('发生.+时|相撞|出示|碰撞|事故|车祸',question):
        return '画面中实际发生了什么？只描述直接可见的人物、动作与物品。'
    return '先检查事件或物品是否实际可见。只有可见才回答，保留原问题的时间和参照系。'+question

def observe(fact,images):
    prompt=('请独立看图，不猜测、不补充背景。裁剪图与同一时刻整图属于同一画面。'
            '如果没有直接证据只说无法确认。用一句话回答。'+fact['scope']+'。'+fact['probe'])
    return model(prompt,images,limit=90)

def atoms(answer):
    # Copy only literal spans. Never reconstruct a positive claim from a negative answer.
    if UNCERTAIN.search(answer):return [answer]
    bits=[s.strip() for s in re.findall(r'[^。；\n]+[。；]?',answer) if s.strip()]
    return bits if 1<=len(bits)<=3 else [answer]


def judge(fact, observation):
    # Exact positive OCR matches can be checked directly for a standalone identifier.
    token=fact['claim'].strip(' 。“”\n')
    if (re.fullmatch(r'[A-Za-z]+[0-9]+|[A-Za-z0-9_-]+\.[A-Za-z]+|[0-9]+(?:\.[0-9]+)?%|[0-9]+[×x][0-9]+',token)
        and not UNCERTAIN.search(observation) and not re.search('不|没有|未|并非|非此|可能|不是|或者|而是',observation)
        and re.search(r'(?<![A-Za-z0-9])'+re.escape(token)+r'(?![A-Za-z0-9])',observation,re.I)):
        return dict(status='支持',observation=observation,reason='同一时间窗口的独立观察逐字复现了该值。')

    prompt=('只根据独立观察核对待查事实。只有明确支持所有关键细节才选支持，明确相反才选冲突。'
            '未提及、模糊、数值读不清或只有推测均选不足。只输出状态。'
            '\n待查事实：'+fact['claim']+'\n独立观察：'+observation)
    result=model(prompt,structure=JUDGE,limit=40)
    result['reason']={'支持':'观察与待查事实相符。','冲突':'独立观察给出了不同的描述。',
                      '不足':'观察未能覆盖关键细节。'}[result['status']]
    if UNCERTAIN.search(observation):
        result=dict(status='不足',reason='独立观察未给出明确证据。')
    # Reject numbers introduced by the draft but absent from the observation.
    numbers=set(re.findall(r'\d+(?:\.\d+)?',re.sub(r'\d+(?:\.\d+)?秒时','',fact['claim'])))
    if result['status']=='支持' and not numbers.issubset(set(re.findall(r'\d+(?:\.\d+)?',observation))):
        result=dict(status='不足',reason='独立观察没有复现原答中的全部数字。')
    codes=set(re.findall(r'[A-Z]{2,}|[A-Z]\d+',fact['claim']))
    if result['status']=='支持' and not all(c in observation.upper() for c in codes):
        result=dict(status='不足',reason='原答中的缩写或编号未在独立观察中复现。')
    return dict(observation=observation,**result)


def validate(fact, images):
    return judge(fact,observe(fact,images))


def plan(fact, result, thorough):
    kind=fact['kind']
    if kind=='未发生':
        return '等待','问题涉及尚未确认的结果，仅使用提问前的画面。'
    if result['status']=='支持' and not thorough and kind not in ('动作时序','文字数字'):
        return '无需回看','初次观测支持该事实，未触发进一步取证。'
    if kind=='文字数字' or kind=='细节':
        return '空间放大','细节或文字需要从原图定位局部并重新辨认。'
    if kind=='动作时序':
        return '时间加密','稀疏帧可能遗漏动作中间过程，补取相邻原始帧。'
    return '语义回溯','从已处理的候选帧中检索本次验证尚未使用的画面。'


def replay(memory,action,query,scope):
    used={f.i for f in scope.frames}
    if action=='空间放大':
        anchor=next(f for f in scope.frames if f.i==scope.anchor)
        return memory.zoom(anchor,query)
    if action=='时间加密':
        # Cover the gaps between original anchors, not just the last event.
        ids=[int(i) for i in np.linspace(scope.start,scope.end,7,dtype=int) if i not in used]
        return memory.evidence(ids[:4],352)
    pool=[f for f in memory.frames if scope.start<=f.i<=scope.end and f.i not in used]
    q=text_vector(query)
    return memory.evidence([f.i for f in sorted(pool,key=lambda f:-float(f.vector@q))[:3]])

def decide(item):
    if item.get('guard'):
        return item['guard'],'保留不确定性，不把提问中的前提当作事实。'
    first=item['first']['status']
    second=item.get('second',{}).get('status')
    if '冲突' in (first,second):
        return '暂不能确认，证据存在冲突。','观测与原答矛盾，不把新观测直接写成答案。'
    if '支持' in (first,second):
        return item['fact']['claim'],('首验已支持，补充信息不足以推翻原证据。' if second=='不足' else '原答陈述获得画面支持。')
    return '画面证据不足，无法确认。','当前取证没有提供足够支持。'

def final_text(items):
    return '\n'.join(dict.fromkeys(decide(item)[0] for item in items))

def pipeline(memory,question,thorough=False):
    start=time.monotonic()
    yield dict(stage='memory',**memory.report(),version=2)
    groups=[]
    for part in question_parts(question):
        query=translate(part)
        # A follow-up asking about a later outcome needs the final segment.
        # A single comparative question still uses both ends of the timeline.
        focus=part
        if groups and re.match('^(后来|最后|最终)',part) and not re.search('先后|顺序|之前|最初',part):
            focus=re.sub('^后来','最终',part)
        scope=route(memory,focus,query)
        groups.append((part,query,scope))
    all_frames=[f.i for _,_,s in groups for f in s.frames]
    images=memory.evidence(all_frames,512)
    fps=memory.video.fps
    yield dict(stage='retrieval',query=' / '.join(q for _,q,_ in groups),images=images,
               routes=[dict(question=p,reason=s.reason,start=s.start/fps,end=s.end/fps,times=[f.t for f in s.frames]) for p,_,s in groups])
    facts=[]
    drafts=[]
    bindings=[]
    for part,query,s in groups:
        subset=[x for x in images if x['i'] in {f.i for f in s.frames}]
        answer=s.wait+'，暂时无法确认。' if s.wait else direct(part,subset,s.reason)
        drafts.append(answer)
        for text in (atoms(answer) if len(groups)==1 else [answer]):
            guard=bool(s.wait or UNCERTAIN.search(text))
            fact=dict(claim=text,query=query,probe='不扩写原答' if guard else neutral(part),
                      kind='未发生' if s.wait else ('保留拒答' if guard else kind_of(part+text)),
                      scope=s.reason,protected=guard)
            facts.append(fact)
            bindings.append(s)
    yield dict(stage='draft',text='\n'.join(drafts))
    yield dict(stage='claims',facts=facts)
    items=[]
    for i,(fact,s) in enumerate(zip(facts,bindings)):
        evidence=memory.evidence([f.i for f in s.frames],512)
        yield dict(stage='evidence',index=i,query=fact['query'],images=evidence,scope=s.reason)
        if fact['protected']:
            first=dict(status='保留',observation=fact['claim'],reason='未生成肯定事实，跳过再推断。')
            action='等待' if s.wait else '无需回看'
            why=s.wait or '初答已明确表达证据不足，避免改写成无依据的肯定句。'
        else:
            first=validate(fact,evidence)
            action,why=plan(fact,first,thorough)
        item=dict(fact=fact,first=first,action=action,guard=(fact['claim'] if s.wait else '画面证据不足，无法确认。') if fact['protected'] else '')
        yield dict(stage='check',index=i,first=first,action=action,why=why)
        if action not in ('无需回看','等待'):
            more=replay(memory,action,fact['query'],s)
            yield dict(stage='replay',index=i,images=more,action=action)
            # Re-check in the joint context. Retain the original full-resolution input.
            joint=sorted(evidence+[f for f in more if f.get('crop') or f['i'] not in {x['i'] for x in evidence}],key=lambda x:x['i'])
            second=validate(fact,joint) if more else dict(status='不足',reason='没有额外画面。',observation='无新增证据')
            item['second']=second
            yield dict(stage='recheck',index=i,second=second,joint=[x['t'] for x in joint])
        items.append(item)
    yield dict(stage='final',text=final_text(items),ms=round((time.monotonic()-start)*1000),
               decisions=[dict(text=decide(x)[0],reason=decide(x)[1]) for x in items])

