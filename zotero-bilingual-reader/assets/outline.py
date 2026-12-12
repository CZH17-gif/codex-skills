import collections
import concurrent.futures
import json
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

import fitz
import requests

COMMON = dict(zip("abstract|introduction|related work|background|problem statement|method|methods|methodology|experiments|results|discussion|conclusion|conclusions|conclusion and discussion|references|acknowledgments|acknowledgements|limitations|appendix|motivation|implementation details|evaluation metrics".split("|"), "摘要|引言|相关工作|背景|问题定义|方法|方法|研究方法|实验|结果|讨论|结论|结论|结论与讨论|参考文献|致谢|致谢|局限性|附录|研究动机|实现细节|评估指标".split("|")))
TOKEN = r'(?:[IVXLCDM]{1,6}\.|[A-Z]\.|\d{1,2}(?:\.\d{1,2}){0,4}\.?)'
MARK = re.compile(r'^(' + TOKEN + r')\s+(.+)')
BODY_START = re.compile(
    rf'^(?:{TOKEN}\s+)?(?:abstract|introduction|摘要|引言)(?:$|\s*[:—–])',
    re.IGNORECASE,
)
CJK = re.compile(r'[\u3400-\u9fff]')

def clean(text):
    return ' '.join(unicodedata.normalize('NFKC', text).split())

def page_lines(page):
    lines = []
    census = collections.Counter()
    for block in page.get_text('dict', flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)['blocks']:
        for line in block.get('lines', []):
            spans = [s for s in line['spans'] if s['text'].strip()]
            if not spans: continue
            text = clean(''.join(s['text'] for s in line['spans']))
            dominant = max(spans, key=lambda s: len(s['text']))
            size = round(dominant['size'], 1)
            census[size] += len(text)
            # Affiliation markers may share the text baseline but use a
            # distinctly smaller font than the name they introduce.
            small_number = (
                len(spans) > 1
                and re.fullmatch(r'\d{1,2}', clean(spans[0]['text'])) is not None
                and spans[0]['size'] <= spans[1]['size'] * 0.8
            )
            lines.append((text, line['bbox'], size, dominant['font'], small_number))
    return lines, census.most_common(1)[0][0] if census else 10

def detect(doc):
    result = []
    numbered = []
    major_count = 0
    for page in doc:
        lines, body = page_lines(page)
        body_start = None
        if page.number == 0:
            body_start = min(
                (box[1] for text, box, *_ in lines if BODY_START.match(text)),
                default=None,
            )
        i = 0
        while i < len(lines):
            text, box, size, font, small_number = lines[i]
            i += 1
            if small_number and body_start is not None and box[1] < body_start:
                continue
            if re.fullmatch(TOKEN, text) and i < len(lines):
                nxt, nb, ns, nf, _ = lines[i]
                if abs(box[1]-nb[1]) < max(size,ns)*0.6 and 0 <= nb[0]-box[2] < 70:
                    text += ' '+nxt
                    size,font=ns,nf
                    i += 1
            m = MARK.match(text)
            title = m[2] if m else text
            if len(text)>135 or len(title)<2 or not (re.search('[A-Za-z]', title) or CJK.search(title)): continue
            separate = bool(m and re.fullmatch(r'[A-Z]{1,5}\.',m[1]) and lines[i-1][0]==title)
            roman = bool(m and re.fullmatch(r'[IVXLCDM]+\.',m[1]) and title.isupper())
            if separate or roman or text.casefold() in ('references','acknowledgments','acknowledgements'):
                valid = re.match(r'[A-Z]',title) and (separate or roman or text.casefold() in COMMON)
                if valid:
                    joined=text
                    if joined.endswith('-') and i<len(lines) and lines[i][2]==size:
                        joined=joined[:-1]+(' ' if lines[i][0][:1].isupper() else '')+lines[i][0]
                    numbered.append(dict(title=joined,page=page.number+1,level=1 if roman or not m else 2,x=0,y=round(page.rect.height-box[1]+5,2)))
                    major_count+=int(roman)
            obvious = title.casefold() in COMMON or bool(re.fullmatch(r'(?:附录|第.{1,6}[章节]).{0,35}',title))
            styled = size>=body*1.13 or bool(re.search(r'bold|italic|oblique|heavy|demi',font,re.I)) or title.isupper()
            if not obvious and (not styled or not m and size<body*1.12): continue
            if not obvious and (title.endswith(('.',',',':',';','。')) or len(title.split())>18 or re.match(r'^(?:Fig\.?|Table|Vol\.|IEEE Transactions)\s',title,re.I)): continue
            if not obvious and not m and page.number==0: continue
            if m and (title[0].isdigit() or title[0] in '=+-([{'): continue
            if i<len(lines) and m:
                nxt,nb,ns,nf,_=lines[i]
                if ns==size and nf==font and 0<nb[1]-box[1]<size*1.65 and abs(nb[0]-lines[i-1][1][0])<12 and not MARK.match(nxt) and not re.fullmatch(TOKEN,nxt) and len(nxt)<70:
                    text = text.rstrip('-')+('' if text.endswith('-') else ' ')+nxt
                    i+=1
            level=1
            if m:
                label=m[1].rstrip('.')
                level=(min(5,label.count('.')+1) if label[0].isdigit() else 1 if title.isupper() or len(label)>1 else 2)
            result.append(dict(title=text,page=page.number+1,level=level,x=0,y=round(page.rect.height-box[1]+5,2)))
    if major_count>=3:
        return numbered
    freq=collections.Counter(r['title'] for r in result)
    return [r for r in result if freq[r['title']]<=max(2,len(doc)*0.2)]

