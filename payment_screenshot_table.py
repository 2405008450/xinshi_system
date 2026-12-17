"""根据本机 PaddleOCR 文字框和截图中的表格线还原收款凭证。"""
from bisect import bisect_right
from collections import defaultdict
from statistics import median


def lines(words):
    """按纵向中心归行，再按横坐标排序，避免把不同高度的同一行拆开。"""
    groups = []
    for word in sorted(words, key=lambda w: w[1]+w[3]):
        x, y, right, bottom, text = word
        if groups:
            _, top, _, end, _ = groups[-1][0]
            if min(end, bottom)-max(top, y) >= .45*min(end-top, bottom-y):
                groups[-1].append(word)
                continue
        groups.append([word])
    return [sorted(group) for group in groups]


def cell(words, colspan=1, rowspan=1):
    text = '\n'.join(' '.join(w[4] for w in group) for group in lines(words))
    return dict(text=text, colspan=colspan, rowspan=rowspan)


def borderless(words):
    # 在各行的文字间隙中找重叠最多的分隔位置，保留缺值单元格。
    groups = lines(words)
    gaps = []
    for i, group in enumerate(groups):
        for left, right in zip(group, group[1:]):
            if right[0] - left[2] > .35 * min(left[3]-left[1], right[3]-right[1]):
                gaps.append((left[2], right[0], i))
    cuts = []
    while gaps and len(cuts)<31:
        events = defaultdict(int)
        for start, end, _ in gaps:
            events[start] += 1
            events[end] -= 1
        positions = sorted(events)
        active = 0
        candidates = []
        for start,end in zip(positions,positions[1:]):
            active += events[start]
            candidates.append((active, end-start, (start+end)/2))
        count, _, cut = max(candidates)
        if count == 1 and cuts and len(groups)>3:
            break
        cuts.append(cut)
        gaps = [(l,r,i) for l,r,i in gaps if not l<cut<r]
    cuts.sort()
    rows = []
    for group in groups:
        by_column = defaultdict(list)
        for word in group:
            by_column[bisect_right(cuts, (word[0]+word[2])/2)].append(word)
        if len(group)==1 and any(group[0][0]<x<group[0][2] for x in cuts):
            rows.append([cell(group,len(cuts)+1)])
        else:
            rows.append([cell(by_column[i]) for i in range(len(cuts)+1)])
    return dict(rows=rows, columns=len(cuts)+1, layout='aligned')


