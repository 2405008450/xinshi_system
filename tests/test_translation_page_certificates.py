"""凯琛拆页识别，只读写临时合成文件，统计接口不使用业务数据库。"""
import json

import pytest

from document_word_count_worker import count_file
from tests.test_document_word_counts import completed_count, count_client, single_source_result
from translation_certificates import Certificate, classify, classify_pages, clean_page_features, compact, identity_groups, page_features


def pages(*texts):
    return [dict(page=index, certificate_features=page_features(text)) for index, text in enumerate(texts, 1)]


@pytest.mark.parametrize('texts', [
    ['居 民 身份证', '公民 身份 号码'],
    ['公民身份号码', '公民身份号码'],
    ['公民身份号码'] * 3,
    ['成绩单'],
    ['毕业证 学位证'],
    ['毕业证书 学位证书'],
    ['毕业证书 学位证书', '学位证书'],
    ['毕业证书 学位证书', '学位证书 学位证书 学位证书'],
    ['结婚证 离婚证'],
    ['出生医学证明'],
    ['常住人口登记卡'] * 5,
    ['营业 执 照'],
    ['荣誉证书 一等奖'],
    ['聘　书'],
    ['一等奖学金'],
    ['银行流水'],
    ['发票'] * 2,
    ['实习证明'],
])
def test_page_group_reuses_certificate_counts_and_reasons(texts):
    assert classify_pages('附件.pdf', pages(*texts)) == classify('附件.pdf', texts, len(texts))


def test_page_selection_keeps_page_boundaries_and_honors_content_before_shared_name():
    items = pages('居民身份证', '成绩单', '公民身份号码', '学位证', '成', '绩单')
    pair = classify_pages('附件.pdf', [items[0], items[2]])
    assert pair['category'] == '身份证' and pair['documents'] == 1 and pair['review']
    assert '第 1 页' in pair['review_reasons'][0]
    assert classify_pages('附件.pdf', items[-2:])['category'] == '其余各类证明文件'
    result = classify_pages('成绩单.pdf', [items[3]])
    assert result['category'] == '毕业证/学位证' and result['review']
    assert '文件名含“成绩单”' in result['review_reasons'][0]
    assert classify_pages('毕业证学位证.pdf', [items[3]])['documents'] == 1
    mixed = classify_pages('附件.pdf', [items[1], items[3]])
    assert mixed['review'] and any('包含不同文件类型' in reason for reason in mixed['review_reasons'])
    assert classify_pages('证明.pdf', pages('户主姓名', '说明'))['review']
    assert classify_pages('成绩单.pdf', pages('student')) == dict(category='成绩单', review=False, documents=1)
    assert classify_pages('成绩单.pdf', pages(''))['review']
    award = classify_pages('成绩单.pdf', pages('一等奖'))
    assert award['category'] == '获奖证书' and award['review']
    assert any('文件名含“成绩单”' in reason for reason in award['review_reasons'])
    assert classify_pages('附件.pdf', pages('成绩单 奖学金'))['category'] == '成绩单'


@pytest.mark.parametrize('name,texts,category,count,review', [
    ('银行\uf9ca\u3000\u2f54.pdf', ['交易信息'], '银行流水', 1, False),
    ('成\t绩_单.pdf', ['材料'], '成绩单', 1, False),
    ('附件.pdf', ['\U0002f8b2\n绩\u200b单'], '成绩单', 1, False),
    ('附件.pdf', ['居 民\u2f9d份证', '公民\u2f9d份\u00a0号码'], '身份证', 1, True),
    ('附件.pdf', ['出　生 公民\u2f9d份\u200b号码'] * 2, '身份证', 2, False),
    ('附件.pdf', ['毕 业－证 书／ 学位·证 书'], '毕业证/学位证', 2, False),
    ('附件.pdf', ['成Ａ１２３绩单'], '其余各类证明文件', 1, True),
])
def test_normalize_filename_body_and_page_counts(name, texts, category, count, review):
    assert compact(' ＡＢ－Ｃ１２３\n　') == 'ABC123'
    for result in (classify(name, texts, len(texts)), classify_pages(name, pages(*texts))):
        assert (result['category'], result['documents'], result['review']) == (category, count, review)


def test_word_id_page_detection_uses_the_same_normalization(tmp_path):
    from docx import Document

    path = tmp_path / '附件.docx'
    doc = Document()
    doc.add_paragraph('出 生 公民\u2f9d份\u200b号码')
    doc.add_page_break()
    doc.add_paragraph('公民\u2f9d份\u200b号码 ' + '１' * 17 + 'Ｘ')
    doc.save(path)
    result = count_file(path, certificate_name=path.name)
    assert result['certificate']['category'] == '身份证' and result['documents'] == 2


