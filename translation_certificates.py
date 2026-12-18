"""凯琛证件分类。只在统计进程内检查文字，不保存证件号码或原文。"""
import re
import unicodedata
from pathlib import PureWindowsPath
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field, field_validator, model_serializer

BankVariant = Literal['柜台打印版', '下载版']


class IdentitySplit(BaseModel):
    """仅用于从当前用户的统计任务读取逐页依据，不进入证件及核实记录。"""
    job_id: str = Field(min_length=1, max_length=128)
    file_index: int = Field(ge=0, strict=True)


class Certificate(BaseModel):
    category: Literal['身份证', '成绩单', '毕业证/学位证', '获奖证书', '户口簿', '营业执照',
                      '结婚证/离婚证', '出生证', '银行流水', '发票', '其余各类证明文件']
    review: bool = False
    variant: BankVariant | None = None
    review_reasons: list[str] = Field(default_factory=list)
    review_confirmed: bool = False
    review_confirmation_id: UUID | None = None
    identity_split: IdentitySplit | None = Field(default=None, exclude=True)

    @field_validator('variant')
    @classmethod
    def bank_only(cls, value, info):
        return value if info.data.get('category') == '银行流水' else None

    @model_serializer(mode='wrap')
    def serialize(self, handler):
        data = handler(self)
        if self.variant is None:
            data.pop('variant', None)
        if not self.review_reasons:
            data.pop('review_reasons', None)
        if 'review_confirmed' not in self.model_fields_set:
            data.pop('review_confirmed', None)
        if self.review_confirmation_id is None:
            data.pop('review_confirmation_id', None)
        elif 'review_confirmation_id' in data:
            data['review_confirmation_id'] = str(self.review_confirmation_id)
        return data


def compact(text):
    """只生成匹配用的副本，原文、OCR 预览和工作量不做归一化。"""
    # 同银行流水截图先统一全半角和兼容字形，再忽略空白、标点、图标和不可见分隔符。
    # 字母和数字仍是有效内容，避免把两个无关词片段跨编号拼成证件名。
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', str(text or '')))


HOUSEHOLD_RELATION = '户主或与户主关系'

# 顺序决定多类命中时的初始选择。记录核实原因只引用规则里的固定词，不截取原文。
# 每项依次为类别、文件名关键词和正文关键词。
_KEYWORDS = (
    ('身份证', ('身份证',), ('公民身份号码',)),
    ('成绩单', ('成绩单', '成绩表'), ('成绩单', '成绩表')),
    ('毕业证/学位证', ('毕业证', '学位证'), ('毕业证', '学位证')),
    ('获奖证书', ('荣誉证书', '聘书'), ('荣誉证书', '聘书')),
    ('户口簿', ('户口',), ('户主姓名', '常驻人口登记卡', '常住人口登记卡', HOUSEHOLD_RELATION)),
    ('营业执照', ('营业执照',), ('营业执照',)),
    ('结婚证/离婚证', ('婚证',), ('婚证',)),
    ('出生证', ('出生证', '出生医学证明'), ('出生证', '出生医学证明')),
    ('银行流水', ('流水',), ('流水',)),
    ('发票', ('发票',), ('发票',)),
)


# 拆页只保存规则词和计份标记出现次数，不保存号码、姓名或原文。
_ID_TITLE = '居民身份证'
_ID_NUMBER = '公民身份号码'
_ID_VALUE = re.compile(r'(?<![0-9])[0-9]{17}[0-9Xx](?![0-9Xx])')
_ID_BIRTH = re.compile(r'出生(?!证|医学证明)')
# 完整标题已包含简称。匹配词不相互包含，避免把同一处“毕业证书”计算两次。
_TITLE_RULES = {
    '毕业证/学位证': ('diploma_count', ('毕业证', '学位证')),
    '营业执照': ('license_count', ('营业执照',)),
    '结婚证/离婚证': ('marriage_count', ('婚证',)),
    '出生证': ('birth_count', ('出生证', '出生医学证明')),
    '发票': ('invoice_count', ('发票',)),
}
AUTO_SPLIT_CATEGORIES = frozenset(('身份证', '成绩单', *_TITLE_RULES))
_OTHER = '其余各类证明文件'
_EXAM_LEVELS = ('四级', '六级')
_PAGE_KEYWORDS = tuple(dict.fromkeys([
    *(word for _, _, words in _KEYWORDS for word in words),
    '结婚证', '离婚证', '奖', _ID_TITLE, *_EXAM_LEVELS,
]))