def grid(image, words):
    import cv2
    import numpy as np
    gray = cv2.cvtColor(image,cv2.COLOR_RGB2GRAY)
    height = median(w[3]-w[1] for w in words)
    mask = cv2.adaptiveThreshold(gray,255,cv2.ADAPTIVE_THRESH_MEAN_C,cv2.THRESH_BINARY_INV,21,8)
    length = max(18, round(height*1.5))
    def strokes(w,h):
        return cv2.morphologyEx(mask,cv2.MORPH_OPEN,np.ones((h,w),np.uint8))
    rules = cv2.bitwise_or(strokes(length,1),strokes(1,length))
    rules = cv2.morphologyEx(rules,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
    # 只处理由表格线闭合的矩形区域，不把截图中的零散图标当成单元格。
    _,_,stats,_ = cv2.connectedComponentsWithStats(cv2.bitwise_not(rules), connectivity=4)
    boxes = [(int(x),int(y),int(x+w),int(y+h)) for x,y,w,h,area in stats[1:]
             if x>0 and y>0 and x+w<gray.shape[1] and y+h<gray.shape[0]
             and min(w,h)>.65*height and area>.90*w*h]
    if len(boxes)<2 or len(boxes)>4000:
        return None

    def edges(side):
        clusters = []
        for point in sorted(v for box in boxes for v in (box[side],box[side+2])):
            if not clusters or point-clusters[-1][0]>max(5,height*.28):
                clusters.append([])
            clusters[-1].append(point)
        return [median(c) for c in clusters]
    xs,ys = edges(0),edges(1)
    cols, n = len(xs)-1, len(ys)-1
    if not 1<=cols<=40 or not 1<=n or cols*n>5000:
        return None
    spans, owner = {}, {}
    for x,y,r,b in boxes:
        left,right = [min(range(cols+1),key=lambda i:abs(xs[i]-v)) for v in (x,r)]
        top,bottom = [min(range(n+1),key=lambda i:abs(ys[i]-v)) for v in (y,b)]
        spans[top,left] = (right-left,bottom-top)
        for i in range(top,bottom):
            for j in range(left,right):
                if (i,j) in owner:
                    return None
                owner[i,j] = (top,left)
    if len(owner)!=cols*n:
        return None
    content = defaultdict(list)
    before,after = [],[]
    for word in words:
        x,y = (word[0]+word[2])/2,(word[1]+word[3])/2
        if y<ys[0] or y>=ys[-1]:
            (before if y<ys[0] else after).append(word)
        elif xs[0]<=x<xs[-1]:
            content[owner[bisect_right(ys,y)-1,bisect_right(xs,x)-1]].append(word)
        else:
            return None
    if len(content)<2:
        return None
    rows = [[cell(group,cols)] for group in lines(before)]
    rows.extend([cell(content[i,j],*spans[i,j]) for j in range(cols) if (i,j) in spans] for i in range(n))
    rows.extend([cell(group,cols)] for group in lines(after))
    return dict(rows=rows,columns=cols,layout='grid')


def bag_icons(image):
    """钱袋轮廓上窄下宽，袋内有居中的菱形。仅在流水左侧查找。"""
    import cv2
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    icons=[]
    for cutoff in (152, 192):
        mask=cv2.threshold(gray,cutoff,255,cv2.THRESH_BINARY_INV)[1]
        contours,tree=cv2.findContours(mask,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
        if tree is None:
            continue
        for i,outer in enumerate(contours):
            x,y,w,h=cv2.boundingRect(outer)
            if x>gray.shape[1]*.25 or h<13 or not .73<w/h<1.14:
                continue
            inner=tree[0,i,2]
            if inner<0 or cv2.contourArea(contours[inner])<w*h*.24:
                continue
            j=tree[0,inner,2]
            while j>=0:
                a,b,c,d=cv2.boundingRect(contours[j])
                if (.21*w<c<.56*w and .2*h<d<.5*h and abs(a+c/2-x-w/2)<.13*w
                        and .47*h<b+d/2-y<.78*h and .28<cv2.contourArea(contours[j])/(c*d)<.8):
                    if not any(abs(y-top)<h*.5 for _,top,_,_ in icons):
                        icons.append((x,y,w,h))
                    break
                j=tree[0,j,0]
    return sorted(icons,key=lambda icon:icon[1])


def pingan_mobile(image, words):
    import re
    from unicodedata import normalize
    icons=bag_icons(image)
    if not icons:
        return None
    def cells(values):
        return [dict(text=value,colspan=1,rowspan=1) for value in values]
    rows=[cells(['对方户名','对方账号','交易时间','收入金额'])]
    def join(group):
        return ''.join(normalize('NFKC',word[4]).strip() for word in group).replace(' ','')
    from datetime import date
    header=[join([w]) for w in words if w[3]<icons[0][1]]
    days=[]
    for text in header:
        try:
            if re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}',text):
                days.append(date.fromisoformat(text))
        except ValueError:
            pass
    def transaction_time(stamp):
        match=re.fullmatch(r'([0-9]{2})-([0-9]{2})([0-9]{2}:[0-9]{2}(?::[0-9]{2})?)',stamp)
        if not match or len(days)!=2 or days[0]>days[1]:
            return stamp
        possible=[]
        for year in range(days[0].year,days[1].year+1):
            try:
                day=date(year,int(match[1]),int(match[2]))
            except ValueError:
                continue
            if days[0]<=day<=days[1]:
                possible.append(day.isoformat()+' '+match[3])
        return possible[0] if len(possible)==1 else stamp
    uncertain=[]
    for i,(x,y,w,h) in enumerate(icons):
        end=min(y+5*h,icons[i+1][1]-.3*h if i+1<len(icons) else image.shape[0])
        groups=lines([word for word in words if word[0]>=x+w and y-.72*h<(word[1]+word[3])/2<end])
        if not groups or (groups[0][0][1]+groups[0][0][3])/2>y+1.15*h:
            rows.append(cells(['位置待确认','','','']))
            continue
        first=groups[0]
        name,amount=join(first),''
        # 分隔金额与公司名称，允许加号、千分符被 OCR 分成不同文字框。
        cuts=[j for j in range(1,len(first)) if first[j][0]-first[j-1][2]>.22*h
              and re.fullmatch(r'[+−-]?¥?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?',join(first[j:]))]
        cuts=[j for j in cuts if join([first[j-1]]) not in ('+','−','-','¥')]
        if len(cuts)==1:
            name,amount=join(first[:cuts[0]]),join(first[cuts[0]:])
        account=join(groups[1]) if len(groups)>1 else ''
        stamp=join(groups[2]) if len(groups)>2 else ''
        tail=re.match(r'^尾号([0-9]{4})(?![0-9])',account)
        if tail:account='尾号'+tail[1]
        stamp=transaction_time(stamp)
        if (not re.fullmatch(r'(?:尾号[0-9]{4}|(?:(?:对方)?账号[:：]?)?[0-9*·•-]{4,40})',account)
                or not amount or amount.startswith(('−','-')) or not amount.lstrip('+¥').strip('0,.')
                or not amount.startswith('+') and '收入' not in header
                or any(code in ''.join(header) for code in ('美元','港币','欧元','USD','HKD','EUR'))):
            uncertain.append(len(rows)+1)
        rows.append(cells([name,account,stamp,amount]))
    return dict(rows=rows,columns=4,layout='pingan_mobile',uncertain=uncertain)


def restore(image, progress=lambda phase: None, *, mobile=False):
    import json
    import numpy as np
    from PIL import ImageOps
    from document_local_ocr import _get_engine
    if image.width*image.height>40_000_000:
        raise ValueError('截图超过 4000 万像素')
    image = ImageOps.exif_transpose(image).convert('RGB')
    image.thumbnail((2400,2400))
    pixels = np.asarray(image)
    words = []
    engine = _get_engine()
    progress('recognizing')
    for result in engine.predict(pixels):
        value = result.json
        if isinstance(value,str):
            value = json.loads(value)
        value = value.get('res',value)
        for text,box in zip(value['rec_texts'],value['rec_boxes'],strict=True):
            x,y,r,b = map(int,box)
            if text.strip() and r>x and b>y:
                words.append((x,y,r,b,text.strip()))
    if not words:
        return None
    progress('restoring')
    if mobile:
        result=pingan_mobile(pixels,words)
        if result:return result
    return grid(pixels,words) or borderless(words)


if __name__=='__main__':
    import io
    import json
    import sys
    from PIL import Image
    with Image.open(io.BytesIO(sys.stdin.buffer.read())) as source:
        table = restore(source, lambda phase: print('RECEIPT_PHASE='+phase,flush=True),mobile='--pingan-mobile' in sys.argv)
        print('RECEIPT_RESULT='+json.dumps(table))