def test_ocr_normalization_preserves_original_text_and_statistics(monkeypatch, tmp_path):
    import pymupdf
    from PIL import Image

    path = tmp_path / '材料.pdf'
    image = tmp_path / 'scan.png'
    Image.new('RGB', (20, 20), 'white').save(image)
    with pymupdf.open() as doc:
        doc.new_page().insert_image((0, 0, 20, 20), filename=str(image))
        doc.save(path)
    raw = '银行\uf9ca　－\u2f54　ＡＢＣ１２３'

    def extract(_path, *, keep_pages, certificate=False):
        assert keep_pages
        return dict(text=raw, page_texts=[raw], pages=1, ocr_used=True, ocr_engine='test',
                    ocr_pages=[1], review_required=True)

    monkeypatch.setattr('document_local_ocr.extract', extract)
    before = count_file(path)
    result = count_file(path, certificate_name=path.name)
    assert result['certificate']['category'] == result['page_counts'][0]['certificate']['category'] == '银行流水'
    assert result['ocr_text'] == raw
    for key in ('words', 'characters_no_spaces', 'characters_with_spaces'):
        assert result[key] == before[key]
    assert all(result['page_counts'][0][key] == value for key, value in before['page_counts'][0].items())


def test_anonymous_page_features_have_a_fixed_vocabulary():
    data = page_features('公 民 身份号码 123456789 机密姓名', image_error=True, failed_images=1)
    assert data == dict(keywords=['公民身份号码'], id_number_count=1, image_error=True, failed_images=1)
    assert clean_page_features(dict(data, id_number_count=True)) is None
    assert clean_page_features(dict(data, id_number_count=-1)) is None
    assert clean_page_features(dict(data, id_number_count=0)) is None
    assert clean_page_features(dict(keywords=[], id_number_count=1)) is None
    assert clean_page_features(dict(data, text='不允许保存原文')) == data
    assert clean_page_features({'keywords': ['不允许保存原文']}) is None
    assert clean_page_features({'keywords': [], 'failed_images': '错误详情'}) is None
    with pytest.raises(ValueError, match='重新提取'):
        classify_pages('附件.pdf', [{'page': 1}])


@pytest.mark.parametrize('text,category,review', [
    ('身份证', '其余各类证明文件', True),
    ('居民身份证', '其余各类证明文件', True),
    ('居民身份证 出生', '其余各类证明文件', True),
    ('居民身份证 ' + '1' * 18, '其余各类证明文件', True),
    ('公民身份号码', '身份证', True),
    ('居民身份证 公民身份号码', '身份证', True),
    ('出 生 公 民 身份 号码', '身份证', False),
    ('公民身份号码 ' + '1' * 18, '身份证', False),
    ('公民身份号码 ' + '１' * 17 + 'ｘ', '身份证', False),
    ('公民身份号码 ' + '1' * 17, '身份证', True),
    ('公民身份号码 ' + '1' * 19, '身份证', True),
    ('出生 公民身份号码 户主或与户主关系 户主', '户口簿', False),
])
def test_identity_requires_number_label_and_support_on_the_front(text, category, review):
    result = classify('材料.pdf', [text], 1)
    assert result == classify_pages('材料.pdf', pages(text))
    assert result['category'] == category and result['review'] is review and result['documents'] == 1


def test_identity_support_is_anonymous_and_old_features_cannot_bypass_review():
    number = '1' * 17 + 'X'
    data = page_features('出生 公民身份号码 ' + number)
    assert data == dict(keywords=['公民身份号码'], id_number_count=1, id_supported_count=1)
    assert clean_page_features(data) == data
    for bad in (True, -1, 2, number):
        assert clean_page_features(dict(data, id_supported_count=bad)) is None
    legacy = dict(page=2, certificate_features=dict(keywords=['居民身份证', '身份证']))
    assert classify_pages('材料.pdf', [legacy])['category'] == '其余各类证明文件'
    mixed = pages('出生 公民身份号码 ' + number, '公民身份号码')
    result = classify_pages('材料.pdf', mixed)
    assert result['documents'] == 1 and '第 2 页' in result['review_reasons'][0]
    assert number not in str((mixed, result))
    partial = classify('材料.pdf', ['出生 公民身份号码 ' + number + ' 公民身份号码'], 1)
    assert partial['documents'] == 1 and partial['review']