def _supported_id_labels(parts):
    """按同页号码栏的位置配对，不把一张证件的两种佐证分给两张证件。"""
    # 通常先出现“出生”，接着是号码栏，最后是号码值。相邻两栏之间若先有号码
    # 再有“出生”，分别对应前后两张；只有一张的两种佐证时，该栏只计一次。
    labels = len(parts) - 1
    supported = set()
    births = numbers = 0
    for i, part in enumerate(parts):
        number = _ID_VALUE.search(part)
        birth = _ID_BIRTH.search(part)
        if number:
            numbers += 1
            supported.add(max(0, i - 1))
        if birth:
            births += 1
            if not number or birth.start() > number.start():
                supported.add(min(i, labels - 1))
    # OCR 也可能把“出生”排在对应栏之后，按有该标志的区段数补足，不叠加两种标志。
    return min(labels, max(len(supported), births, numbers))


def _document_features(body):
    data = {'keywords': [word for word in _PAGE_KEYWORDS if word in body]}
    data.update({key: hits for key, titles in _TITLE_RULES.values()
                 if (hits := sum(body.count(title) for title in titles))})
    if _ID_NUMBER in body:
        parts = body.split(_ID_NUMBER)
        data['id_number_count'] = len(parts) - 1
        if supported := _supported_id_labels(parts):
            data['id_supported_count'] = supported
    return data


_HEAD_FIELD = re.compile(HOUSEHOLD_RELATION + r'户主(?!或与户主关系|姓名|签[字名章]|之|的|关系|变更)')


def household_text_count(text):
    """纯文本没有坐标，只取紧接完整栏名的值，不能跨页或把下一个栏名当作值。"""
    return sum(len(_HEAD_FIELD.findall(compact(part))) for part in str(text or '').split('\f'))


def _page_signals(text, head_count=None):
    """同一页的户口簿关系栏优先于公民身份号码。只处理分类副本，不改工作量原文。"""
    body = compact(text)
    if head_count is None and HOUSEHOLD_RELATION not in body:
        return body, 0
    if head_count is None:
        head_count = household_text_count(text)
    if HOUSEHOLD_RELATION not in body:
        # 左右单元格的坐标可以还原提取顺序被打乱的关系栏。
        body += '\n' + HOUSEHOLD_RELATION
    return body.replace(_ID_NUMBER, '').replace(_ID_TITLE, ''), head_count


def page_features(text, *, image_error=False, failed_images=0, household_head_count=None):
    body, heads = _page_signals(text, household_head_count)
    data = _document_features(body)
    if heads:
        data['household_head_count'] = heads
    if not body:
        data['blank'] = True
    if image_error:
        data['image_error'] = True
    if failed_images:
        data['failed_images'] = failed_images
    return data


