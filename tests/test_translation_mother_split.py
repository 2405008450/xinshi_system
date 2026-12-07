from uuid import uuid4
import pytest
from tests.test_chat_participant_access import environment
from tests.test_translation_direction_children import case
from schemas import TranslationProjectCreate,TranslationProjectUpdate,TranslationSubOrderCreate,TranslationSubOrderBulkCreate


def root(case,name='原文件.docx'):
    db,user,crud=case
    return crud.create_translation_project(db,TranslationProjectCreate(project_name=name,created_by=user.id,service_content='翻译',customer_requirement_professional='原要求',remarks='原说明',language_pair='中文→英语',priority='高',word_count_matrix={'company':{'words':100}},project_status='confirmed'),order_no='TP-261108-990',folder_root='.' not in name)


def test_small_creation_preserves_original_and_independent_parent_statistics(case):
    from translation_mother_split import TranslationMotherSplit
    db,user,crud=case;parent=root(case)
    added=crud.create_sub_order(db,TranslationSubOrderCreate(parent_project_id=parent.id,sub_project_name='新增.pdf',word_count_matrix={'company':{'words':20}},created_by=user.id,preserve_original_file=True))
    assert added.sub_order_no==parent.order_no+'.002' and added.word_count_matrix['company']['words']==20
    parent=crud.get_translation_project(db,parent.id)
    first=next(row for row in parent.sub_orders if row.sub_order_no.endswith('.001'))
    assert first.sub_project_name=='原文件.docx' and first.word_count_matrix['company']['words']==100
    assert first.service_content=='翻译' and first.customer_requirement_professional=='原要求' and first.remarks=='原说明'
    assert parent.project_name=='原文件' and parent.source_file_name=='原文件'
    assert parent.word_count_matrix['company']['words']==100 and parent.mother_split_review['required']
    saved=db.get(TranslationMotherSplit,parent.id)
    assert saved.original_information['word_count_matrix']['company']['words']==100
    assert 'client_id' not in saved.original_information
    crud.update_translation_project(db,parent.id,TranslationProjectUpdate(project_name='修改后的汇总项目',source_file_name='修改后的汇总项目',customer_requirement_professional='新的母要求',mother_split_reviewed=True),actor_user_id=user.id)
    first=crud.get_sub_order(db,first.id)
    assert first.customer_requirement_professional=='原要求'
    assert not crud.get_translation_project(db,parent.id).mother_split_review['required']
    third=crud.create_sub_order(db,TranslationSubOrderCreate(parent_project_id=parent.id,sub_project_name='第三个.txt',created_by=user.id,preserve_original_file=True))
    assert third.sub_order_no.endswith('.003')


@pytest.mark.parametrize('extension', ['doc', 'xlsx', 'wps', 'et', 'dps'])
def test_small_creation_under_file_child_preserves_001_and_renames_parent(case, extension):
    from schemas import TranslationSubOrderUpdate
    db, user, crud = case
    project = root(case, '汇总项目')
    parent = crud.create_sub_order(db, TranslationSubOrderCreate(parent_project_id=project.id,
        sub_project_name='原资料.' + extension, language_pair='中文→英语',
        network_file_path='D:\\原资料.' + extension, word_count_matrix={'company':{'words':100}},
        remarks='原备注', created_by=user.id))
    added = crud.create_sub_order(db, TranslationSubOrderCreate(parent_project_id=project.id,
        parent_sub_order_id=parent.id, sub_project_name='新文件.pdf',
        word_count_matrix={'company':{'words':20}}, preserve_original_file=True, created_by=user.id))
    assert added.sub_order_no == parent.sub_order_no + '.002'
    assert added.parent_split_notice['original_name'] == '原资料.' + extension
    first = next(row for row in crud.get_sub_orders_by_project(db, project.id)
                 if row.sub_order_no == parent.sub_order_no + '.001')
    assert first.sub_project_name == '原资料.' + extension
    assert first.word_count_matrix['company']['words'] == 100
    assert first.network_file_path == 'D:\\原资料.' + extension
    assert first.remarks == '原备注'
    assert crud.get_sub_order(db, parent.id).sub_project_name == '原资料'
    crud.update_sub_order(db, parent.id, TranslationSubOrderUpdate(sub_project_name='新的汇总名称'))
    third = crud.create_sub_order(db, TranslationSubOrderCreate(parent_project_id=project.id,
        parent_sub_order_id=parent.id, sub_project_name='第三个.pdf',
        preserve_original_file=True, created_by=user.id))
    assert third.sub_order_no == parent.sub_order_no + '.003'