@pytest.mark.parametrize('texts,documents,review', [
    (['出生 公民身份号码 公民身份号码 ' + '1' * 18], 2, False),
    (['公民身份号码 ' + '1' * 17 + 'X 出生 公民身份号码'], 2, False),
    (['出生 公民身份号码 ' + '1' * 18 + ' 公民身份号码'], 1, True),
    (['公民身份号码 出生 公民身份号码 ' + '1' * 18], 1, True),
    (['出生 公民身份号码 出生 公民身份号码 公民身份号码'], 2, True),
    (['公民身份号码', '公民身份号码', '公民身份号码'], 1, True),
    (['出生 公民身份号码', '公民身份号码', '公民身份号码 ' + '1' * 18], 2, True),
    (['出生 公民身份号码 ' + '1' * 18, '公民身份号码 公民身份号码'], 1, True),
])
def test_identity_charges_only_supported_labels_once_per_group(texts, documents, review):
    result = classify('材料.pdf', texts, len(texts))
    assert result == classify_pages('材料.pdf', pages(*texts))
    assert result['documents'] == documents and result['review'] is review
    if review:
        reason = ' '.join(result['review_reasons'])
        assert '暂按 1 份' in reason if texts == ['公民身份号码'] * 3 else '未计入' in reason


@pytest.mark.parametrize('front', ['出生 公民身份号码', '公民身份号码 ' + '1' * 17 + 'X'])
@pytest.mark.parametrize('back_first', [False, True])
def test_paired_identity_has_one_fee_and_does_not_use_another_documents_birth(front, back_first):
    texts = [front, '居民身份证']
    if back_first:
        texts.reverse()
    expected = dict(category='身份证', documents=1, review=False)
    assert classify('材料.pdf', texts, 2) == classify_pages('材料.pdf', pages(*texts)) == expected
    assert not identity_groups('材料.pdf', pages(*texts))
    assert classify('材料.pdf', texts, 2, uncertain=True)['review']
    assert classify('材料.pdf', [*texts, '居民身份证'], 3)['review']
    mixed = pages('成绩单', *texts)
    assert identity_groups('成绩单.pdf', mixed, mark=True) == [[2, 3]]
    assert classify_pages('成绩单.pdf', mixed[1:]) == expected
    assert classify('附件.pdf', ['公民身份号码', '出生医学证明'], 2)['review']


def test_identity_back_display_follows_only_its_current_group():
    from document_word_count_worker import _add_page_certificates
    from translation_certificates import paired_identity_back_pages

    texts = ['居民身份证', '成绩单', '出生 公民身份号码']
    result = dict(page_counts=pages(*texts))
    _add_page_certificates(result, '附件.pdf', texts)
    rows = result['page_counts']
    assert [row['page'] for row in rows if row.get('paired_identity_back')] == [1]
    assert classify_pages('附件.pdf', [rows[0]])['category'] == '其余各类证明文件'
    assert paired_identity_back_pages(rows, {1: '子单', 2: '成绩单'}) == set()
    assert paired_identity_back_pages(rows, {1: '子单', 3: '子单'}) == {1}
    rows[0]['certificate_features']['image_error'] = True
    assert paired_identity_back_pages(rows, {1: '子单', 3: '子单'}) == set()


def test_identity_unsupported_labels_use_one_fallback_and_original_page_numbers():
    rows = pages('成绩单', '居民身份证', '公民 身份号码 1234、公民身 份－号码 5678', '居民 身份证')
    result = classify_pages('身份证.pdf', rows[1:])
    assert result['category'] == '身份证' and result['documents'] == 1
    assert result['review'] and '第 2、4 页' in result['review_reasons'][0]
    assert '第 3 页' in classify_pages('身份证.pdf', rows[1:3])['review_reasons'][0]
    assert '1234' not in str(rows) and '5678' not in str(rows)
    assert '暂按 1 份' in classify_pages('身份证.pdf', [rows[1]])['review_reasons'][0]
    legacy = dict(page=2, certificate_features=dict(keywords=['公民身份号码']))
    legacy_result = classify_pages('身份证.pdf', [legacy])
    assert legacy_result['documents'] == 1 and legacy_result['review']
    # 客户端凭据可用于定位文件，不能写入订单或核实记录。
    certificate = Certificate(category='身份证', identity_split=dict(job_id='mine', file_index=1, groups=[[2]]))
    assert certificate.identity_split.file_index == 1
    assert certificate.model_dump() == dict(category='身份证', review=False)


@pytest.mark.parametrize('texts', [['附件'], [''], ['姓名 性别', '签发机关 有效期限'], ['奖学金']])
def test_identity_filename_fallback_counts_once_and_keeps_review(texts):
    name = '张三身 份证.pdf'
    rows = pages(*texts)
    assert not identity_groups(name, rows)
    for result in (classify(name, texts, len(texts)), classify_pages(name, rows)):
        assert result['category'] == '身份证' and result['documents'] == 1 and result['review']
        assert any('文件名含“身份证”' in reason and '暂按 1 份' in reason for reason in result['review_reasons'])
        assert not any('已按正文分类' in reason for reason in result['review_reasons'])