def clean_page_features(data):
    """入库前按白名单重建，旧的逐页统计缺少特征时不能当作已识别的空白页。"""
    if not isinstance(data, dict) or not isinstance(data.get('keywords'), list):
        return None
    keywords = data['keywords']
    # 旧提取记录可能包含简称“身份证”。允许读取，重新分类时不再使用。
    if any(word not in _PAGE_KEYWORDS and word != '身份证' for word in keywords):
        return None
    failed = data.get('failed_images', 0)
    if type(failed) is not int or failed < 0:
        return None
    clean = {'keywords': [word for word in _PAGE_KEYWORDS if word in keywords]}
    if 'household_head_count' in data:
        count = data['household_head_count']
        if type(count) is not int or not 0 <= count <= 99999999 or HOUSEHOLD_RELATION not in keywords:
            return None
        clean['household_head_count'] = count
    if 'id_number_count' in data:
        count = data['id_number_count']
        if type(count) is not int or not 0 <= count <= 99999999 or bool(count) != (_ID_NUMBER in keywords):
            return None
        clean['id_number_count'] = count
    elif _ID_NUMBER in keywords:
        clean['id_number_count'] = 1
    if 'id_supported_count' in data:
        supported = data['id_supported_count']
        if type(supported) is not int or not 1 <= supported <= clean.get('id_number_count', 0):
            return None
        clean['id_supported_count'] = supported
    for key, titles in _TITLE_RULES.values():
        known = sum(word in keywords for word in titles)
        if not known and key not in data:
            continue
        # 旧版只保存是否命中，至少按能确认的不同关键词各计一次。
        count = data.get(key, known)
        if type(count) is not int or not known <= count <= 99999999 or (count and not known):
            return None
        clean[key] = count
    if 'split_source_category' in data:
        source = data['split_source_category']
        if not isinstance(source, str) or source not in AUTO_SPLIT_CATEGORIES:
            return None
        clean['split_source_category'] = source
    if 'original_pages' in data:
        total = data['original_pages']
        if type(total) is not int or not 1 <= total <= 99999999:
            return None
        clean['original_pages'] = total
    for key in ('blank', 'image_error', 'identity_attachment', 'identity_source'):
        if not isinstance(data.get(key, False), bool):
            return None
        if data.get(key):
            clean[key] = True
    if failed:
        clean['failed_images'] = failed
    return clean


def _has_exam_level(text):
    return any(word in text for word in _EXAM_LEVELS)


def _match_categories(filename, body, *, exam_file=False):
    for category, name_words, body_words in _KEYWORDS:
        for source, text, words in (('文件名', filename, name_words), ('正文', body, body_words)):
            keyword = next((word for word in words if word in text), None)
            if keyword:
                if category == '成绩单' and (exam_file or _has_exam_level(filename) or _has_exam_level(body)):
                    category = _OTHER
                yield category, f'{source}含“{keyword}”'
                break


def _identity_back(part):
    # 背面只随已找到号码栏的证件保留，标题本身不能确定文件类型。
    return _ID_TITLE in part and not any(_match_categories('', part))


def _paired_backs(features):
    """同组内每个完整正面最多配一页背面，其他页或缺少佐证时仍需核实。"""
    backs = []
    fronts = 0
    for index, item in enumerate(features):
        labels = item.get('id_number_count', 0)
        if labels and labels == item.get('id_supported_count'):
            fronts += labels
        elif _identity_back(item['keywords']):
            backs.append(index)
        else:
            return []
    return backs if len(backs) <= fronts else []


def paired_identity_back_pages(rows, assigned):
    """仅用于逐页列表显示。重新拆分仍按所选页独立判断，不把配对结果存进识别特征。"""
    groups = {}
    for row in rows:
        groups.setdefault(assigned.get(row['page']), []).append(row)
    paired = set()
    for group in groups.values():
        features = [row['certificate_features'] for row in group]
        if any(item.get('image_error') or item.get('failed_images') for item in features):
            continue
        paired.update(group[i]['page'] for i in _paired_backs(features))
    return paired


def _missing_transcript_titles(page_numbers, parts):
    return [str(page) for page, text in zip(page_numbers, parts)
            if '成绩单' not in text and '成绩表' not in text]


def _exam_file(filename, parts):
    # 标题与考试等级可能在不同页。有明确类型的页面仅影响本页，避免误改同文件的普通成绩单。
    return _has_exam_level(filename) or any(
        _has_exam_level(part) and not any(_match_categories('', part)) for part in parts)


