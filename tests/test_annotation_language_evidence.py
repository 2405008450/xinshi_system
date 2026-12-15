from types import SimpleNamespace
import pytest
from annotation_transcription_report_service import get_report_dataset
from annotation_language_evidence import lookup_evidence, project_evidence_fields


def language(label,code=None,aliases=()):
    return SimpleNamespace(label=label,code=code,aliases=[SimpleNamespace(alias=value,is_active=True) for value in aliases])


def test_hebrew_matches_original_chart_and_missing_is_not_zero():
    source=next(row for row in get_report_dataset().summary['languages'] if row['language_code']=='he_il')
    value=lookup_evidence(language('希腊语',code='he-IL'))
    assert value['language_code']=='he_il'
    assert value['public']['cer']==source['public_best_cer']
    if source['public_best_cer'] is not None:
        assert value['public']['agreement']==1-source['public_best_cer']
    assert value['human']['cer']==source['human_independent']['cer']
    assert value['human']['samples']==source['human_independent']['n']
    assert lookup_evidence(language('不存在的语种'))['matched'] is False


def test_variants_are_not_combined_and_aliases_match():
    assert lookup_evidence(language('法语（加拿大）',code='fr-CA'))['matched'] is False
    assert lookup_evidence(language('葡语',code='pt-BR'))['language_code']=='pt_br'
    assert lookup_evidence(language('葡语',code='pt-PT'))['language_code']=='pt_pt'
    arabic=lookup_evidence(language('阿拉伯语'))
    assert arabic['matched'] is True
    assert len(arabic['matches'])>1
    assert all('阿拉伯语' in row['language'] for row in arabic['matches'])
    assert lookup_evidence(language('自定义希伯来语',aliases=['希伯来语']))['language_code']=='he_il'


def test_human_revision_is_not_used_as_independent_transcription():
    value=lookup_evidence(language('阿塞拜疆语',code='az-AZ'))
    assert value['human']['agreement'] is None
    assert value['human']['samples']==0


def test_creation_text_keeps_reserves_models_and_null_values(monkeypatch):
    import talent_overview_service
    monkeypatch.setattr(talent_overview_service,'lookup_language_reserves',lambda db,ids:[dict(language_id='x',requested_label='希伯来语',matched=True,total=76,transcription_evaluation=dict(report_date='2026-11-13',public=dict(agreement=.95,model='sample-model',samples=30),human=dict(agreement=None)))])
    fields=dict(project_evidence_fields(None,SimpleNamespace(language_items=[SimpleNamespace(source_language_id='x',target_language_id=None)])))
    assert '76' in fields['语种人才储备与转写评估']
    assert '95.00%' in fields['语种人才储备与转写评估']
    assert 'sample-model' in fields['语种人才储备与转写评估']
    assert '人工听写对照 暂无数据' in fields['语种人才储备与转写评估']


def test_creation_card_includes_language_reference_once(monkeypatch):
    import annotation_language_evidence as evidence
    import project_conversation_context
    from annotation_creation_chat import creation_card
    monkeypatch.setattr(evidence,'project_evidence_fields',lambda db,project:[('语种人才储备与转写评估','希伯来语：储备76；公开基准95%；人工听写暂无数据')])
    row=SimpleNamespace(order_no='AP-TEST',project_name='测试项目',project_types=[],project_status='initial_consultation',
        client_short_name='测试',language_items_display='希伯来语',task_submitted_at=None,customer_price_summary='',task_description='测试任务')
    fields=creation_card(row,object())['fields']
    matched=[item for item in fields if item['label']=='语种人才储备与转写评估']
    assert len(matched)==1 and '76' in matched[0]['value']


def test_spanish_contains_matches_every_region_and_keeps_original_scores():
    source=[row for row in get_report_dataset().summary['languages'] if '西班牙语' in row['language']]
    evidence=lookup_evidence(language('西班牙语',code='es'))
    assert len(source)>1
    assert [row['language_code'] for row in evidence['matches']]==[row['language_code'] for row in source]
    for actual,expected in zip(evidence['matches'],source):
        assert actual['public']['cer']==expected['public_best_cer']
        assert actual['human']['cer']==expected['human_independent']['cer']
    assert any('拉丁美洲' in row['language'] for row in evidence['matches'])
    assert [row['language_code'] for row in lookup_evidence(language('西班牙语',code='es-ES'))['matches']]==[row['language_code'] for row in source]
    assert all('拉丁美洲' in row['language'] for row in lookup_evidence(language('西班牙语 拉丁美洲'))['matches'])


def test_conversation_carries_all_matching_regions(monkeypatch):
    import talent_overview_service
    evidence=lookup_evidence(language('西班牙语',code='es'))
    monkeypatch.setattr(talent_overview_service,'lookup_language_reserves',lambda db,ids:[dict(language_id='es',requested_label='西班牙语',matched=True,total=76,transcription_evaluation=evidence)])
    text=dict(project_evidence_fields(None,SimpleNamespace(language_items=[SimpleNamespace(source_language_id='es',target_language_id=None)])))['语种人才储备与转写评估']
    assert text.count('人才储备合计 76')==1
    for row in evidence['matches']:
        assert f"报告语种：{row['language']}；公开基准" in text