def test_identity_filename_only_never_overrides_explicit_document_type():
    for text, category in [('常住人口登记卡', '户口簿'), ('毕业证', '毕业证/学位证'), ('银行流水', '银行流水'),
                           ('荣誉证书', '获奖证书')]:
        rows = pages(text)
        assert not identity_groups('身 份证.pdf', rows)
        result = classify_pages('身 份证.pdf', rows)
        assert result['category'] == category and result['review']
        assert '文件名含“身份证”' in result['review_reasons'][0]
        assert result == classify('身 份证.pdf', [text], 1)


@pytest.mark.parametrize('category,title,field', [
    ('毕业证/学位证', '毕 业证书', 'diploma_count'),
    ('营业执照', '营 业－执 照', 'license_count'),
    ('结婚证/离婚证', '离 婚证', 'marriage_count'),
    ('出生证', '出 生证明', 'birth_count'),
    ('出生证', '出生医学证明', 'birth_count'),
    ('发票', '发 票', 'invoice_count'),
])
def test_title_occurrences_across_pages_and_groups(category, title, field):
    from document_word_count_worker import _add_page_certificates
    name = title + '.pdf'
    for times, review in [(4, False), (5, True)]:
        texts = [title * 2, title * (times - 2)]
        rows = pages(*texts)
        full = classify(name, texts, 2)
        assert full['category'] == category and full['documents'] == times and full['review'] is review
        assert full == classify_pages(name, rows)
        assert rows[0]['certificate_features'][field] == 2
        assert not identity_groups(name, rows)
    texts = [title * 3, '聘书', '银行流水', '聘书', '不匹配']
    source = dict(page_counts=pages(*texts))
    _add_page_certificates(source, name, texts)
    assert source['identity_groups'] == [[2, 4], [3], [5]]
    assert classify_pages(name, source['page_counts'][:1]) == classify(name, texts, 5) == dict(
        category=category, documents=3, review=False)
    assert not identity_groups(name, pages(title * 2, '银行流水'))


def test_household_heads_only_in_relationship_cell_and_same_page():
    from translation_certificates import household_text_count
    label = '户主或与户主关系'
    head = '常住人口登记卡 公民身份号码 户 主 或 与 户 主 关 系：户　主'
    assert household_text_count(head) == 1
    assert household_text_count(label + '户主姓名') == 0
    assert household_text_count(label + '户主之子') == 0
    assert household_text_count(label + '户主 性别 男') == 1
    assert household_text_count(label + '\f户主') == 0
    assert household_text_count(label + label + '户主') == 1
    feature = page_features(head)
    assert feature['household_head_count'] == 1 and 'id_number_count' not in feature
    for invalid in (True, -1, 0.5, '3', 100000000):
        assert clean_page_features(dict(feature, household_head_count=invalid)) is None
    for texts, count, warning in [
        ([label, '户主姓名', label + '子', label + '妻'], 1, ''),
        ([head] * 2 + [label + '子'] * 6, 2, ''),
        ([head] * 2 + [label + '子'] * 7, 2, '4 倍'),
        ([head * 2], 1, '超过页数'),
        ([head * 3, label + '子'], 2, '超过页数'),
        ([head * 2, label + '子'], 2, ''),
        ([label + '子'] * 5, 1, '4 倍'),
    ]:
        result = classify('户口簿.pdf', texts, len(texts))
        assert result == classify_pages('户口簿.pdf', pages(*texts))
        assert result['category'] == '户口簿' and result['documents'] == count
        assert result['review'] is bool(warning)
        if warning:
            assert warning in result['review_reasons'][0]
    assert identity_groups('身份证.pdf', pages('公民身份号码', head, head)) == [[2, 3]]


def test_diploma_short_and_full_titles_count_once_each_in_body_only():
    name = '毕业证书与学位证书.pdf'
    text = '学 位证 书 123 毕业证书 456 毕业证'
    feature = page_features(text)
    assert feature['diploma_count'] == 3 and '123' not in str(feature)
    assert clean_page_features(dict(feature, raw_text=text)) == feature
    for invalid in [True, -1, '1', 1.5, 100000000]:
        assert clean_page_features(dict(feature, diploma_count=invalid)) is None
    assert clean_page_features(dict(keywords=['成绩单'], diploma_count=1)) is None
    assert classify_pages(name, pages('毕业证书 学位证书', '毕业证')) == dict(
        category='毕业证/学位证', documents=3, review=False)
    assert classify(name, [text], 1) == classify_pages(name, pages(text))
    item = classify_pages(name, pages(text))
    assert item['review'] and item['documents'] == 3
    assert '3 次' in item['review_reasons'][0] and '2 份' in item['review_reasons'][0]
    old = dict(page=1, certificate_features=dict(keywords=['毕业证']))
    assert classify_pages(name, [old])['documents'] == 1
    old['certificate_features']['keywords'].append('学位证')
    assert classify_pages(name, [old])['documents'] == 2