def _source_pages(filename, parts, features):
    """整份识别和分组共用原单选择规则。返回页索引，交由调用方映射到原文件页码。"""
    if len(parts) < 2:
        return None, []
    has_front = any(_ID_NUMBER in part for part in parts)
    if '身份证' in filename and not has_front:
        # 文件名与全文不符的身份证走人工核实，不因其他证件触发拆分。
        return None, []
    # 有对应正文页时，以文件名标注的主类保留原单；文件名不明确则按原识别顺序选择。
    exam_file = _exam_file(filename, parts)
    source = next((kind for kind, _ in _match_categories(filename, '', exam_file=exam_file)), None)
    if not source:
        source = next((kind for kind, _, words in _KEYWORDS
                       if any(word in part for part in parts for word in words)), None)
    if source == '成绩单':
        titled = [i for i, part in enumerate(parts) if not exam_file and not _has_exam_level(part)
                  and ('成绩单' in part or '成绩表' in part)]
        if titled:
            return source, titled
    # 四、六级证明不能作为成绩单主单。混合文件仍可由其他明确的证件主单拆出证明页。
    if source == _OTHER or (source == '成绩单' and any(_has_exam_level(part) for part in parts)):
        source = next((kind for kind, (key, _) in _TITLE_RULES.items()
                       if any(feature.get(key) for feature in features)), None)
    if source in _TITLE_RULES:
        key, _ = _TITLE_RULES[source]
        counts = [feature.get(key, 0) for feature in features]
        if any(counts):
            retained = [i for i, count in enumerate(counts) if count]
            return source, retained if sum(counts) < len(parts) else []
    if has_front:
        return '身份证', [i for i, part in enumerate(parts) if _ID_NUMBER in part or _identity_back(part)]
    return None, []


def identity_groups(name, page_rows, *, mark=False):
    """证件页留在原单，其他页只按正文分组，顺序按每类首次出现的原页码。"""
    if len(page_rows) < 2:
        return []
    features = [clean_page_features(row.get('certificate_features')) for row in page_rows]
    if not all(features):
        return []
    parts = [feature['keywords'] for feature in features]
    filename = compact(PureWindowsPath(name).stem)
    source, retained = _source_pages(filename, parts, features)
    if not retained or len(retained) == len(parts):
        return []
    kept = set(retained)
    exam_file = _exam_file(filename, parts)
    attached_front = any(_ID_NUMBER in part for i, part in enumerate(parts) if i not in kept)
    groups = {}
    for index, row in enumerate(page_rows):
        if mark:
            feature = row['certificate_features']
            feature['split_source_category'] = source
            if source in _TITLE_RULES and index in kept:
                feature['original_pages'] = len(parts)
            feature['identity_source' if index in kept else 'identity_attachment'] = True
        if index in kept:
            continue
        category = _page_body_category(parts[index], exclude=source, has_front=attached_front,
                                       exam_file=exam_file) or _OTHER
        groups.setdefault(category, []).append(row['page'])
    return list(groups.values())


def classify(name, texts, pages, *, uncertain=False, extraction_reasons=(), page_boundaries=True,
             household_counts=None):
    filename = compact(PureWindowsPath(name).stem)
    signals = [_page_signals(text, (household_counts or {}).get(i)) for i, text in enumerate(texts, 1)]
    parts = [body for body, _ in signals]
    reasons = list(extraction_reasons)
    if uncertain:
        reasons.append('内嵌图片检测或识别未完成')
    features = [_document_features(part) for part in parts]
    original_pages = pages
    page_numbers = list(range(1, len(parts) + 1)) if page_boundaries and pages == len(parts) else []
    source = None
    if page_numbers:
        source, retained = _source_pages(filename, parts, features)
        if retained and len(retained) != pages:
            parts = [parts[i] for i in retained]
            features = [features[i] for i in retained]
            signals = [signals[i] for i in retained]
            page_numbers = [i + 1 for i in retained]
            pages = len(parts)
            filename = ''
    # 避免将相邻页末尾和开头的文字拼成同一处“公民身份号码”。
    return _classify(filename, '\n'.join(parts), pages, reasons, page_numbers=page_numbers,
                     household_heads=sum(heads for _, heads in signals),
                     features=features, source=source, original_pages=original_pages,
                     missing_titles=_missing_transcript_titles(page_numbers, parts))


