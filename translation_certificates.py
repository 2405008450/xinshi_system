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
    ('身份证', ('身份证',), ('居民身份证', '公民身份号码')),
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
_PAGE_KEYWORDS = tuple(dict.fromkeys([
    *(word for _, _, words in _KEYWORDS for word in words),
    '结婚证', '离婚证', '奖', '身份证',
]))


def _title_counts(body):
    return {key: hits for key, titles in _TITLE_RULES.values()
            if (hits := sum(body.count(title) for title in titles))}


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
    data = {'keywords': [word for word in _PAGE_KEYWORDS if word in body]}
    if heads:
        data['household_head_count'] = heads
    if _ID_NUMBER in body:
        data['id_number_count'] = body.count(_ID_NUMBER)
    data.update(_title_counts(body))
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
    if any(word not in _PAGE_KEYWORDS for word in keywords):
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


def _match_categories(filename, body):
    for category, name_words, body_words in _KEYWORDS:
        for source, text, words in (('文件名', filename, name_words), ('正文', body, body_words)):
            keyword = next((word for word in words if word in text), None)
            if keyword:
                yield category, f'{source}含“{keyword}”'
                break


def _has_identity(body):
    return _ID_NUMBER in body or _ID_TITLE in body


def _missing_transcript_titles(page_numbers, parts):
    return [str(page) for page, text in zip(page_numbers, parts)
            if '成绩单' not in text and '成绩表' not in text]


def _source_pages(filename, parts, features):
    """整份识别和分组共用原单选择规则。返回页索引，交由调用方映射到原文件页码。"""
    if len(parts) < 2:
        return None, []
    identity = [i for i, part in enumerate(parts) if _has_identity(part)]
    if '身份证' in filename and not identity:
        # 文件名与全文不符的身份证走人工核实，不因其他证件触发拆分。
        return None, []
    # 有对应正文页时，以文件名标注的主类保留原单；文件名不明确则按原识别顺序选择。
    source = next((kind for kind, _ in _match_categories(filename, '')), None)
    if not source:
        source = next((kind for kind, _, words in _KEYWORDS
                       if any(word in part for part in parts for word in words)), None)
    if source in _TITLE_RULES:
        key, _ = _TITLE_RULES[source]
        counts = [feature.get(key, 0) for feature in features]
        if any(counts):
            retained = [i for i, count in enumerate(counts) if count]
            return source, retained if sum(counts) < len(parts) else []
    if source == '成绩单':
        titled = [i for i, part in enumerate(parts) if '成绩单' in part or '成绩表' in part]
        if titled:
            return source, titled
    return ('身份证', identity) if identity else (None, [])


def identity_groups(name, page_rows, *, mark=False):
    """证件页留在原单，其他页只按正文分组，顺序按每类首次出现的原页码。"""
    if len(page_rows) < 2:
        return []
    features = [clean_page_features(row.get('certificate_features')) for row in page_rows]
    if not all(features):
        return []
    parts = [feature['keywords'] for feature in features]
    source, retained = _source_pages(compact(PureWindowsPath(name).stem), parts, features)
    if not retained or len(retained) == len(parts):
        return []
    kept = set(retained)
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
        category = _page_body_category(parts[index], exclude=source) or _OTHER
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
    features = [_title_counts(part) for part in parts]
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
                     missing_titles=_missing_transcript_titles(page_numbers, parts),
                     counts=[part.count(_ID_NUMBER) for part in parts])


def _page_body_category(body, *, exclude=None):
    # 有明确的正文类型时，成绩单中的“奖学金”等词不会覆盖它。
    return next((kind for kind, _ in _match_categories('', body) if kind != exclude),
                '获奖证书' if '奖' in body else None)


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
    filename = '' if attachment or source else compact(PureWindowsPath(name).stem)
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
    body_category = _page_body_category(body, exclude=excluded)
    mismatch = '身份证' in filename and not _has_identity(body)
    if mismatch:
        filename = ''
    if body_category:
        conflicts = [hit for category, hit in _match_categories(filename, '') if category != body_category]
        if conflicts:
            reasons.append('、'.join(conflicts) + '，与所选页正文不一致，优先按正文识别')
    if len(parts) > 1:
        fallback = _classify(filename, '', 1, [])['category']
        categories = dict.fromkeys(_page_body_category(part, exclude=excluded) or fallback for part in parts)
        if len(categories) > 1:
            reasons.append('所选页包含不同文件类型（' + '、'.join(categories) + '），请核对是否分开拆页')
    counts = [feature.get('id_number_count', int(_ID_NUMBER in part))
              for feature, part in zip(features, parts)]
    numbers = [row.get('page', n) for n, row in enumerate(page_rows, 1)]
    return _classify('' if body_category else filename, body, len(parts), reasons,
                     page_numbers=numbers, counts=counts, attachment=attachment, mismatch=mismatch,
                     household_heads=sum(feature.get('household_head_count', 0) for feature in features),
                     features=features,
                     original_pages=features[0].get('original_pages') if source else None,
                     exclude=excluded, source=features[0].get('split_source_category') if source else None,
                     missing_titles=_missing_transcript_titles(numbers, parts))


_ID_NAME_MISMATCH = '文件名含“身份证”，但正文未识别到“居民身份证”或“公民身份号码”，已按正文分类，请核对原件'


def _identity_documents(pages, counts, page_numbers, reasons):
    count = sum(counts)
    missing = [str(page) for page, hits in zip(page_numbers, counts) if hits == 0]
    location = f'第 {"、".join(missing)} 页' if missing else ''
    if not count:
        reasons.append(f'{location}未找到“公民身份号码”，可能仅包含身份证的一面，暂按 1 份统计。请核对证件是否齐全。')
    elif pages and pages > count:
        if location:
            reasons.append(f'{location}未找到“公民身份号码”，可能未包含身份证个人信息面，请核对原件。')
        else:
            reasons.append(f'身份证共 {pages} 页，仅识别到 {count} 处“公民身份号码”，无法可靠定位缺少该标记的页码，请核对原件。')
    elif not pages:
        reasons.append('未取得身份证页数，请核对是否缺页')
    return max(1, count)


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


def _classify(filename, body, pages, reasons, *, page_numbers=(), counts=(), household_heads=0, attachment=False, mismatch=False,
              missing_titles=(), features=(), exclude=None, source=None, original_pages=None):
    # 整份文件使用去空白的字符串，拆页使用固定关键词集合，共用同一套分类和份数规则。
    if mismatch or ('身份证' in filename and not _has_identity(body)):
        mismatch = True
        reasons.append(_ID_NAME_MISMATCH)
        filename = ''
    matches = [(kind, hit) for kind, hit in _match_categories(filename, body) if kind != exclude]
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
    elif not attachment and '身份证' in body and not mismatch:
        category = '身份证'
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
        count = _identity_documents(pages, counts, page_numbers, reasons)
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