def test_bulk_creation_offsets_all_new_files(case):
    db,user,crud=case;parent=root(case)
    children,_=crud.create_sub_orders_bulk(db,TranslationSubOrderBulkCreate(parent_project_id=parent.id,sub_project_names=['第二个.pdf','第三个.txt'],preserve_original_file=True),user.id)
    assert [row.sub_order_no.rsplit('.',1)[1] for row in children]==['002','003']


def test_preserve_parent_when_existing_child_is_renumbered(case):
    from translation_mother_split import preserve_original
    db,user,crud=case
    parent=root(case)
    child=crud.create_sub_order(db,TranslationSubOrderCreate(parent_project_id=parent.id,
        sub_project_name='第二批.docx',word_count_matrix={'company':{'words':20}},created_by=user.id))
    child.sub_order_no=parent.order_no+'.002';db.flush()
    first=preserve_original(db,parent,user.id,existing_child=child,original_matrix={'company':{'words':100}})
    assert first.sub_order_no==parent.order_no+'.001'
    assert crud.get_sub_order(db,first.id).word_count_matrix['company']['words']==100
    assert crud.get_sub_order(db,child.id).word_count_matrix['company']['words']==20
    assert crud.get_translation_project(db,parent.id).word_count_matrix['company']['words']==100


def test_existing_child_split_requires_independent_parent_workload(case):
    from translation_mother_split import preserve_original
    db,user,crud=case
    parent=root(case)
    child=crud.create_sub_order(db,TranslationSubOrderCreate(parent_project_id=parent.id,
        sub_project_name='第二批.docx',word_count_matrix={'company':{'words':20}},created_by=user.id))
    with pytest.raises(ValueError,match='独立工作量'):
        preserve_original(db,parent,user.id,existing_child=child)


def test_review_uses_current_child_name_and_keeps_original_snapshot(case):
    db,user,crud=case;parent=root(case)
    crud.create_sub_order(db,TranslationSubOrderCreate(parent_project_id=parent.id,sub_project_name='新增.pdf',created_by=user.id,preserve_original_file=True))
    parent=crud.get_translation_project(db,parent.id)
    first=next(row for row in parent.sub_orders if row.sub_order_no.endswith('.001'))
    first.sub_project_name='留学文件.zip';db.commit()
    review=crud.get_translation_project(db,parent.id).mother_split_review
    assert review['original_name']=='原文件.docx'
    assert review['first_sub_order_no']==parent.order_no+'.001'
    assert review['first_sub_order_name']=='留学文件.zip'
    assert review['required']


def test_no_extension_and_already_hierarchical_mother_do_not_convert(case):
    from translation_mother_split import TranslationMotherSplit
    db,user,crud=case;parent=root(case,'汇总项目')
    child=crud.create_sub_order(db,TranslationSubOrderCreate(parent_project_id=parent.id,sub_project_name='a.pdf',created_by=user.id,preserve_original_file=True))
    assert child.sub_order_no.endswith('.001') and db.get(TranslationMotherSplit,parent.id) is None


def test_failure_rolls_back_original_and_new_child_together(case):
    from models import TranslationSubOrder
    from translation_mother_split import TranslationMotherSplit
    db,user,crud=case;parent=root(case)
    with pytest.raises(Exception):
        crud.create_sub_order(db,TranslationSubOrderCreate(parent_project_id=parent.id,sub_project_name='b.pdf',translator_id=uuid4(),created_by=user.id,preserve_original_file=True))
    db.rollback()
    assert db.query(TranslationSubOrder).count()==0 and db.query(TranslationMotherSplit).count()==0
    assert crud.get_translation_project(db,parent.id).source_file_name=='原文件.docx'


def test_migration_only_creates_new_table_and_is_repeatable():
    from sqlalchemy import create_engine,inspect,text
    from tools.apply_translation_mother_split_migration import apply_migration
    engine=create_engine('sqlite://')
    with engine.begin() as connection:
        for table in ('translation_project','translation_sub_order','app_user'):
            connection.execute(text(f'CREATE TABLE {table} (id CHAR(32) PRIMARY KEY)'))
        apply_migration(connection);apply_migration(connection)
        assert set(inspect(connection).get_table_names())=={'translation_project','translation_sub_order','app_user','translation_mother_split'}
