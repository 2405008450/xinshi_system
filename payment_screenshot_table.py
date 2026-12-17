"""根据本机 PaddleOCR 文字框和截图中的表格线还原收款凭证。"""
from bisect import bisect_right
from collections import defaultdict
from statistics import median
import re

from receipt_amount import amount as receipt_amount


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


# 此处只划分词框，正负号、外币和不规范的数字都应随金额一起交给校验，不能丢给户名。
_MOBILE_AMOUNT_PART = re.compile(
    r'(?:[\d\W]|人民币元?|CNY|RMB|元|USD|HKD|EUR|美元|港币|欧元|支出|转出|借方|付款)+', re.I)


def pingan_mobile(image, words):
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
        # 四列是核对用的规整结果。另保留本笔文字框，避免截去尾号后的附言及时间下方的备注。
        # 前后两笔之间的空隙只分给一笔，不把下一笔户名带入上一笔原文。
        limit=icons[i+1][1]-.72*icons[i+1][3] if i+1<len(icons) else image.shape[0]
        block=[word for word in words if word[0]>=x+w and y-.72*h<(word[1]+word[3])/2<limit]
        original=[[word[4] for word in group] for group in lines(block)]
        groups=lines([word for word in block if (word[1]+word[3])/2<end])
        if not groups or (groups[0][0][1]+groups[0][0][3])/2>y+1.15*h:
            rows.append(cells(['位置待确认','','','']))
            rows[-1][0]['ocr_lines']=original
            continue
        first=groups[0]
        name,amount=join(first),''
        # 从最右端取完整的金额片段。不能把「¥−」「12,34,」丢掉后再尝试解析剩余的正数。
        cut=len(first)
        while cut>1:
            part=join(first[cut-1:cut])
            if part=='...' or not _MOBILE_AMOUNT_PART.fullmatch(part):
                break
            cut-=1
        valid_amount=False
        if cut<len(first) and first[cut][0]-first[cut-1][2]>.22*h:
            name,amount=join(first[:cut]),join(first[cut:])
            raw=' '.join(word[4] for word in first[cut:])
            valid_amount=receipt_amount(raw) is not None and not re.search(r'[+−–—¥$€£-]$',name)
        account=join(groups[1]) if len(groups)>1 else ''
        stamp=join(groups[2]) if len(groups)>2 else ''
        stamp=re.split('备注|附言',stamp,maxsplit=1)[0]
        tail=re.match(r'^尾号([0-9]{4})(?![0-9])',account)
        if tail:account='尾号'+tail[1]
        stamp=transaction_time(stamp)
        if (not re.fullmatch(r'(?:尾号[0-9]{4}|(?:(?:对方)?账号[:：]?)?[0-9*·•-]{4,40})',account)
                or not valid_amount or '支出' in header
                or '+' not in amount and '收入' not in header
                or any(code in ''.join(header) for code in ('美元','港币','欧元','USD','HKD','EUR'))):
            uncertain.append(len(rows)+1)
        rows.append(cells([name,account,stamp,amount]))
        rows[-1][0]['ocr_lines']=original
    return dict(rows=rows,columns=4,layout='pingan_mobile',uncertain=uncertain)


_BANK_FIELDS = re.compile(r'交易时间|交易日期|币种|收入|支出|对方账号|对方户名')
_BANK_EXTRA = (r'交易流水号|银行流水号|流水号|交易序号|账户余额|(?:交易|业务)?摘要|(?:交易)?(?:类型|渠道)|'
               r'(?:付款方|收款方|转账|汇款|交易|付款|收款|客户|对方)?(?:备注|附言|用途)|'
               r'(?:付款方|收款方|付款人|收款人|对方|交易|本人|本方)?(?:账户名称|账户名|账户|账号|户名)')
_WITH_REMARKS = re.compile(_BANK_FIELDS.pattern + '|' + _BANK_EXTRA)


def bank_fields(text):
    """忽略排序图标、标点和单位，保留同一框内所有字段的次序。"""
    return _BANK_FIELDS.findall(re.sub(r'[^一-鿿]', '', text or ''))


def unclear_income_label(text):
    # 允许宽松定位表头，但合计、余额和外币列不能当作单笔人民币进账。
    return '收入' in bank_fields(text) and bool(re.search(
        r'合计|累计|总计|汇总|余额|外币|美元|港币|港元|欧元|日元|英镑|澳元|[€£$]|USD|EUR|HKD|GBP|JPY|AUD',
        text.replace(' ', ''), re.I))


def _bank_header(group):
    header = []
    for x, _, right, _, text in group:
        fields = bank_fields(text)
        # 同一词框里还可能包含「对方户名 备注」等表头。把附加列还原，
        # 不影响流水解析层对收支方向和金额表头的严格判断。
        compact = re.sub(r'[^一-鿿]', '', text)
        if any(token in compact for token in ('备注','附言','用途','摘要','渠道','类型','账户','账号','户名')):
            labels = _WITH_REMARKS.findall(compact)
            if len(labels)>1 or labels==[compact]:
                fields = labels
        if not fields:
            # 保留交易流水号、摘要等额外列，单独识别出的排序图标不占列。
            if re.search(r'[一-鿿]',text):
                header.append((x,right,text.strip()))
            continue
        # Paddle 可能把「收入 ↑ 支出」读成一个词框。按字段字宽定位分界，
        # 只拆表头，不强行拆数据行里跨越收支边界的金额。
        width = (right-x)/sum(map(len, fields))
        for field in fields:
            end = x+len(field)*width
            header.append((x,end,field))
            x = end
    return header


_PA_LABELS = re.compile(r'交易时间|收入|支出|冲正标志|对方[账帐][号户]户名|操作|' + _BANK_EXTRA)


