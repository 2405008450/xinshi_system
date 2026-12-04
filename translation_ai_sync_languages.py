"""复用业务语种目录，将项目语言对解析为 AI 平台支持的语言代码。"""
import re
from language_catalog import LANGUAGE_VARIANTS, LANGUAGE_SEARCH_SHORTCUTS, LANGUAGE_ENGLISH_NAMES, normalize_language_search_text

# 与 AI 平台 language_pairs.py 的受控清单一致；不运行或依赖平台源码。
SUPPORTED_CODES = ('zh-CN zh-TW zh-HK zh-MO en-US en-GB ja-JP ko-KR fr-FR de-DE es-ES es-419 pt-BR pt-PT it-IT ru-RU pl-PL nl-NL sv-SE da-DK fi-FI no-NO tr-TR uk-UA cs-CZ sk-SK ro-RO hu-HU el-GR bg-BG hr-HR sr-RS sl-SI lt-LT lv-LV et-EE ar-SA he-IL fa-IR ur-PK hi-IN bn-BD id-ID ms-MY th-TH vi-VN fil-PH my-MM km-KH lo-LA sw-KE').split()
COMPATIBILITY = {'ar-MSA': 'ar-SA', 'nb-NO': 'no-NO', 'sr-Latn': 'sr-RS', 'sr-Cyrl': 'sr-RS', 'fr-CA': 'fr-FR'}
EXTRA_LABELS = {'zh-MO':'中文（繁体澳门）','no-NO':'挪威语','sr-RS':'塞尔维亚语','ar-SA':'阿拉伯语','hr-HR':'克罗地亚语','sl-SI':'斯洛文尼亚语','lt-LT':'立陶宛语','lv-LV':'拉脱维亚语','et-EE':'爱沙尼亚语','fil-PH':'菲律宾语','sw-KE':'斯瓦希里语'}
_LABELS = {COMPATIBILITY.get(item['code'], item['code']): item['label'] for item in reversed(LANGUAGE_VARIANTS) if COMPATIBILITY.get(item['code'], item['code']) in SUPPORTED_CODES}
_LABELS.update(EXTRA_LABELS)
_ALIASES = {normalize_language_search_text(code): code for code in SUPPORTED_CODES}
# 从后向前遍历，目录中优先的地区变体优先匹配通用简称。
for item in reversed(LANGUAGE_VARIANTS):
    code = COMPATIBILITY.get(item['code'], item['code'])
    if code in SUPPORTED_CODES:
        for alias in [item['code'], item['label'], *item.get('aliases', []), *LANGUAGE_SEARCH_SHORTCUTS.get(item['code'], []), LANGUAGE_ENGLISH_NAMES.get(item['code'], '')]:
            if alias:
                _ALIASES[normalize_language_search_text(alias)] = code
for code, label in EXTRA_LABELS.items():
    _ALIASES[normalize_language_search_text(label)] = code
for alias, code in {'简体':'zh-CN','繁体':'zh-TW','拉美西班牙语':'es-419','西班牙语':'es-ES','阿拉伯语':'ar-SA','zh-hans':'zh-CN','zh-hant':'zh-TW','es-latam':'es-419','es-mx':'es-419','en':'en-US','zh':'zh-CN','ja':'ja-JP','ko':'ko-KR','fr':'fr-FR','de':'de-DE','es':'es-ES','ar':'ar-SA'}.items():
    _ALIASES[normalize_language_search_text(alias)] = code


def supported_languages():
    return [{'code': code, 'label': _LABELS.get(code, code), 'name': _LABELS.get(code, code)} for code in SUPPORTED_CODES]


get_supported_languages = supported_languages


def resolve_language(value):
    return _ALIASES.get(normalize_language_search_text(value))


def parse_language_pair(value):
    original = str(value or '').strip()
    cleaned = re.sub(r'[(（]?\s*(校对|盖章)\s*[)）]?', '', original)
    cleaned = re.sub(r'\s*(?:--?>|=>|⇒|⟶|译成|翻译为|译为|译)\s*', '→', cleaned)
    sources, targets, unknown = [], [], []
    current_source = None
    for part in re.split(r'[；;，,、\n]+', cleaned):
        part = part.strip()
        if not part:
            continue
        if '→' in part:
            left, right = part.split('→', 1)
            current_source = resolve_language(left)
            if current_source and current_source not in sources:
                sources.append(current_source)
            elif not current_source:
                unknown.append(left.strip())
            pieces = re.split(r'[/／+]+', right)
        else:
            # 多目标的逗号后续项沿用前一源语种；单语种仅作为待确认建议。
            pieces = re.split(r'[/／+]+', part)
        for text in pieces:
            target = resolve_language(text)
            if target and target not in targets:
                targets.append(target)
            elif not target and text.strip():
                unknown.append(text.strip())
    warnings = []
    if unknown:
        warnings.append('部分语种无法匹配 AI 平台，请手动选择：' + '、'.join(dict.fromkeys(unknown)))
    if len(sources) > 1:
        warnings.append('包含多个源语种，请确认本次上传的源语种')
    source = sources[0] if len(sources) == 1 else None
    if not sources and len(targets) == 1:
        warnings.append('仅识别到单语种，请选择源语言和目标语言')
    return {'source_language': source, 'target_language': targets[0] if targets else None, 'target_languages': targets, 'unrecognized': list(dict.fromkeys(unknown)), 'warnings': warnings}