def test_diploma_separates_attachment_pages_by_content_and_preserves_original_order():
    from document_word_count_worker import _add_page_certificates
    name = '本科毕业证书.pdf'
    texts = ['成绩表', '毕业证书', '发票', '成绩单', '学位证书 学位证', '复印说明', '其他材料']
    source = dict(page_counts=pages(*texts))
    _add_page_certificates(source, name, texts)
    items = source['page_counts']
    assert source['identity_groups'] == [[1, 4], [3], [6, 7]]
    assert identity_groups(name, items) == source['identity_groups']
    original = classify(name, texts, len(texts))
    assert original == dict(category='毕业证/学位证', documents=3, review=False)
    assert classify_pages(name, [items[1], items[4]]) == original
    for numbers, expected in zip(source['identity_groups'], ['成绩单', '发票', '其余各类证明文件']):
        group = classify_pages(name, [items[n-1] for n in numbers])
        assert group['category'] == expected and not group['review']
    assert not identity_groups('毕业证.pdf', pages('毕业证书 学位证书', '发票'))
    assert identity_groups('发票.pdf', pages('毕业证书', '发票')) == [[1]]


def test_mixed_diploma_worker_result_matches_its_saved_features(tmp_path):
    import pymupdf
    path = tmp_path / '学位证书.pdf'
    with pymupdf.open() as pdf:
        for text in ['学位证书', '毕业证书', '不属于学历证明', '发票']:
            pdf.new_page().insert_text((20, 40), text, fontname='china-s')
        pdf.save(path)
    file = count_file(path, certificate_name=path.name)
    assert file['identity_groups'] == [[3], [4]]
    assert file['certificate'] == classify_pages(path.name, file['page_counts'][:2])
    assert file['certificate'] == dict(category='毕业证/学位证', documents=2, review=False)
    assert file['documents'] == 2 and file['pages'] == 4
    assert file['words'] == sum(row['words'] for row in file['page_counts'])


def test_name_selects_source_for_transcript_diploma_and_preserves_id_priority():
    from document_word_count_worker import _add_page_certificates
    original = ['成绩单', '学位证书 毕业证书 学位证书', '成绩表', '专家聘书', '简历']
    for name, texts, source, groups, count in (
        ('本科毕业证.pdf', original, '毕业证/学位证', [[1, 3], [4], [5]], 3),
        ('成绩表.pdf', original, '成绩单', [[2], [4], [5]], 2),
        ('附件.pdf', [*original, '出生 公民身份号码'], '身份证', [[1, 3], [2], [4], [5]], 1),
        ('本科毕业证.pdf', [*original, '公民身份号码'], '毕业证/学位证', [[1, 3], [4], [5], [6]], 3),
        ('成绩表.pdf', [*original, '公民身份号码'], '成绩单', [[2], [4], [5], [6]], 2),
    ):
        result = dict(page_counts=pages(*texts))
        _add_page_certificates(result, name, texts)
        assert result['identity_groups'] == groups
        rows = result['page_counts']
        retained = [row for row in rows if row['certificate_features'].get('identity_source')]
        current = classify_pages(name, retained)
        assert current == classify(name, texts, len(texts))
        assert current == dict(category=source, documents=count, review=False)
        assert rows[3]['certificate'] == dict(category='获奖证书', documents=1, review=False)
        assert rows[4]['certificate'] == dict(category='其余各类证明文件', documents=1, review=False)
        assert rows[1]['certificate']['documents'] == 3


def test_unknown_identity_attachments_skip_generic_notes_only():
    from document_word_count_worker import _add_page_certificates
    source = dict(page_counts=[dict(page=n) for n in range(1, 6)],
                  embedded_images=dict(items=[dict(status='failed', page=4)]))
    _add_page_certificates(source, '身份证.pdf', ['公民身份号码', '   ', '其他材料', '', '获奖'])
    assert source['identity_groups'] == [[2, 3, 4], [5]]
    _, empty, unknown, failed, award = [item['certificate'] for item in source['page_counts']]
    assert empty == unknown == dict(category='其余各类证明文件', documents=1, review=False)
    assert failed['review_reasons'] == ['1 张内嵌图片 OCR 识别失败']
    assert award['review_reasons'] == ['正文含“奖”，请核对是否为获奖证书']