def _page_body_category(body, *, exclude=None, has_front=False, exam_file=False):
    if has_front and exclude != '身份证' and _identity_back(body):
        return '身份证'
    # 有明确的正文类型时，成绩单中的“奖学金”等词不会覆盖它。
    return next((kind for kind, _ in _match_categories('', body, exam_file=exam_file) if kind != exclude),
                _OTHER if _has_exam_level(body) else '获奖证书' if '奖' in body else None)


def classify_pages(name, page_rows):
    """按所选原页重新判断，保留原页码及单页内多处号码栏。"""
    features = [clean_page_features(row.get('certificate_features')) for row in page_rows]
    if not features or not all(features):
        raise ValueError('逐页识别信息不完整，请重新提取原文件')
    parts = [set(page['keywords']) for page in features]
    body = set().union(*parts)
    attachment = all(page.get('identity_attachment') for page in features)
    source = all(page.get('identity_source') for page in features)
    excluded = features[0].get('split_source_category') if attachment else None
    filename = compact(PureWindowsPath(name).stem)
    exam_file = _exam_file(filename, parts)
    if attachment or source:
        filename = ''
    reasons = []
    blank = sum(page.get('blank', False) for page in features)
    if blank and not attachment:
        reasons.append(f'{blank} 页未识别到正文，请核对空白页、扫描内容和计费数量')
    if any(page.get('image_error') for page in features):
        reasons.append('内嵌图片检测未完成')
    failed = sum(page.get('failed_images', 0) for page in features)
    if failed:
        reasons.append(f'{failed} 张内嵌图片 OCR 识别失败')

    # 同一份合并文件的标题可能只描述其中一页。有明确正文时，文件名只用于提示冲突。
    body_category = _page_body_category(body, exclude=excluded, exam_file=exam_file)
    mismatch = '身份证' in filename and _ID_NUMBER not in body
    if mismatch:
        filename = ''
    if body_category:
        conflicts = [hit for category, hit in _match_categories(filename, '', exam_file=exam_file or _has_exam_level(body))
                     if category != body_category]
        if conflicts:
            reasons.append('、'.join(conflicts) + '，与所选页正文不一致，优先按正文识别')
    if len(parts) > 1:
        fallback = _classify(filename, '', 1, [], exam_file=exam_file)['category']
        categories = dict.fromkeys(_page_body_category(part, exclude=excluded, has_front=_ID_NUMBER in body,
                                                       exam_file=exam_file)
                                   or fallback for part in parts)
        if len(categories) > 1:
            reasons.append('所选页包含不同文件类型（' + '、'.join(categories) + '），请核对是否分开拆页')
    numbers = [row.get('page', n) for n, row in enumerate(page_rows, 1)]
    return _classify('' if body_category else filename, body, len(parts), reasons,
                     page_numbers=numbers, attachment=attachment, mismatch=mismatch, exam_file=exam_file,
                     household_heads=sum(feature.get('household_head_count', 0) for feature in features),
                     features=features,
                     original_pages=features[0].get('original_pages') if source else None,
                     exclude=excluded, source=features[0].get('split_source_category') if source else None,
                     missing_titles=_missing_transcript_titles(numbers, parts))


_ID_NAME_MISMATCH = '文件名含“身份证”，但正文未识别到“公民身份号码”，已按正文分类，请核对原件'


