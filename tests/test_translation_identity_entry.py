"""凯琛混合证件在各登记入口的保存。使用内存 SQLite 和当前用户的仿真统计任务。"""
from uuid import uuid4

from fastapi import HTTPException
import pytest

import document_word_count_jobs as jobs
from document_word_count_worker import PAGE_FIELDS, _add_page_certificates, _pdf_statistics
from models import Client, TranslationProject, TranslationSubOrder
from schemas import (TranslationProjectCreate, TranslationProjectUpdate,
                     TranslationSubOrderCreate, TranslationSubOrderUpdate)
from tests.test_chat_participant_access import environment
from tests.test_translation_direction_children import case
from tests.test_word_count_source_path import grant
from translation_certificate_rates import CLIENT
from translation_certificates import classify
from translation_customer_finance import read
from translation_folder_orders import FolderImport, import_folders
from translation_page_split import TranslationPageSplit, number_of
from word_count_schemas import WordCountMatrixPatch
from word_count_service import attach_entity_matrices, patch_word_count_matrix


NAME = '身份证.pdf'
PATH = r'D:\资料\身份证.pdf'
TEXTS = ('出生 公民身份号码　出生 公民身 份号码', '成 绩单', '学位证书', '成绩单')


def counted_file(name, texts, index):
    result = dict(name=name, file_index=index, status='counted', pages=len(texts),
                  certificate=classify(name, texts, len(texts)),
                  **_pdf_statistics(texts, len('\n'.join(texts))))
    _add_page_certificates(result, name, texts)
    return result


@pytest.fixture
def project_data(case):
    db, actor, _ = case
    customer = Client(id=uuid4(), client_name='测试客户', client_short_name=CLIENT)
    db.add(customer)
    grant(db, actor, 'project_files:write', 'projects:write')
    return dict(client_id=customer.id, service_content='翻译', language_pair='中文→英语',
                created_by=actor.id, project_status='confirmed', sub_orders_reviewed=True)


@pytest.fixture
def counted(case, monkeypatch):
    _, actor, _ = case

    def submit(*files):
        job_id = uuid4().hex
        data = [counted_file(name, texts, index) for index, (name, texts) in enumerate(files)]
        monkeypatch.setitem(jobs._jobs, job_id, dict(
            owner=str(actor.id), status='completed', files=data, total=len(data), completed=len(data),
            extraction_mode='full', image_mode='detect', touched=0,
        ))
        return jobs.status(actor.id, job_id)['files']

    return submit


def values(file):
    return {key: file[key] for key in (*PAGE_FIELDS, 'documents', 'pages')}


def details(file):
    return dict(certificate=file['certificate'], word_count_matrix={'company': values(file)})


def assert_split(db, root, owner, file):
    db.expire_all()
    orders = attach_entity_matrices(db, [root])
    source = orders[owner.id]
    record = db.get(TranslationPageSplit, owner.id)
    assert record and record.file_name == NAME and len(record.batches) == 1
    assert file['certificate']['identity_split']['job_id'] not in str(record.batches)
    assert source.page_split['role'] == 'source'
    assert source.page_split['pages'] == [1]
    assert source.page_split['certificate'] == {'category': '身份证', 'review': False}
    assert source.word_count_matrix['company']['documents'] == 2
    prefix = number_of(owner) + '.'
    children = [row for row in orders.values() if number_of(row).startswith(prefix)]
    assert len(children) == 2
    groups = {row.page_split['certificate']['category']: row for row in children}
    assert groups['成绩单'].page_split['pages'] == [2, 4]
    assert groups['毕业证/学位证'].page_split['pages'] == [3]
    for row in (source, *children):
        split = row.page_split
        assert not split['certificate']['review']
        counts = row.word_count_matrix['company']
        assert counts['pages'] == len(split['pages'])
        if row is not source:
            assert counts['documents'] == counts['pages']
        for field in PAGE_FIELDS:
            assert counts[field] == sum(file['page_counts'][n-1][field] for n in split['pages'])


def test_new_mother_uses_occurrences_and_charges_each_group_once(case, project_data, counted):
    db, _, crud = case
    [file] = counted((NAME, TEXTS))
    payload = TranslationProjectCreate(
        **project_data, project_name=NAME, network_file_path=PATH, submission_mode='normal',
        identity_certificate=file['certificate'], word_count_matrix={'company': values(file)})
    root = crud.create_translation_project(db, payload, order_no='TP-261218-921')
    assert_split(db, root, root, file)
    item = read(db, root.id)['item']
    # 同一页有两个号码栏，身份证 2 × 18，成绩单 2 × 65，学位证 1 × 11。
    assert item['billing_totals'] == {'CNY': '177.00'} and not item['incomplete']