def test_identity_upload_shared_cache_and_forced_recount(count_client, tmp_path):
    import pymupdf
    path = tmp_path / '身份证.pdf'
    with pymupdf.open() as pdf:
        for text in ('出生 公民身份号码 1234，出生 公民身 份号码 5678', '成绩表', '成 绩 单', '证明材料'):
            pdf.new_page().insert_text((20, 40), text, fontname='china-s')
        pdf.save(path)
    upload = count_client.post('/document-word-count/upload', files={'files': (path.name, path.read_bytes())},
                               data={'certificate': 'true'})
    jobs = [(upload.json()['job_id'], completed_count(count_client, upload))]
    for refresh in (False, False, True):
        response = count_client.post('/document-word-count/single-path',
                                     json={'path': path.name, 'certificate': True, 'refresh': refresh})
        jobs.append((response.json()['job_id'], completed_count(count_client, response)))
    for job_id, job in jobs:
        file = job['files'][0]
        assert file['certificate']['category'] == '身份证' and not file['certificate']['review']
        assert job['documents'] == file['documents'] == file['page_counts'][0]['certificate']['documents'] == 2
        assert file['page_counts'] == jobs[0][1]['files'][0]['page_counts']
        assert file['identity_groups'] == [[2, 3], [4]]
        reference = file['certificate']['identity_split']
        assert reference['job_id'] == job_id and reference['file_index'] == 0
        assert reference['groups'] == [dict(pages=[2, 3], category='成绩单'), dict(pages=[4], category='其余各类证明文件')]
        assert '1234' not in str(file['page_counts'])
    assert len({job_id for job_id, _ in jobs}) == len(jobs)


def test_pdf_whole_page_ocr_counts_labels_and_keeps_actual_missing_pages(tmp_path, monkeypatch):
    import pymupdf
    from PIL import Image
    image = tmp_path / 'scan.png'
    Image.new('RGB', (40, 40), 'white').save(image)
    path = tmp_path / '附件.pdf'
    with pymupdf.open() as pdf:
        for _ in range(4):
            page = pdf.new_page()
            page.insert_image(page.rect, filename=str(image))
        pdf.save(path)
    texts = ['居 民身份证', '成 绩 表', '公 民 身 份号码\n公民身份号码', '居民身份证']

    def extract(_path, *, keep_pages, certificate=False):
        assert keep_pages
        return dict(text='\n\n'.join(texts), page_texts=texts, pages=4, ocr_used=True, ocr_engine='test',
                    ocr_pages=[1, 2, 3, 4], review_required=True)

    monkeypatch.setattr('document_local_ocr.extract', extract)
    result = count_file(path, certificate_name=path.name)
    assert result['identity_groups'] == [[2]]
    assert result['documents'] == 1 and result['review_required']
    assert '第 1、4 页' in result['certificate']['review_reasons'][0]
    assert result['certificate'] == classify_pages(path.name, [result['page_counts'][i] for i in (0, 2, 3)])
    assert result['page_counts'][1]['certificate'] == dict(category='成绩单', documents=1, review=False)


@pytest.mark.parametrize('suffix', ['.pdf', '.docx', '.pptx', '.tiff'])
def test_mixed_identity_file_uses_only_id_pages_and_groups_attachments(tmp_path, monkeypatch, suffix):
    texts = ['成绩单', '出生 公民身份号码 出生 公民身份号码', '学位证书', '成 绩 表', '申请材料', '毕业证书', '其他材料']
    name = '身份证与成绩单' + suffix
    path = tmp_path / name
    if suffix == '.pdf':
        import pymupdf
        with pymupdf.open() as pdf:
            for text in texts:
                pdf.new_page().insert_text((20, 40), text, fontname='china-s')
            pdf.save(path)
    elif suffix == '.docx':
        from docx import Document
        doc = Document()
        for index, text in enumerate(texts):
            if index:
                doc.add_page_break()
            doc.add_paragraph(text)
        doc.save(path)
    elif suffix == '.pptx':
        from pptx import Presentation
        doc = Presentation()
        for text in texts:
            slide = doc.slides.add_slide(doc.slide_layouts[6])
            slide.shapes.add_textbox(0, 0, 100, 100).text = text
        doc.save(path)
    else:
        from PIL import Image
        images = [Image.new('RGB', (10, 10), (index, 0, 0)) for index in range(len(texts))]
        images[0].save(path, save_all=True, append_images=images[1:])
        monkeypatch.setattr('document_local_ocr.recognize_image', lambda image, **kw: (texts[image.getpixel((0, 0))[0]], []))
    result = count_file(path, certificate_name=name)
    assert result['certificate'] == dict(category='身份证', documents=2, review=False)
    rows = result['page_counts']
    assert result['identity_groups'] == identity_groups(name, rows) == [[1, 4], [3, 6], [5, 7]]
    for item in rows:
        assert classify_pages(name, [item]) == item['certificate']
    for group, category, count in zip(result['identity_groups'], ['成绩单', '毕业证/学位证', '其余各类证明文件'], [2, 2, 1]):
        classified = classify_pages(name, [rows[n-1] for n in group])
        assert classified == dict(category=category, documents=count, review=False)
    assert classify_pages(name, [rows[1]]) == result['certificate']
    assert result['pages'] == len(rows) == len(texts)
    for key in ('words', 'characters_no_spaces', 'cjk_chars_korean_words', 'foreign_words'):
        assert sum(row[key] for row in rows) == result[key]
    plain = count_file(path)
    assert 'identity_groups' not in plain and 'certificate' not in plain
    assert plain['words'] == result['words'] and plain['characters_no_spaces'] == result['characters_no_spaces']
    if suffix in ('.docx', '.tiff'):
        assert 'page_counts' not in plain