def _identity_documents(pages, features, page_numbers, reasons):
    counts = [item.get('id_number_count', 0) for item in features]
    labels = sum(counts)
    supported = [item.get('id_supported_count', 0) for item in features]
    documents = sum(supported)
    unsupported = [i for i, hits in enumerate(counts) if hits > supported[i]]
    missing = [i for i, hits in enumerate(counts) if not hits]
    paired = pages == len(features) and bool(_paired_backs(features))

    def location_for(indices):
        if not page_numbers or not indices:
            return ''
        return '第 ' + '、'.join(str(page_numbers[i]) for i in indices) + ' 页'

    if pages and pages > labels and not paired:
        location = location_for(missing)
        if location:
            reasons.append(f'{location}未找到“公民身份号码”，可能未包含身份证个人信息面，请核对原件。')
        else:
            reasons.append(f'身份证共 {pages} 页，仅识别到 {labels} 处“公民身份号码”，无法可靠定位缺少该标记的页码，请核对原件。')
    elif not pages:
        reasons.append('未取得身份证页数，请核对是否缺页')
    if unsupported:
        detail = (f'这 {labels - documents} 处未计入，本组按 {documents} 份统计'
                  if documents else '本组暂按 1 份统计')
        reasons.append(f'{location_for(unsupported)}有 {labels - documents} 处“公民身份号码”未配上同页的“出生”或 18 位身份证号码，{detail}，请核对原件。')
    # 只在整份文件或最终选页组均无有效匹配时暂计一份，不能逐页累加保底份数。
    return max(1, documents)


def _title_documents(category, pages, features, reasons):
    key, titles = _TITLE_RULES[category]
    count = sum(feature.get(key, 0) for feature in features)
    if pages and count > 2 * pages:
        names = '和'.join(f'“{title}”' for title in titles)
        reasons.append(f'共 {pages} 页，正文中{names}共出现 {count} 次，'
                       '超过平均每页 2 份，请核对是否重复识别。')
    return max(1, count)


def household_certificate(pages, heads, *, documents=None):
    """计数先按本组原始命中数核实，最后再封顶，避免超页的证据丢失。"""
    reasons = []
    count = max(1, heads)
    if not pages:
        reasons.append('未取得户口簿页数，请核对页数和份数')
    else:
        if heads > pages:
            reasons.append(f'户口簿共 {pages} 页，在“{HOUSEHOLD_RELATION}”栏识别到 {heads} 个“户主”，'
                           f'超过页数，自动按 {pages} 份填写，请核对是否重复识别。')
        count = min(pages, count)
        if pages > 4 * count:
            reasons.append(f'户口簿共 {pages} 页，按 {count} 份统计，页数超过份数的 4 倍，请核对是否漏识别户主。')
        if documents and documents > pages and documents != heads:
            reasons.append(f'户口簿手填 {documents} 份，超过本组 {pages} 页，请核对份数。')
    result = dict(category='户口簿', documents=documents or count, review=bool(reasons))
    if reasons:
        result['review_reasons'] = reasons
    return result


