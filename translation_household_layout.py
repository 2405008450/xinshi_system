"""按户口簿关系栏的位置计数。只返回次数，文字框仅在本页识别期间使用。"""
from math import isfinite

from payment_screenshot_table import lines
from translation_certificates import HOUSEHOLD_RELATION as _LABEL, compact, household_text_count


def _rect(box):
    # Paddle 的 xyxy 和 RapidOCR 的四顶点都可能是 numpy 数组。
    if len(box) != 4:
        raise ValueError('无有效位置')
    if hasattr(box[0], '__len__'):
        xs, ys = zip(*box, strict=True)
        box = min(xs), min(ys), max(xs), max(ys)
    x, y, r, b = map(float, box)
    if x >= r or y >= b or not all(map(isfinite, (x, y, r, b))):
        raise ValueError('无有效位置')
    return x, y, r, b


def _find(row, label):
    """同一行内允许标签分词。返回文字框范围及末框中紧随标签的内容。"""
    for i, (x, top, right, bottom, text) in enumerate(row):
        start = text.find(label) if label in text else text.find(label[0])
        if start < 0:
            continue
        phrase = text[start:]
        for j in range(i, len(row)):
            if j > i:
                left, _, end, _, more = row[j]
                if left - right > 2 * (bottom - top):
                    break
                phrase += more
                right = end
            if phrase.startswith(label):
                yield x, top, right, bottom, phrase[len(label):]
                break
            if not label.startswith(phrase):
                break


def _labels(rows):
    for i, row in enumerate(rows):
        full = list(_find(row, _LABEL))
        yield from full
        # 标签常印成上下两行，右侧值在两行中间，可能自己占一条文字行。
        for cut in range(2, len(_LABEL) - 1):
            for x, y, r, b, tail in _find(row, _LABEL[:cut]):
                if tail or any(left <= x < right for left, _, right, *_ in full):
                    continue
                for lower in rows[i + 1:i + 3]:
                    if lower[0][1] - y > 2 * (b - y):
                        break
                    for l2, y2, r2, b2, rest in _find(lower, _LABEL[cut:]):
                        if abs(x + r - l2 - r2) <= max(r - x, r2 - l2) and y2 > y:
                            yield min(x, l2), y, max(r, r2), b2, rest


def _head_count(label, words, starts):
    _, top, right, bottom, suffix = label
    if suffix and suffix != '户':
        return household_text_count(_LABEL + suffix)
    # 不按 PDF 写入或 OCR 输出顺序取值，也不能跳过非户主关系去取更远处的“户主”。
    value = suffix
    for x, y, r, b, text in words:
        if x < right or min(bottom, b) - max(top, y) < .45 * min(b - y, bottom - top):
            continue
        if (x, y) in starts:
            break
        # 首格允许留白，已开始的词只拼相邻字，避免把“户主 之子”算成户主。
        gap_limit = {'': 8, '户': 1, '户主': .4}[value]
        if x - right > gap_limit * (b - y):
            break
        value += text
        if not '户主'.startswith(value):
            return 0
        right = r
    return int(value == '户主')


def _count(words):
    words = sorted({(x, y, r, b, term) for x, y, r, b, text in words if (term := compact(text))})
    labels = set(_labels(lines(words)))
    if labels:
        starts = {(x, y) for x, y, *_ in labels}
        return sum(_head_count(label, words, starts) for label in labels)
    return None


def pdf_household_count(page):
    """无位置或找不到关系栏时返回 None，找到空栏或其他关系时返回 0。"""
    try:
        return _count((*_rect(w[:4]), w[4]) for w in page.get_text('words'))
    except (AttributeError, LookupError, OverflowError, TypeError, ValueError, RuntimeError):
        return None


def ocr_household_count(texts, boxes):
    try:
        return _count((*_rect(box), text) for text, box in zip(texts, boxes, strict=True))
    except (LookupError, OverflowError, TypeError, ValueError):
        return None