def test_degree_mixed_file_keeps_two_certificates_and_splits_invoice_and_other(case, project_data, counted):
    db, _, crud = case
    name = '学位证书.pdf'
    [file] = counted((name, ('毕业证书', '学位证书', '发票', '说明')))
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name=name, network_file_path=r'D:\资料\学位证书.pdf',
        submission_mode='normal', identity_certificate=file['certificate'],
        word_count_matrix={'company': values(file)}), order_no='TP-261218-930')
    db.expire_all()
    orders = attach_entity_matrices(db, [root])
    assert len(orders) == 3
    assert root.page_split['role'] == 'source' and root.page_split['pages'] == [1, 2]
    assert root.page_split['certificate']['category'] == '毕业证/学位证'
    assert root.word_count_matrix['company']['documents'] == 2
    children = {row.page_split['certificate']['category']: row for row in orders.values() if row is not root}
    assert children['发票'].page_split['pages'] == [3]
    assert children['其余各类证明文件'].page_split['pages'] == [4]
    for row in orders.values():
        pages = row.page_split['pages']
        counts = row.word_count_matrix['company']
        assert counts['pages'] == len(pages)
        assert counts['words'] == sum(file['page_counts'][n - 1]['words'] for n in pages)
    # 双证 2 × 11 元，发票 1 × 35 元，其余证明 1 × 25 元。
    assert read(db, root.id)['item']['billing_totals'] == {'CNY': '82.00'}


def test_business_licenses_on_one_page_charge_per_copy_and_split_other_pages(case, project_data, counted):
    db, _, crud = case
    name = '营业执照.pdf'
    [file] = counted((name, ('营业执照　营 业 执 照', '发票', '聘书')))
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name=name, network_file_path=r'D:\资料\营业执照.pdf',
        submission_mode='normal', identity_certificate=file['certificate'],
        word_count_matrix={'company': values(file)}), order_no='TP-261218-933')
    db.expire_all()
    orders = attach_entity_matrices(db, [root])
    assert len(orders) == 3
    assert root.page_split['role'] == 'source' and root.page_split['pages'] == [1]
    assert root.page_split['certificate']['category'] == '营业执照'
    assert root.word_count_matrix['company']['pages'] == 1
    assert root.word_count_matrix['company']['documents'] == 2
    groups = {row.page_split['certificate']['category']: row for row in orders.values() if row is not root}
    assert groups['发票'].page_split['pages'] == [2]
    assert groups['获奖证书'].page_split['pages'] == [3]
    assert all(row.word_count_matrix['company']['documents'] == 1 for row in groups.values())
    assert sum(row.word_count_matrix['company']['words'] for row in orders.values()) == file['words']
    # 营业执照 2 份 × 25 元，发票 1 页 × 35 元，聘书 1 份 × 20 元。
    assert read(db, root.id)['item']['billing_totals'] == {'CNY': '105.00'}


def test_invoices_count_titles_but_charge_per_retained_page(case, project_data, counted):
    db, _, crud = case
    name = '电子发票.pdf'
    [file] = counted((name, ('发 票  发票号码', '结婚证 离婚证', '出生证')))
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name=name, network_file_path=r'D:\资料\电子发票.pdf',
        submission_mode='normal', identity_certificate=file['certificate'],
        word_count_matrix={'company': values(file)}), order_no='TP-261218-934')
    db.expire_all()
    orders = attach_entity_matrices(db, [root])
    assert len(orders) == 3
    groups = {row.page_split['certificate']['category']: row for row in orders.values()}
    for category, page, documents in [('发票', 1, 2), ('结婚证/离婚证', 2, 2), ('出生证', 3, 1)]:
        row = groups[category]
        assert row.page_split['pages'] == [page]
        assert row.word_count_matrix['company']['documents'] == documents
        assert row.word_count_matrix['company']['pages'] == 1
        assert not row.page_split['certificate']['review']
    # 发票 1 页 35 元，婚证 2 份 60 元，出生证 1 份 20 元。
    assert read(db, root.id)['item']['billing_totals'] == {'CNY': '115.00'}