def _classify(filename, body, pages, reasons, *, page_numbers=(), household_heads=0, attachment=False, mismatch=False, exam_file=False,
              missing_titles=(), features=(), exclude=None, source=None, original_pages=None):
    # 整份文件使用去空白的字符串，拆页使用固定关键词集合，共用同一套分类和份数规则。
    mismatch = mismatch or ('身份证' in filename and _ID_NUMBER not in body)
    matches = [(kind, hit) for kind, hit in _match_categories('' if mismatch else filename, body, exam_file=exam_file)
               if kind != exclude]
    if mismatch:
        # 只有明确的正文类型可以推翻身份证文件名，单个“奖”等提示词不算。
        if not matches:
            reasons.append('文件名含“身份证”，正文未识别到“公民身份号码”，暂按 1 份身份证统计，请核对原件。')
            return dict(category='身份证', review=True, documents=1, review_reasons=reasons)
        reasons.append(_ID_NAME_MISMATCH)
    if source:
        matches.sort(key=lambda match: match[0] != source)
    award_hint = next((key for key in ('奖', '赛', '优秀') if key in filename), None)
    if matches:
        category = matches[0][0]
        # 已明确认定的计次证件按份数阈值核实。多页成绩单逐页命中标题时，
        # “流水号”等伴随字眼也不应重新触发整份核实。保留独立的 OCR 等异常。
        all_transcripts = (category == '成绩单' and len(page_numbers) > 1 and not missing_titles)
        if len(matches) > 1 and category not in _TITLE_RULES and not all_transcripts:
            reasons.append('同时匹配' + '、'.join(f'{kind}（{hit}）' for kind, hit in matches))
    elif exam_file or _has_exam_level(filename) or _has_exam_level(body):
        category = _OTHER
    elif '成绩' in filename:
        category = '成绩单'
        reasons.append('文件名含“成绩”，文件名和正文均未找到“成绩单”或“成绩表”')
    elif '奖' in body or award_hint:
        category = '获奖证书'
        if '奖' not in body:
            reasons.append(f'文件名含“{award_hint}”，未找到“荣誉证书”或“聘书”')
    else:
        category = _OTHER
        if not attachment:
            reasons.append('未匹配到具体证件类型，请核对文件类型和份数')
    if category == '获奖证书' and '奖' in body:
        reasons.append('正文含“奖”，请核对是否为获奖证书')
    count = 1
    if category == '身份证':
        count = _identity_documents(pages, features, page_numbers, reasons)
    elif category in _TITLE_RULES:
        count = _title_documents(category, original_pages or pages, features, reasons)
    elif category == '户口簿':
        household = household_certificate(pages, household_heads)
        count = household['documents']
        reasons.extend(household.get('review_reasons', []))
    elif category != _OTHER:
        count = pages or 1
        if not pages:
            reasons.append('未取得页数，暂按 1 份')
        elif category == '成绩单' and pages > 1:
            if not page_numbers:
                reasons.append(f'成绩单共 {pages} 页，无法逐页确认“成绩单”或“成绩表”标题，请核对原件。')
            elif missing_titles:
                reasons.append(f'第 {"、".join(missing_titles)} 页未找到“成绩单”或“成绩表”，请核对原件。')
        elif pages > 1 and not attachment:
            reasons.append(f'{category}共 {pages} 页，按页计为 {count} 份')
    result = dict(category=category, review=bool(reasons), documents=count)
    if reasons:
        result['review_reasons'] = reasons
    return result


def word_page_nodes(root):
    """Word 正文与图片共用同一页码。相邻的显式分页和重排标记只切一次。"""
    page = 1
    content = False
    for node in root.iter('{*}t', '{*}p', '{*}br', '{*}cr', '{*}tab', '{*}lastRenderedPageBreak',
                          '{*}pageBreakBefore', '{*}blip', '{*}imagedata'):
        tag = node.tag.rsplit('}', 1)[-1]
        if tag == 'br' and 'page' in node.attrib.values():
            page += 1
            content = False
        elif tag in ('lastRenderedPageBreak', 'pageBreakBefore'):
            if content and not {'0', 'off', 'false'}.intersection(node.attrib.values()):
                page += 1
                content = False
        elif tag in ('blip', 'imagedata') or (tag == 't' and (node.text or '').strip()):
            content = True
        yield page, node


def word_pages(path):
    """Word 只按明确的分页标记切分。页数、分项合计还需与原统计比对。"""
    from zipfile import ZipFile
    from lxml import etree
    with ZipFile(path) as z:
        data = z.read('word/document.xml')
    if not any(key in data for key in (b'lastRenderedPageBreak', b'pageBreakBefore', b'"page"', b"'page'")):
        return []
    root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True))
    pages = [[]]
    for page, node in word_page_nodes(root):
        if page > len(pages):
            pages.append([])
        if node.tag.endswith('}t'):
            pages[-1].append(node.text or '')
        elif node.tag.endswith(('}p', '}br', '}tab', '}cr')):
            pages[-1].append('\n')
    return [''.join(page) for page in pages]