def _pingan_web(group, body):
    """平安网页版一个交易占两行。按左侧日期和时间划分交易，金额及用途在两行中间。"""
    header = []
    for x, _, right, _, text in group:
        labels = _PA_LABELS.findall(re.sub(r'[^一-鿿]', '', text))
        if not labels:
            continue
        width = (right-x)/sum(map(len, labels))
        for label in labels:
            end = x + len(label)*width
            header.append((x, end, '对方账号/户名' if re.fullmatch(r'对方[账帐][号户]户名',label) else label))
            x = end
    labels = [label for _, _, label in header]
    if labels[:3] != ['交易时间', '收入', '支出'] or '对方账号/户名' not in labels:
        return None
    safe = (labels[:6] == ['交易时间','收入','支出','冲正标志','账户余额','对方账号/户名']
            and len(labels)==len(set(labels)) and not any(unclear_income_label(w[4]) for w in group))
    cuts = [(a[1]+b[0])/2 for a,b in zip(header, header[1:])]
    # 时间和对方资料左对齐，收支列右对齐。长户名和用途可能紧挨下一列。
    party = labels.index('对方账号/户名')
    columns = [[] for _ in labels]
    for word in body:
        x, _, right, _, _ = word
        index = bisect_right(cuts, (x+right)/2)
        if x >= header[party][0] - (header[party][1]-header[party][0])*.12:
            index = max(party, bisect_right(cuts, x))
        columns[index].append(word)
    stamps = lines(columns[0])
    if not stamps:
        return None
    groups = []
    for words in stamps:
        # 仅将紧邻日期的时分秒并到上一行，缺失日期的残行不能挂到另一笔。
        value = ''.join(w[4] for w in words).replace('：',':')
        if (groups and re.fullmatch(r'\d\d:\d\d(?::\d\d)?',value)
                and not re.search('[:：]',groups[-1][-1][4])
                and words[0][1]-groups[-1][-1][3] < 1.5*(words[0][3]-words[0][1])):
            groups[-1].extend(words)
        else:
            groups.append(words)
    bounds = [(max(w[3] for w in a)+min(w[1] for w in b))/2 for a,b in zip(groups,groups[1:])]
    data = [[stamp]+[[] for _ in labels[1:]] for stamp in groups]
    uncertain = set()
    for j, column in enumerate(columns[1:],1):
        for word in column:
            x, top, right, bottom, _ = word
            i = bisect_right(bounds, (top+bottom)/2)
            data[i][j].append(word)
            if j in (1,2):
                # 收支跨界、相邻交易间的数字及错入收入列的支出均不得自动入账。
                if (x < cuts[1] < right or j==1 and right>cuts[1]
                        or abs((top+bottom)/2 - (groups[i][0][1]+groups[i][-1][3])/2)>bottom-top):
                    uncertain.add(i+2)
    rows = [[dict(text=label,colspan=1,rowspan=1) for label in labels]]
    for i, cols in enumerate(data,2):
        row = [cell(col) for col in cols]
        if not safe or len(lines(cols[1]))>1 or len(lines(cols[2]))>1:
            uncertain.add(i)
        rows.append(row)
    return dict(rows=rows,columns=len(labels),layout='pingan_web',uncertain=sorted(uncertain))


def bank_transaction_columns(words):
    """广发的支出列可能整列为空。按表头位置切列，不能按行间空隙把收支合并。"""
    groups = lines(words)
    for i, group in enumerate(groups):
        header = _bank_header(group)
        labels = [name for _,_,name in header]
        if '交易时间' not in labels or '收入' not in labels:
            continue
        if len(groups)<=i+1:
            return None
        web = _pingan_web(group,[word for row in groups[i+1:] for word in row])
        if web:
            return web
        cuts = [(left[1]+right[0])/2 for left,right in zip(header,header[1:])]
        income = labels.index('收入')
        start,end,_ = header[income]
        ambiguous = (labels.count('收入')!=1 or labels.count('支出')>1
                     or labels.count('币种')>1 or any(unclear_income_label(word[4]) for word in group))
        limits = []
        for j,cut in enumerate(cuts):
            if {labels[j],labels[j+1]}=={'收入','支出'}:
                tolerance = .10*min(b-a for a,b,_ in header[j:j+2])
                limits.append((cut,tolerance))
        rows = [[dict(text=name,colspan=1,rowspan=1) for name in labels]]
        uncertain = []
        for group in groups[i+1:]:
            cols = [[] for _ in labels]
            for word in group:
                x,right=word[0],word[2]
                middle = (x+right)/2
                index = bisect_right(cuts,middle)
                cols[index].append(word)
                # 收支边界上的金额不能判定方向。若支出表头漏识，只有
                # 金额中心明确对齐收入表头时才允许进入自动核对。
                if ambiguous or any(x+tol<cut<right-tol or abs(middle-cut)<=tol for cut,tol in limits) or (
                        index==income and '支出' not in labels and not start<=middle<=end):
                    uncertain.append(len(rows)+1)
            rows.append([cell(col) for col in cols])
        return dict(rows=rows,columns=len(labels),layout='bank_columns',uncertain=sorted(set(uncertain)))
    return None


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
    return bank_transaction_columns(words) or grid(pixels,words) or borderless(words)


if __name__=='__main__':
    import io
    import json
    import sys
    from PIL import Image
    with Image.open(io.BytesIO(sys.stdin.buffer.read())) as source:
        table = restore(source, lambda phase: print('RECEIPT_PHASE='+phase,flush=True),mobile='--pingan-mobile' in sys.argv)
        print('RECEIPT_RESULT='+json.dumps(table))