def test_exam_transcripts_split_from_normal_transcript_and_charge_as_other(case, project_data, counted):
    db, _, crud = case
    name = '成绩单.pdf'
    [file] = counted((name, ('大学成绩表', '英语四 级成绩单', '六级成绩表', '学位证书')))
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name=name, network_file_path=r'D:\资料\成绩单.pdf',
        identity_certificate=file['certificate'], word_count_matrix={'company': values(file)}),
        order_no='TP-261218-935')
    db.expire_all()
    orders = attach_entity_matrices(db, [root])
    groups = {row.page_split['certificate']['category']: row.page_split['pages'] for row in orders.values()}
    assert groups == {'成绩单': [1], '其余各类证明文件': [2, 3], '毕业证/学位证': [4]}
    # 普通成绩单 65 元，四、六级证明 2 × 25 元，学位证 11 元。
    assert read(db, root.id)['item']['billing_totals'] == {'CNY': '126.00'}


def test_transcript_pages_keep_titles_and_split_appointment_letter_and_other(case, project_data, counted):
    db, _, crud = case
    name = '成绩表.pdf'
    [file] = counted((name, ('成 绩 表', '聘书', '成绩单', '说明')))
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name=name, network_file_path=r'D:\资料\成绩表.pdf',
        identity_certificate=file['certificate'], word_count_matrix={'company': values(file)}),
        order_no='TP-261218-931')
    db.expire_all()
    orders = attach_entity_matrices(db, [root])
    assert len(orders) == 3
    assert root.page_split['pages'] == [1, 3]
    assert root.page_split['certificate'] == dict(category='成绩单', review=False)
    assert root.word_count_matrix['company']['pages'] == 2
    assert root.word_count_matrix['company']['documents'] == 2
    groups = {row.page_split['certificate']['category']: row for row in orders.values() if row is not root}
    assert groups['获奖证书'].page_split['pages'] == [2]
    assert groups['其余各类证明文件'].page_split['pages'] == [4]
    assert not groups['其余各类证明文件'].page_split['certificate']['review']
    assert all(row.word_count_matrix['company']['pages'] == 1 for row in groups.values())
    assert sum(row.word_count_matrix['company']['words'] for row in orders.values()) == file['words']
    assert read(db, root.id)['item']['billing_totals'] == {'CNY': '175.00'}


@pytest.mark.parametrize('relations, documents, review, total', [
    (('户主', '户主', '子'), 2, False, '63.00'),
    (('户主', '子', '子', '子', '子'), 1, True, '93.00'),
])
def test_identity_splits_household_by_page_and_counts_only_heads(
        case, project_data, counted, relations, documents, review, total):
    db, _, crud = case
    pages = tuple(f'常住人口登记卡 户主或与户主关系 {relation}' for relation in relations)
    [file] = counted((NAME, ('出生 公民身份号码', *pages)))
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name=NAME, network_file_path=PATH, submission_mode='normal',
        identity_certificate=file['certificate'], word_count_matrix={'company': values(file)}),
        order_no='TP-261218-932')
    db.expire_all()
    orders = attach_entity_matrices(db, [root])
    assert len(orders) == 2
    assert root.page_split['role'] == 'source' and root.page_split['pages'] == [1]
    assert root.page_split['certificate'] == dict(category='身份证', review=False)
    assert root.word_count_matrix['company']['documents'] == root.word_count_matrix['company']['pages'] == 1
    [child] = [row for row in orders.values() if row is not root]
    assert child.page_split['pages'] == list(range(2, len(pages) + 2))
    certificate = child.page_split['certificate']
    assert certificate['category'] == '户口簿' and certificate['review'] is review
    if review:
        assert certificate['review_reasons']
    counts = child.word_count_matrix['company']
    assert counts['documents'] == documents and counts['pages'] == len(pages)
    assert counts['words'] + root.word_count_matrix['company']['words'] == file['words']
    # 身份证 1 份 18 元，户口簿按每页 15 元计费，份数不影响单价和数量。
    assert read(db, root.id)['item']['billing_totals'] == {'CNY': total}