def native(doc):
    rows=[]
    for level,title,pg,dest in doc.get_toc(simple=False):
        if not 1<=pg<=len(doc) or dest.get('kind')!=1: continue
        page=doc[pg-1]
        point=dest.get('to') or fitz.Point(0,0)
        rows.append(dict(title=clean(title),page=pg,level=level,x=point.x,y=page.rect.height-point.y))
    return rows

def translate_batch(titles, lang):
    params=dict(client='gtx',sl='auto',tl=lang,dt='t',q='\n'.join(titles))
    response=requests.get('https://translate.googleapis.com/translate_a/single',params=params,timeout=(4,10))
    response.raise_for_status()
    parts=''.join(part[0] for part in response.json()[0] if part[0]).strip().splitlines()
    return dict(zip(titles, parts)) if len(parts)==len(titles) else {}

def build(pdf, cache, online=False):
    with fitz.open(pdf) as doc:
        headings=native(doc) or detect(doc)
        # A translated bookmark can share its label with another section on the
        # same page. Match the position as well as the number before reusing text.
        if any(CJK.search(row['title']) for row in headings):
            english = collections.defaultdict(list)
            for candidate in detect(doc):
                mark = MARK.match(candidate['title'])
                if mark and not CJK.search(candidate['title']):
                    english[candidate['page'], mark[1]].append(candidate)
            for row in headings:
                mark = MARK.match(row['title'])
                if mark and CJK.search(row['title']):
                    matches = english[row['page'], mark[1]]
                    if matches:
                        closest = min(matches, key=lambda r: abs(r['y'] - row['y']))
                        if abs(closest['y'] - row['y']) <= 20:
                            row['original'] = closest['title']
    pending={'en':[], 'zh-CN':[]}
    known={}
    for r in headings:
        t=r['title']
        if 'original' in r: continue
        m=MARK.match(t)
        bare=m[2] if m else t
        if bare.lower() in COMMON: known[t]=COMMON[bare.lower()]
        elif CJK.search(t) and re.search(r'[A-Za-z]{3,}',t) and re.search(r'[｜|／/（(]',t): known[t]=t
        else:
            lang='en' if CJK.search(t) else 'zh-CN'
            if t not in pending[lang]: pending[lang].append(t)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        jobs=[pool.submit(translate_batch,ts[i:i+8],lang) for lang,ts in pending.items() if online for i in range(0,len(ts),8)]
        for job in jobs:
            try: known.update(job.result())
            except (ValueError,requests.RequestException): pass
    complete=True
    for r in headings:
        t=r['title']
        other=r.pop('original',None) or known.get(t)
        if not other: complete=False; continue
        if other!=t: r['title']=t+'  /  '+other if CJK.search(t) else other+'  /  '+t
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=cache.parent,delete=False) as f:
        json.dump(dict(rows=headings,complete=complete),f,ensure_ascii=False)
    os.replace(f.name,cache)

if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]),online="--online" in sys.argv[3:])
