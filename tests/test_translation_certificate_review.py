"""证件核实记录仅在内存数据库中验证。"""
from uuid import uuid4

import pytest
from fastapi import HTTPException

import crud
from models import Client, ProjectFile
from routers.word_counts import read_certificate_reviews
from schemas import ProjectFileUpdate, TranslationSubOrderCreate, TranslationSubOrderUpdate
from system_change_audit import bind_actor
from tests.test_arrangement_order_targets import orders
from tests.test_chat_participant_access import environment
from tests.test_translation_direction_children import case
from tests.test_word_count_source_path import grant
from translation_certificate_rates import attach_categories
from translation_certificate_review import LEGACY_REASON, review_history
from translation_order_inheritance import TranslationOrderInheritance
from word_count_schemas import WordCountMatrixPatch
from word_count_service import patch_word_count_matrix


PENDING = dict(category='成绩单', review=True, review_reasons=['共 2 页，请核对份数', '同时命中其他证件类型'])


def confirmed(value):
    return dict(value, review=False, review_confirmed=True, review_confirmation_id=str(uuid4()))


@pytest.fixture
def example(environment, case):
    # case 给内存表补齐生产库由 PostgreSQL 生成的主键。
    db, (owner, member, _) = environment
    root, child, leaf, _ = orders(db, owner)
    client = Client(id=uuid4(), client_short_name='凯琛留学教育', client_name='凯琛留学教育')
    root.client_id = client.id
    root.network_file_path = r'D:\原文\成绩单.pdf'
    db.add(client)
    db.commit()
    return db, owner, member, root, child, leaf


def test_confirm_recount_retry_and_reclassify(example):
    db, actor, member, root, child, leaf = example

    def update(value, user=actor, **fields):
        patch = WordCountMatrixPatch(certificate=value, **fields)
        patch_word_count_matrix(db, 'suborder', leaf.id, patch, updated_by=user.id)

    update(PENDING)
    assert db.get(TranslationOrderInheritance, leaf.id).overrides['certificate'] == PENDING
    assert review_history(db, 'suborder', leaf.id)['items'] == []
    submission = confirmed(PENDING)
    update(submission, expected_review_reasons=PENDING['review_reasons'])
    update(submission, expected_review_reasons=PENDING['review_reasons'])
    assert db.get(TranslationOrderInheritance, leaf.id).overrides['certificate'] == dict(category='成绩单', review=False)
    rows = read_certificate_reviews('suborder', leaf.id, db, actor)['items']
    assert len(rows) == 1 and rows[0]['actor_name'] == actor.full_name
    assert rows[0]['occurred_at'].isoformat().endswith('+08:00')
    assert rows[0]['order_no'] == leaf.sub_order_no and rows[0]['project_name'] == leaf.sub_project_name
    assert rows[0]['review_reasons'] == PENDING['review_reasons']
    assert not review_history(db, 'suborder', child.id)['items']
    assert not review_history(db, 'project', root.id)['items']
    update(PENDING)
    with pytest.raises(HTTPException) as conflict:
        update(confirmed(PENDING), expected_review_reasons=['过期原因'])
    assert conflict.value.status_code == 409
    db.rollback()
    assert db.get(TranslationOrderInheritance, leaf.id).overrides['certificate'] == PENDING
    fresh = dict(category='获奖证书', review_reasons=['正文命中“奖”'])
    update(confirmed(fresh), member, expected_review_reasons=PENDING['review_reasons'])
    update(dict(category='户口簿', review=False))
    latest, original = review_history(db, 'suborder', leaf.id)['items']
    assert latest['actor_name'] == member.full_name and latest['review_reasons'] == fresh['review_reasons']
    assert original == rows[0]


def test_project_file_and_finance_share_pending_then_history(example):
    db, actor, _, root, _, _ = example
    patch_word_count_matrix(db, 'project', root.id, WordCountMatrixPatch(certificate=PENDING), updated_by=actor.id)
    file = db.query(ProjectFile).filter_by(translation_project_id=root.id).one()
    assert crud.get_project_file(db, file.id).certificate['review_reasons'] == PENDING['review_reasons']
    row = dict(id=str(root.id), client_short_name='凯琛留学教育')
    attach_categories(db, [row])
    assert row['certificate'] == PENDING
    with pytest.raises(HTTPException) as denied:
        read_certificate_reviews('project', root.id, db, actor)
    assert denied.value.status_code == 403
    grant(db, actor, 'project_files:read')
    saved = crud.update_project_file(db, file.id, ProjectFileUpdate(certificate=confirmed(PENDING)), actor_id=actor.id)
    assert not saved.certificate and saved.file_type_secondary == '成绩单'
    attach_categories(db, [row])
    assert row['certificate_category'] == '成绩单' and not row['certificate']
    assert read_certificate_reviews('project', root.id, db, actor)['items'][0]['review_reasons'] == PENDING['review_reasons']


def test_legacy_review_and_transaction_rollback(example):
    db, actor, _, root, _, leaf = example
    bind_actor(db, actor)
    old = dict(category='成绩单', review=True)
    crud.update_sub_order(db, leaf.id, TranslationSubOrderUpdate(certificate=old))
    payload = TranslationSubOrderUpdate(certificate=confirmed(old))
    crud.update_sub_order(db, leaf.id, payload, commit=False)
    db.rollback()
    assert not review_history(db, 'suborder', leaf.id)['items']
    assert db.get(TranslationOrderInheritance, leaf.id).overrides['certificate'] == old
    crud.update_sub_order(db, leaf.id, payload)
    assert review_history(db, 'suborder', leaf.id)['items'][0]['review_reasons'] == [LEGACY_REASON]
    created = crud.create_sub_order(db, TranslationSubOrderCreate(
        parent_project_id=root.id, sub_project_name='新成绩单.pdf', certificate=confirmed(PENDING),
    ))
    assert created.certificate == dict(category='成绩单', review=False)
    assert review_history(db, 'suborder', created.id)['items'][0]['review_reasons'] == PENDING['review_reasons']
