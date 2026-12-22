"""母子订单独立填报，覆盖列表、弹窗、修改和删除的互不影响。"""
from uuid import uuid4

from tests.test_chat_participant_access import environment
from tests.test_arrangement_order_targets import orders
from models import TranslationSubOrder
from word_count_models import WordCountMetric
from word_count_schemas import WordCountMatrixPatch
from word_count_service import get_word_count_matrix, patch_word_count_matrix


def test_confirmed_folder_refresh_uses_complete_leaves_and_checks_conflicts(environment):
    import pytest
    from fastapi import HTTPException
    from word_count_service import folder_summary_changes
    db, (actor, _, _) = environment
    root, folder, leaf, _ = orders(db, actor)
    root.project_name = '文件夹'
    folder.sub_project_name = '下级目录'
    sibling = TranslationSubOrder(id=uuid4(), parent_project_id=root.id,
        sub_order_no=root.order_no+'.002', sub_project_name='第二份.pdf')
    db.add(sibling)
    for node, metrics in [(root, dict(documents=5, pages=1209, words=100, foreign_words=45)),
                          (folder, dict(documents=10, pages=500)),
                          (leaf, dict(documents=1, pages=55, words=0, foreign_words=4)),
                          (sibling, dict(documents=1, pages=12, words=30))]:
        for key, value in metrics.items():
            db.add(WordCountMetric(id=uuid4(), project_id=root.id if node is root else None,
                sub_order_id=None if node is root else node.id, dimension='company',
                metric_type=key, count_value=value))
    db.add(WordCountMetric(id=uuid4(), project_id=root.id, dimension='customer',
                           metric_type='pages', count_value=900))
    db.commit()
    preview = folder_summary_changes(db, 'project', root.id, pages_only=True)
    assert [r['id'] for r in preview] == [str(folder.id), str(root.id)]
    assert preview[-1]['cells'] == [dict(metric='documents', before=5, after=2),
                                    dict(metric='pages', before=1209, after=67)]
    assert folder_summary_changes(db, 'suborder', leaf.id, pages_only=True) == preview
    assert get_word_count_matrix(db, 'project', root.id)['company']['pages'] == 1209
    db.query(WordCountMetric).filter_by(sub_order_id=leaf.id, metric_type='pages').update({'count_value':56})
    db.commit()
    with pytest.raises(HTTPException) as exc:
        folder_summary_changes(db, 'project', root.id, pages_only=True, confirmed=preview, actor_id=actor.id)
    assert exc.value.status_code == 409
    db.rollback()
    assert get_word_count_matrix(db, 'suborder', folder.id)['company']['pages'] == 500
    preview = folder_summary_changes(db, 'project', root.id, pages_only=True)
    folder_summary_changes(db, 'project', root.id, pages_only=True, confirmed=preview, actor_id=actor.id)
    assert folder_summary_changes(db, 'project', root.id, pages_only=True) == []
    saved = get_word_count_matrix(db, 'project', root.id)
    assert saved['customer']['pages'] == 900
    assert saved['company']['pages'] == 68 and saved['company']['words'] == 100
    preview = folder_summary_changes(db, 'project', root.id)
    assert preview[-1]['cells'] == [dict(metric='words', before=100, after=30)]
    assert saved['company']['foreign_words'] == 45
    # 缺失中间层不能静默遗漏文件后再覆盖母单。
    leaf.sub_order_no = root.order_no + '.099.001'
    db.commit()
    with pytest.raises(HTTPException, match='层级不完整'):
        folder_summary_changes(db, 'project', root.id)