def test_mixed_word_images_follow_explicit_pages(tmp_path, monkeypatch):
    from docx import Document
    from PIL import Image
    path = tmp_path / '身份证.docx'
    doc = Document()
    for index in range(2):
        if index:
            doc.add_page_break()
        image = tmp_path / f'{index}.png'
        Image.new('RGB', (40 + index, 20), 'white').save(image)
        doc.add_picture(str(image))
    doc.save(path)
    monkeypatch.setattr('document_local_ocr.recognize_image',
                        lambda image, **kw: ('公民身份号码' if image.width == 40 else '成绩表', []))
    result = count_file(path, certificate_name=path.name)
    assert result['identity_groups'] == [[2]]
    assert [item['certificate']['category'] for item in result['page_counts']] == ['身份证', '成绩单']
    assert result['words'] == sum(row['words'] for row in result['page_counts'])


def test_duplicate_id_text_in_pdf_image_layer_is_counted_once(tmp_path, monkeypatch):
    from PIL import Image
    import pymupdf
    path = tmp_path / '身份证.pdf'
    image = tmp_path / 'scan.png'
    Image.new('RGB', (200, 100), 'white').save(image)
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_image((20, 20, 220, 120), filename=str(image))
        page.insert_text((50, 60), '公民身份号码', fontname='china-s')
        pdf.save(path)
    monkeypatch.setattr('document_local_ocr.recognize_image', lambda image, **kw: ('公 民 身份号码', []))
    for mode in ('include', 'ocr'):
        result = count_file(path, certificate_name=path.name, image_mode=mode)
        assert result['documents'] == result['page_counts'][0]['certificate']['documents'] == 1


def test_each_transcript_page_must_have_its_own_heading(tmp_path):
    from docx import Document
    path = tmp_path / '大学成绩表.docx'
    doc = Document()
    doc.add_paragraph('成 绩 单')
    doc.add_page_break()
    doc.add_paragraph('成　绩 表')
    doc.save(path)
    result = count_file(path, certificate_name=path.name)
    assert result['certificate'] == dict(category='成绩单', documents=2, review=False)
    doc.add_page_break()
    doc.add_paragraph('说明')
    doc.save(path)
    result = count_file(path, certificate_name=path.name)
    assert result['certificate'] == dict(category='成绩单', documents=2, review=False)
    assert result['identity_groups'] == [[3]]
    assert result['page_counts'][2]['certificate'] == dict(category='其余各类证明文件', documents=1, review=False)
    chosen = [result['page_counts'][n] for n in (0, 2)]
    assert '第 3 页未找到' in classify_pages(path.name, chosen)['review_reasons'][0]
    assert classify('成绩表.pdf', ['成绩表', '成绩单'], 2, uncertain=True)['review_reasons'] == ['内嵌图片检测或识别未完成']
    assert classify('成绩表.docx', ['成绩表', '成绩单'], 2, page_boundaries=False)['review']


