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


def _closed_cells(image, height):
    import cv2
    import numpy as np
    gray = cv2.cvtColor(image,cv2.COLOR_RGB2GRAY)
    mask = cv2.adaptiveThreshold(gray,255,cv2.ADAPTIVE_THRESH_MEAN_C,cv2.THRESH_BINARY_INV,21,8)
    length = max(18, round(height*1.5))
    def strokes(w,h):
        return cv2.morphologyEx(mask,cv2.MORPH_OPEN,np.ones((h,w),np.uint8))
    rules = cv2.bitwise_or(strokes(length,1),strokes(1,length))
    rules = cv2.morphologyEx(rules,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
    # 只处理由表格线闭合的矩形区域，不把截图中的零散图标当成单元格。
    _,_,stats,_ = cv2.connectedComponentsWithStats(cv2.bitwise_not(rules), connectivity=4)
    return [(int(x),int(y),int(x+w),int(y+h)) for x,y,w,h,area in stats[1:]
             if x>0 and y>0 and x+w<gray.shape[1] and y+h<gray.shape[0]
             and min(w,h)>.65*height and area>.90*w*h]


def grid(image, words):
    height = median(w[3]-w[1] for w in words)
    boxes = _closed_cells(image, height)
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


def _column_cells(boxes, header, groups, column):
    """只使用完整的单元格。跨行、跨列、断线或一个格内有多行交易均不使用。"""
    centers = [(left+right)/2 for left,right,_ in header]
    x = centers[column]
    midpoints = [median((w[1]+w[3])/2 for w in group) for group in groups]
    result = {}
    for left,top,right,bottom in boxes:
        if not left < x < right or sum(left < c < right for c in centers) != 1:
            continue
        first = bisect_right(midpoints, top)
        if first < len(groups) and bisect_right(midpoints, bottom) == first+1:
            result[first] = (left,top,right,bottom)
    return result


def _continued_rules(image, top, bottom, positions):
    """仅认持续延伸的实际竖线，排除文字、阴影或断线。"""
    import numpy as np
    if bottom-top<12 or bottom>image.shape[0]:
        return False
    for x in positions:
        if x<6 or x+6>=image.shape[1]:
            return False
        stripe = image[top+3:bottom,x-6:x+7].mean(axis=2)
        background = np.minimum(stripe[:,:4].max(axis=1),stripe[:,-4:].max(axis=1))
        visible = background[:,None]-stripe[:,5:8] >= 8
        if visible.mean(axis=0).max()<.90:
            return False
    return True


def _open_tail_payer(image, groups, boxes):
    """截图最后一行缺少底边时，仍可由表头所属列、相邻行和两侧实线确认户名格。"""
    last = len(groups)-1
    if last in boxes or last-1 not in boxes or last-2 not in boxes:
        return
    left,prev_top,right,top = boxes[last-1]
    height = top-prev_top
    if (not 0<=prev_top-boxes[last-2][3]<=4
            or any(abs(l-left)>1 or abs(r-right)>1 or abs(b-t-height)>4 for l,t,r,b in boxes.values())):
        return
    bottom = image.shape[0]
    # 只能容纳一行，且所有文字都在上一格下方。不能把下方的汇总、另一笔或截断的文字并进来。
    if (bottom-top>height+4 or min(w[1] for w in groups[last])<top+2
            or max(w[3] for w in groups[last])>=bottom
            or not _continued_rules(image,top,bottom,(left-1,right))):
        return
    boxes[last] = left,top+2,right,bottom


def _open_tail_pair(image, groups, pairs):
    """截图尾行可能缺底边，仅在上方列宽稳定且本行三条竖线都延续时使用相同收支边界。"""
    last = len(groups)-1
    if last-1 not in pairs or last-2 not in pairs:
        return
    a,b = pairs[last-1]
    prev = pairs[last-2]
    if any(not 0<=cell[1]-above[3]<=4 for cell,above in zip((a,b),prev)):
        return
    if any(abs(cell[i]-ref[i])>1 for pair in pairs.values()
           for cell,ref in zip(pair,(a,b)) for i in (0,2)):
        return
    top = max(a[3],b[3])
    bottom = max(word[3] for word in groups[last])
    if (min(word[1] for word in groups[last]) < top or bottom > top+max(a[3]-a[1],b[3]-b[1])+4
            or bottom-top<12 or bottom>image.shape[0]):
        return
    if not _continued_rules(image,top,bottom,(a[0]-1,(a[2]+b[0])//2,b[2])):
        return
    pairs[last] = (a[0],top,a[2],bottom),(b[0],top,b[2],bottom)


def _money_cells(image, boxes, header, groups, column):
    """收支两格各含一个表头中心、同一高度且共享竖线，才可替代表头估算的切分点。"""
    left = _column_cells(boxes,header,groups,column)
    right = _column_cells(boxes,header,groups,column+1)
    pairs = {}
    for line in left.keys() & right.keys():
        a,b = left[line],right[line]
        if 0 <= b[0]-a[2] <= 4 and abs(a[1]-b[1]) <= 2 and abs(a[3]-b[3]) <= 2:
            pairs[line] = a,b
    if len(groups)-1 not in left and len(groups)-1 not in right:
        _open_tail_pair(image,groups,pairs)
    return pairs


def _focused_payer_crops(color, binary):
    """只在户名格内找全部文字的外框，包含初读框外的首尾笔画。"""
    import cv2

    x,y,w,h = cv2.boundingRect(cv2.bitwise_not(binary[:,:,0]))
    if not w or not h:
        return None
    # Paddle 按固定高度缩放。去掉大块留白，重新加白边，避免表格线或底色干扰细笔画。
    pad = max(2,h//9)
    gray = cv2.cvtColor(color[y:y+h,x:x+w],cv2.COLOR_BGR2GRAY)
    return [cv2.cvtColor(cv2.copyMakeBorder(
                patch,pad,pad,2*pad,2*pad,cv2.BORDER_CONSTANT,value=255),cv2.COLOR_GRAY2BGR)
            for patch in (gray,binary[y:y+h,x:x+w,0])]


def _reread_payers(image, cells, recognize):
    """先读整格原色和黑白图，读数不足或有分歧时再聚焦文字复读。"""
    import cv2
    import numpy as np
    import unicodedata

    def compact(name):
        return ''.join(unicodedata.normalize('NFKC', name).split())

    def restores_missing(original, candidate):
        if not 0 < len(candidate)-len(original) <= max(3,len(original)//2):
            return False
        # 只允许加回实际读到的字符，不能用相似名称替换、删除或调换原有字。
        chars = iter(candidate)
        return all(ch in chars for ch in original)

    if not cells:
        return
    crops = []
    for _,(left,top,right,bottom) in cells:
        rgb = image[top:bottom,left:right]
        crops.append(np.ascontiguousarray(rgb[:,:,::-1]))
        gray = cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
        binary = cv2.threshold(gray,160,255,cv2.THRESH_BINARY)[1]
        crops.append(cv2.cvtColor(binary,cv2.COLOR_GRAY2BGR))
    # 两张图紧邻，按同一批次传给本地文字识别器，不重复加载模型。
    values = list(recognize(crops))
    if len(values)!=len(crops):
        return

    def confident(pair):
        return [v['rec_text'].strip() for v in pair if v['rec_score']>=.90 and v['rec_text'].strip()]

    def apply_readings(item, readings, earlier=()):
        original = compact(item['text'])
        names = {compact(s):s for s in (*earlier,*readings) if restores_missing(original,compact(s))}
        if not names:
            return
        # 两种图像都要独立读全，且不能与先前的高置信读数冲突。候选只供人工核实。
        if len(readings)==2 and len({compact(s) for s in (*earlier,*readings)})==1:
            item.setdefault('ocr_original',item['text'])
            item['text'] = readings[0]
        else:
            item['ocr_candidates'] = list(names.values())

    retry, focused = [], []
    for i,(item,_) in enumerate(cells):
        readings = confident(values[2*i:2*i+2])
        if len(readings)==2 and compact(readings[0])==compact(readings[1]):
            apply_readings(item,readings)
            continue
        pair = _focused_payer_crops(*crops[2*i:2*i+2])
        if pair:
            retry.append((item,readings))
            focused.extend(pair)
        else:
            apply_readings(item,readings)
    if retry:
        values = list(recognize(focused))
        for i,(item,earlier) in enumerate(retry):
            readings = confident(values[2*i:2*i+2]) if len(values)==len(focused) else []
            apply_readings(item,readings,earlier)


def bank_transaction_columns(words, image=None, recognize=None):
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
        divider = None
        tolerance = 0
        for j,cut in enumerate(cuts):
            if {labels[j],labels[j+1]}=={'收入','支出'}:
                tolerance = .10*min(b-a for a,b,_ in header[j:j+2])
                divider = j
        rows = [[dict(text=name,colspan=1,rowspan=1) for name in labels]]
        uncertain = []
        body = groups[i+1:]
        payer = labels.index('对方户名') if labels.count('对方户名')==1 else None
        closed = []
        if image is not None and (divider is not None or payer is not None and recognize is not None):
            height = median(w[3]-w[1] for row in body for w in row)
            closed = _closed_cells(image,height)
        boxes = (_column_cells(closed,header,body,payer)
                 if closed and payer is not None and recognize is not None else {})
        if boxes:
            _open_tail_payer(image,body,boxes)
        pairs = (_money_cells(image,closed,header,body,divider)
                 if closed and divider is not None and not ambiguous else {})
        reread = []
        for line,group in enumerate(body):
            cols = [[] for _ in labels]
            box = boxes.get(line)
            pair = pairs.get(line)
            line_cuts = cuts
            if pair:
                line_cuts = cuts.copy()
                line_cuts[divider] = (pair[0][2]+pair[1][0])/2
            previous_payer = []
            for word in group:
                x,right=word[0],word[2]
                middle = (x+right)/2
                index = bisect_right(line_cuts,middle)
                if index == payer:
                    previous_payer.append(word)
                # 拆成单独字框的首尾字可能被表头中点错分到相邻的账号或备注列。
                if (box and box[0]<middle<box[2] and box[1]<(word[1]+word[3])/2<box[3]
                        and abs(index-payer)==1 and re.fullmatch(r'[一-鿿]{1,3}',word[4].strip())
                        and labels[index] in ('对方账号','对方账户','余额','账户余额','备注','摘要','用途','附言')):
                    index = payer
                cols[index].append(word)
                # 收支边界上的金额不能判定方向。若支出表头漏识，只有
                # 金额中心明确对齐收入表头时才允许进入自动核对。
                if pair and index in (divider,divider+1):
                    # 有真实边框时必须整框位于一格内，不允许金额或负号越过收支边线。
                    left,top,end_x,bottom = pair[index-divider]
                    if not (left<=x<right<=end_x and top<(word[1]+word[3])/2<bottom):
                        uncertain.append(len(rows)+1)
                elif (ambiguous or divider is not None and (
                        x+tolerance<line_cuts[divider]<right-tolerance
                        or abs(middle-line_cuts[divider])<=tolerance)
                      or index==income and '支出' not in labels and not start<=middle<=end):
                    uncertain.append(len(rows)+1)
            rows.append([cell(col) for col in cols])
            if box and cols[payer] and cols[income]:
                item = rows[-1][payer]
                if previous_payer and len(previous_payer) != len(cols[payer]):
                    item['ocr_original'] = cell(previous_payer)['text']
                if (re.search(r'[一-鿿]\s*[一-鿿]',item['text']) and not re.search(r'[*●•…]|\.\.',item['text'])
                        and all(box[0] <= (w[0]+w[2])/2 <= box[2] for w in cols[payer])):
                    reread.append((item,box))
        _reread_payers(image,reread,recognize)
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
    recognizer = getattr(getattr(engine,'paddlex_pipeline',None),'text_rec_model',None)
    return bank_transaction_columns(words,pixels,recognizer) or grid(pixels,words) or borderless(words)


if __name__=='__main__':
    import io
    import json
    import sys
    from PIL import Image
    with Image.open(io.BytesIO(sys.stdin.buffer.read())) as source:
        table = restore(source, lambda phase: print('RECEIPT_PHASE='+phase,flush=True),mobile='--pingan-mobile' in sys.argv)
        print('RECEIPT_RESULT='+json.dumps(table))