@pytest.mark.parametrize('mismatch', ['owner', 'name', 'index'])
def test_invalid_job_reference_does_not_create_orders(case, project_data, counted, mismatch):
    db, _, crud = case
    [file] = counted((NAME, TEXTS))
    reference = file['certificate']['identity_split']
    if mismatch == 'owner':
        jobs._jobs[reference['job_id']]['owner'] = str(uuid4())
    if mismatch == 'index':
        reference['file_index'] += 1
    name = '另一份身份证.pdf' if mismatch == 'name' else NAME
    payload = TranslationProjectCreate(
        **project_data, project_name=name, network_file_path='D:\\资料\\' + name,
        identity_certificate=file['certificate'], word_count_matrix={'company': values(file)})
    with pytest.raises(HTTPException) as exc:
        crud.create_translation_project(db, payload, order_no='TP-261218-926')
    assert exc.value.status_code in (403, 409, 422)
    db.rollback()
    assert not db.query(TranslationPageSplit).count()
    assert not db.query(TranslationSubOrder).count()
    assert not db.query(TranslationProject).count()


@pytest.mark.parametrize('folder', [False, True], ids=['names', 'folder'])
def test_new_mother_with_children_splits_only_the_mixed_file(case, project_data, counted, folder):
    db, _, crud = case
    files = ['开票.pdf', NAME]
    invoice, mixed = counted((files[0], ('发票',)), (NAME, TEXTS))
    plan = dict(source_kind='local', root_path=r'D:\资料', entries=[dict(relative_path='资料', files=files)])
    source = {'initial_folder_import': plan} if folder else {'initial_sub_order_names': files}
    payload = TranslationProjectCreate(
        **project_data, **source, project_name='资料', submission_mode='normal_children',
        initial_sub_order_details={'001': details(invoice), '002': details(mixed)})
    root = crud.create_translation_project(db, payload, order_no='TP-261218-922', commit=False)
    owner = db.query(TranslationSubOrder).filter_by(sub_order_no=root.order_no + '.002').one()
    assert_split(db, root, owner, mixed)
    assert db.query(TranslationSubOrder).count() == 4
    assert db.query(TranslationPageSplit).count() == 1
    db.rollback()
    assert not db.query(TranslationPageSplit).count()
    assert not db.query(TranslationSubOrder).count()
    assert not db.query(TranslationProject).count()


def test_saved_project_import_matches_homonyms_by_folder_and_job_index(case, project_data, counted):
    db, actor, crud = case
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name='资料.zip'), order_no='TP-261218-923')
    single, mixed = counted((NAME, ('公民身份号码',)), (NAME, TEXTS))
    assert mixed['certificate']['identity_split']['file_index'] == 1
    payload = FolderImport(
        parent_project_id=root.id, source_kind='local', root_path=r'D:\资料',
        entries=[dict(relative_path='资料', files=[NAME]), dict(relative_path='资料/附件', files=[NAME])],
        file_counts=[dict(relative_path='附件/' + NAME, values=values(mixed), certificate=mixed['certificate']),
                     dict(relative_path=NAME, values=values(single), certificate=single['certificate'])])
    import_folders(db, payload, actor.id)
    owner = db.query(TranslationSubOrder).filter_by(network_file_path=r'D:\资料\附件\身份证.pdf',
                                                   sub_project_name=NAME).one()
    assert_split(db, root, owner, mixed)
    sibling = db.query(TranslationSubOrder).filter_by(network_file_path=PATH).one()
    assert db.get(TranslationPageSplit, sibling.id) is None


def test_add_single_child(case, project_data, counted):
    db, actor, crud = case
    [file] = counted((NAME, TEXTS))
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name='资料.zip'), order_no='TP-261218-924')
    owner = crud.create_sub_order(db, TranslationSubOrderCreate(
        parent_project_id=root.id, sub_project_name=NAME, network_file_path=PATH,
        created_by=actor.id, language_pair='中文→英语', **details(file)))
    assert_split(db, root, owner, file)


@pytest.mark.parametrize('top', [True, False], ids=['mother', 'child'])
def test_edit_existing_order_with_extracted_certificate(case, project_data, counted, top):
    db, actor, crud = case
    [file] = counted((NAME, TEXTS))
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name=NAME if top else '资料.zip', network_file_path=PATH if top else None),
        order_no='TP-261218-927')
    if top:
        payload = TranslationProjectUpdate(identity_certificate=file['certificate'],
                                           word_count_matrix={'company': values(file)})
        owner = crud.update_translation_project(db, root.id, payload, actor_user_id=actor.id)
    else:
        child = crud.create_sub_order(db, TranslationSubOrderCreate(
            parent_project_id=root.id, sub_project_name=NAME, network_file_path=PATH,
            created_by=actor.id, language_pair='中文→英语'))
        owner = crud.update_sub_order(db, child.id, TranslationSubOrderUpdate(**details(file)),
                                      actor_user_id=actor.id)
    assert_split(db, root, owner, file)