def test_word_count_edits_are_visible_in_finance_and_audited(environment):
    import translation_customer_finance as finance
    from translation_finance_audit import history

    db, (actor, _, _) = environment
    root, _, leaf, _ = orders(db, actor)

    def patch(value):
        return patch_word_count_matrix(db, 'suborder', leaf.id, WordCountMatrixPatch(changes=[
            {'scope':'entity','dimension':'customer','metric_type':'words','value':value},
        ]), updated_by=actor.id)

    patch(120)
    patch(0)
    patch(0)
    assert get_word_count_matrix(db, 'suborder', leaf.id)['customer']['words'] == 0
    root_node = finance.read(db, root.id)['item']
    assert root_node['word_count_matrix']['customer']['words'] is None
    assert get_word_count_matrix(db, 'suborder', leaf.id)['customer']['words'] == 0
    records = history(db, root.id, leaf.id)
    assert records['total'] == 2
    latest = records['items'][0]
    assert latest['actor_name'] == actor.full_name
    assert latest['before']['word_count_cells'][0]['value'] == 120
    assert latest['after']['word_count_cells'][0]['value'] == 0
import crud


def test_independent_counts_are_consistent_across_popup_list_and_updates(environment):
    db, (user, _, _) = environment
    root, child, third, _ = orders(db, user)
    sibling = TranslationSubOrder(id=uuid4(), parent_project_id=root.id,
        sub_order_no=root.order_no+'.002', sub_project_name='第二份.docx')
    nested = TranslationSubOrder(id=uuid4(), parent_project_id=root.id,
        sub_order_no=child.sub_order_no+'.002', sub_project_name='第二部分.docx')
    db.add_all([sibling, nested])
    for owner, value in [(root, 9000), (child, 8000), (third, 10), (nested, 20), (sibling, 7)]:
        for dimension in ['company', 'customer', 'translator_estimate']:
            db.add(WordCountMetric(id=uuid4(), project_id=root.id if owner is root else None,
                sub_order_id=None if owner is root else owner.id, dimension=dimension,
                metric_type='words', count_value=value))
    db.add(WordCountMetric(id=uuid4(), sub_order_id=third.id, dimension='customer', metric_type='pages', count_value=0))
    db.commit()
    for kind, owner, expected in [('project', root, 9000), ('suborder', child, 8000), ('suborder', third, 10)]:
        matrix = get_word_count_matrix(db, kind, owner.id)
        for dimension in ['company', 'customer', 'translator_estimate']:
            assert matrix[dimension]['words'] == expected
        assert matrix['customer']['documents'] is None
    assert get_word_count_matrix(db, 'project', root.id)['customer']['pages'] is None
    crud._attach_word_count_matrices(db, projects=[root])
    assert root.word_count_matrix['company']['words'] == 9000
    assert child.word_count_matrix['company']['words'] == 8000
    assert child.word_count_matrix_source == 'suborder'
    crud._attach_word_count_matrices(db, sub_orders=[child])
    assert child.word_count_matrix['company']['words'] == 8000
    patch_word_count_matrix(db, 'suborder', third.id, WordCountMatrixPatch(changes=[
        dict(scope='entity', dimension='customer', metric_type='words', value=100),
        dict(scope='entity', dimension='customer', metric_type='pages', value=None),
        dict(scope='entity', dimension='preliminary', metric_type='words', value=999),
    ]), updated_by=user.id)
    matrix = get_word_count_matrix(db, 'project', root.id)
    assert matrix['customer']['words'] == 9000
    assert matrix['company']['words'] == 9000
    assert matrix['preliminary']['words'] is None
    assert get_word_count_matrix(db, 'suborder', third.id)['customer']['words'] == 100
    assert get_word_count_matrix(db, 'suborder', child.id)['customer']['words'] == 8000
    db.delete(nested); db.commit(); db.expire_all()
    assert get_word_count_matrix(db, 'project', root.id)['customer']['words'] == 9000


def test_leaf_without_children_keeps_own_counts(environment):
    db, (user, _, _) = environment
    root, child, third, _ = orders(db, user)
    db.add(WordCountMetric(id=uuid4(), sub_order_id=third.id, dimension='company', metric_type='words', count_value=0))
    db.commit()
    matrix = get_word_count_matrix(db, 'suborder', third.id)
    assert matrix['source'] == 'suborder' and matrix['company']['words'] == 0
    assert get_word_count_matrix(db, 'project', root.id)['company']['words'] is None
    assert get_word_count_matrix(db, 'suborder', child.id)['company']['words'] is None