@pytest.mark.parametrize('name,texts,category', [
    ('英语四级成绩单.pdf', ['学生成绩表'], '其余各类证明文件'),
    ('英语六级成绩报告单.pdf', ['材料'], '其余各类证明文件'),
    ('英语 四·级.pdf', ['成绩单'], '其余各类证明文件'),
    ('大学成绩表.pdf', ['英语六 级考试'], '其余各类证明文件'),
    ('附件.pdf', ['大学英语四级成绩表'], '其余各类证明文件'),
    ('成绩单.pdf', ['英语六级', '考试成绩单'], '其余各类证明文件'),
    ('六级成绩单.pdf', ['成绩表', '成绩单'], '其余各类证明文件'),
    (r'D:\四级\学生成绩单.pdf', ['大学成绩单'], '成绩单'),
    ('附件.pdf', ['英语六级 荣誉证书'], '获奖证书'),
    ('附件.pdf', ['大学英语四级 学位证书'], '毕业证/学位证'),
])
def test_exam_transcript_exception_applies_to_filename_text_and_page_features(name, texts, category):
    rows = pages(*texts)
    assert identity_groups(name, rows) == []
    assert classify(name, texts, len(texts)) == classify_pages(name, rows) == dict(
        category=category, documents=1, review=False)
    assert classify(name, texts, len(texts), uncertain=True)['review']


def test_exam_transcript_as_attachment_keeps_other_document_types():
    from document_word_count_worker import _add_page_certificates
    name = '英语六级成绩单.pdf'
    texts = ['成绩单', '毕业证']
    result = dict(page_counts=pages(*texts))
    _add_page_certificates(result, name, texts)
    assert result['identity_groups'] == [[1]]
    exam, diploma = result['page_counts']
    assert classify_pages(name, [exam]) == dict(category='其余各类证明文件', documents=1, review=False)
    assert classify(name, texts, 2) == classify_pages(name, [diploma]) == dict(
        category='毕业证/学位证', documents=1, review=False)


def test_pdf_page_rules_upload_local_path_and_cache(count_client, tmp_path):
    import pymupdf

    path = tmp_path / '成绩单.pdf'
    with pymupdf.open() as document:
        for text in ('成绩单', '学位证 编号 678912345', '银行流水', ''):
            document.new_page().insert_text((20, 40), text, fontname='china-s')
        document.save(path)
    expected = ['成绩单', '毕业证/学位证', '银行流水', '其余各类证明文件']
    form = count_client.post('/document-word-count/upload', files={'files': (path.name, path.read_bytes())},
                             data={'certificate': 'true'})
    uploaded = completed_count(count_client, form)['files'][0]
    for row in (uploaded, *(single_source_result(count_client, {'path': path.name, 'certificate': True},
                                                 path.name) for _ in range(2))):
        assert row['certificate']['category'] == '成绩单' and row['documents'] == 1
        assert row['identity_groups'] == [[2], [3], [4]]
        rows = row['page_counts']
        assert [item['certificate']['category'] for item in rows] == expected
        assert not any(item['certificate']['review'] for item in rows)
        assert all(item['certificate'] == classify_pages(path.name, [item]) for item in rows)
        assert '_texts' not in row and '678912345' not in json.dumps(rows, ensure_ascii=False)
    plain = single_source_result(count_client, {'path': path.name}, path.name)
    assert all('certificate' not in row and 'certificate_features' not in row for row in plain['page_counts'])


def test_presentation_page_rules_include_only_selected_notes(tmp_path):
    from pptx import Presentation

    path = tmp_path / '合并材料.pptx'
    slides = Presentation()
    first, second = [slides.slides.add_slide(slides.slide_layouts[6]) for _ in range(2)]
    first.shapes.add_textbox(0, 0, 100, 100).text = '户主姓名'
    second.notes_slide.notes_text_frame.text = '荣誉证书'
    slides.save(path)
    regular = count_file(path, certificate_name=path.name)
    assert regular['page_counts'][0]['certificate']['category'] == '户口簿'
    assert regular['page_counts'][1]['certificate_features']['blank']
    with_notes = count_file(path, certificate_name=path.name, include_extra=True)
    assert with_notes['page_counts'][1]['certificate']['category'] == '获奖证书'
    assert 'page_counts' not in count_file(path, certificate_name=path.name, extraction_mode='pages_only')


def test_embedded_ocr_failure_only_marks_affected_page(tmp_path, monkeypatch):
    import pymupdf

    path = tmp_path / '附件.pdf'
    with pymupdf.open() as document:
        for _ in range(2):
            document.new_page().insert_text((20, 40), '成绩单', fontname='china-s')
        document.save(path)

    def inspect(_path, result, *_):
        result['embedded_images'] = dict(items=[dict(page=2, status='failed')])
        return True

    monkeypatch.setattr('document_embedded_images.inspect_images', inspect)
    first, second = count_file(path, certificate_name=path.name)['page_counts']
    assert not first['certificate']['review']
    assert second['certificate']['review_reasons'] == ['1 张内嵌图片 OCR 识别失败']