def test_review_locations_remain_original_page_numbers_after_grouping(case, project_data, counted):
    db, _, crud = case
    [file] = counted((NAME, ('居民身份证', '成绩单', '公民身份号码', '成绩表', '居民身份证')))
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name=NAME, network_file_path=PATH, identity_certificate=file['certificate'],
        word_count_matrix={'company': values(file)}), order_no='TP-261218-928')
    db.expire_all()
    orders = attach_entity_matrices(db, [root])
    assert root.page_split['pages'] == [1, 3, 5]
    assert root.word_count_matrix['company']['documents'] == 1
    certificate = root.page_split['certificate']
    assert certificate['review'] and '1、5' in ''.join(certificate['review_reasons'])
    [other] = [order for order in orders.values() if order is not root]
    assert other.page_split['pages'] == [2, 4]
    assert other.page_split['certificate'] == dict(category='成绩单', review=False)


@pytest.mark.parametrize('fronts,expected', [
    (('公民身份号码 公民身份号码', '公民身份号码'), 1),
    (('出生 公民身份号码 公民身份号码 ' + '1' * 18, '公民身份号码'), 2),
])
def test_only_supported_id_labels_are_billed_after_auto_split(case, project_data, counted, fronts, expected):
    db, _, crud = case
    [file] = counted((NAME, (fronts[0], '成绩单', fronts[1])))
    assert file['certificate']['review'] and file['certificate']['documents'] == expected
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name=NAME, network_file_path=PATH, identity_certificate=file['certificate'],
        word_count_matrix={'company': values(file)}), order_no='TP-261218-936')
    db.expire_all()
    attach_entity_matrices(db, [root])
    assert root.page_split['pages'] == [1, 3] and root.page_split['certificate']['review']
    assert root.word_count_matrix['company']['documents'] == expected
    assert read(db, root.id)['item']['billing_totals'] == {'CNY': f'{65 + expected * 18}.00'}


def test_grouping_happens_under_each_direction(case, project_data, counted):
    db, _, crud = case
    [file] = counted((NAME, TEXTS))
    data = dict(project_data, language_pair='中文→英语；中文→法语')
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **data, project_name=NAME, network_file_path=PATH, identity_certificate=file['certificate'],
        word_count_matrix={'company': values(file)}), order_no='TP-261218-929')
    owners = [row for row in root.sub_orders if row.sub_order_no.count('.') == 1]
    assert len(owners) == 2
    assert db.query(TranslationPageSplit).count() == 2
    for owner in owners:
        assert_split(db, root, owner, file)


@pytest.mark.parametrize('kind', ['project', 'suborder'])
def test_recount_applies_once_and_does_not_renumber(case, project_data, counted, kind):
    db, actor, crud = case
    [file] = counted((NAME, TEXTS))
    top = kind == 'project'
    root = crud.create_translation_project(db, TranslationProjectCreate(
        **project_data, project_name=NAME if top else '资料.zip', network_file_path=PATH if top else None),
        order_no='TP-261218-925')
    owner = root if top else crud.create_sub_order(db, TranslationSubOrderCreate(
        parent_project_id=root.id, sub_project_name=NAME, network_file_path=PATH,
        created_by=actor.id, language_pair='中文→英语'))
    original_number = number_of(owner)
    patch = WordCountMatrixPatch(
        expected_path=PATH, expected_category=None, certificate=file['certificate'],
        changes=[dict(scope='entity', dimension='company', metric_type=key, value=value)
                 for key, value in values(file).items()])
    patch_word_count_matrix(db, kind, owner.id, patch, updated_by=actor.id)
    assert_split(db, root, owner, file)
    assert number_of(owner) == original_number and owner.network_file_path == PATH
    with pytest.raises(HTTPException) as err:
        patch_word_count_matrix(db, kind, owner.id, patch, updated_by=actor.id)
    assert err.value.status_code == 409
    db.rollback()
    assert_split(db, root, owner, file)
