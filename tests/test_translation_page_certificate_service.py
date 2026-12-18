"""逐页分类与价格预览走同一份统计，全部数据在隔离 SQLite 中生成。"""
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
import pytest

from models import Client, TranslationSubOrder
from routers.sub_orders import page_split_preview
from tests.test_chat_participant_access import environment
from tests.test_translation_direction_children import case
from tests.test_translation_page_split import source
from translation_certificate_review import review_history
from translation_certificates import page_features
from translation_customer_finance import read
from translation_list_projection import project_items
from translation_order_inheritance import TranslationOrderInheritance
from translation_page_service import PageOperation
from translation_page_split import TranslationPageSplit
from word_count_schemas import WordCountMatrixPatch
from word_count_service import patch_word_count_matrix


def test_upload_identity_file_create_review_and_undo(case, monkeypatch):
    """真实上传到建单接口，确认页码、计费、核实原因及撤销均使用原始页序。"""
    import pymupdf
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from database import get_db
    from routers.auth import get_current_user
    from routers.document_word_counts import router as counts
    from routers.sub_orders import router as suborders
    from routers.translation_projects import router as projects
    from tests.test_document_word_counts import completed_count
    from tests.test_word_count_source_path import grant
    from uuid import UUID

    db, user, crud = case
    customer = Client(id=uuid4(), client_short_name='凯琛留学教育', client_name='测试客户')
    db.add(customer)
    grant(db, user, 'projects:write', 'project_files:write')
    monkeypatch.setattr(crud, 'generate_order_no', lambda _: 'TP-261218-955')
    app = FastAPI()
    for router in (counts, suborders, projects):
        app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as http, pymupdf.open() as pdf:
        for text in ('成绩表', '居 民 身 份 证', '公民身份号码', '成　绩·单', '附件内容'):
            pdf.new_page().insert_text((40, 50), text, fontname='china-s')
        upload = http.post('/document-word-count/upload', files={'files': ('身份证.pdf', pdf.tobytes())},
                           data={'certificate': 'true'})
        file = completed_count(http, upload)['files'][0]
        result = file['certificate']
        assert '第 2 页' in result['review_reasons'][0]
        assert result['identity_split']['groups'] == [
            dict(category='成绩单', pages=[1, 4]), dict(category='其余各类证明文件', pages=[5])]
        # 提交时组别以原提取结果为准，客户端不决定归属。
        result['identity_split']['groups'] = [dict(category='发票', pages=[2])]
        result.update(review_confirmed=True, review=False, review_confirmation_id=str(uuid4()))
        response = http.post('/projects/translation/', json=dict(
            project_name='身份证.pdf', client_id=str(customer.id), service_content='翻译',
            language_pair='中文→英语', project_status='confirmed', identity_certificate=result,
            word_count_matrix={'company': {k: file[k] for k in ('words', 'pages', 'documents')}},
            submission_mode='normal', sub_orders_reviewed=True))
        assert response.status_code == 201, response.text
        project_id = UUID(response.json()['id'])
        path = f'/sub-orders/page-split/project/{project_id}'
        saved = http.get(path).json()
        assert saved['owner_pages'] == 2 and saved['history'][0]['pages'] == [1, 4, 5]
        assert all(not page['order_certificate']['review'] for page in saved['pages'])
        assert read(db, project_id)['item']['billing_totals'] == {'CNY': '173.00'}
        assert review_history(db, 'project', project_id)['items'][0]['review_reasons'] == result['review_reasons']
        restored = http.post(path, json=dict(revision=saved['revision'], undo_id=saved['history'][0]['id']))
        assert restored.status_code == 200, restored.text
        assert restored.json()['owner_pages'] == 5 and not db.query(TranslationSubOrder).count()


def test_uploaded_pdf_to_split_and_statement(case):
    """不替换统计服务，验证上传、逐页结果、预览、确认及对账使用相同的页组。"""
    import pymupdf
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from customer_statements import build_statement
    from database import get_db
    from routers.auth import get_current_user
    from routers.document_word_counts import router as counts
    from routers.sub_orders import router as suborders
    from schemas import TranslationProjectCreate
    from tests.test_document_word_counts import completed_count
    from tests.test_word_count_source_path import grant

    db, user, crud = case
    grant(db, user, 'projects:write', 'project_files:write')
    root = crud.create_translation_project(db, TranslationProjectCreate(
        project_name='附件.pdf', created_by=user.id, language_pair='中文→英语', project_status='confirmed',
    ), order_no='TP-261213-911')
    customer = Client(id=uuid4(), client_short_name='凯琛留学教育', client_name='测试客户')
    db.add(customer)
    root.client_id, root.service_content = customer.id, '翻译'
    db.commit()
    db.expire_all()
    app = FastAPI()
    app.include_router(counts)
    app.include_router(suborders)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as http, pymupdf.open() as pdf:
        for text in ('成　绩·单', '居民 身份证', '出生 公 民身 份号码', '学 位－证 书'):
            pdf.new_page().insert_text((40, 50), text, fontname='china-s')
        upload = http.post('/document-word-count/upload', files={'files': ('附件.pdf', pdf.tobytes())},
                           data={'certificate': 'true'})
        completed_count(http, upload)
        path = f'/sub-orders/page-split/project/{root.id}'
        state = http.get(path).json()
        body = dict(groups=[[1], [2, 3]], job_id=upload.json()['job_id'], revision=state['revision'],
                    accept_recount=True, ocr_confirmed=True)
        result = http.post(path + '/preview', json=body)
        assert result.status_code == 200, result.text
        preview = result.json()['items']
        assert [item['prices'][0]['amount'] for item in preview] == ['65.00', '18.00', '11.00']
        assert preview[1]['certificate'] == dict(category='身份证', documents=1, review=False)
        body['certificates'] = [item['certificate'] for item in preview]
        saved = http.post(path, json=body)
        assert saved.status_code == 200, saved.text
        assert [item['order_certificate']['category'] for item in saved.json()['pages']] == [
            '成绩单', '身份证', '身份证', '毕业证/学位证']
        assert [item['page'] for item in saved.json()['pages'] if item.get('paired_identity_back')] == [2]
        assert build_statement(db, root.id, None, '2026-12', 'project')['totals'] == {'CNY': '94.00'}


def setup_order(case, monkeypatch, top=False, texts=('成　绩·单', '奖', '银 行 流 水')):
    db, user, _ = case
    root, row, show, apply, file = source(case, monkeypatch, top=top)
    client = Client(id=uuid4(), client_name='测试客户', client_short_name='凯琛留学教育')
    db.add(client)
    root.client_id = client.id
    root.service_content = '翻译'
    db.commit()
    db.expire_all()
    for page, text in zip(file['page_counts'], texts):
        page['certificate_features'] = dict(page_features(text), untrusted='不可存储的原文')
        page['certificate'] = dict(category='发票', documents=7)

    def preview(**fields):
        body = PageOperation(revision=show()['revision'], job_id='mine', **fields)
        return page_split_preview('project' if top else 'suborder', row.id, body, db, user)['items']

    return root, row, show, apply, file, preview


def test_preview_manual_household_change_preserves_server_review_reasons(case, monkeypatch):
    db, actor, _ = case
    text = '成绩单 户主或与户主关系 户主 户主或与户主关系 户主'
    _, _, _, apply, _, preview = setup_order(case, monkeypatch, texts=[text, '成绩表', '成绩单'])
    grouped = [[1]]
    items = preview(groups=grouped)
    suggested = items[0]['household_certificate']
    assert suggested['documents'] == 1 and suggested['review']
    assert '超过页数' in suggested['review_reasons'][0]
    chosen = [dict(suggested), items[1]['certificate']]
    edited = preview(groups=grouped, certificates=chosen)[0]
    assert edited['certificate'] == suggested
    assert edited['household_certificate'] == suggested
    chosen[0].update(review=False, review_confirmed=True, review_confirmation_id=str(uuid4()),
                     review_reasons=['自填原因'])
    data = apply(job_id='mine', groups=grouped, certificates=chosen)
    child = db.query(TranslationSubOrder).filter_by(sub_order_no=data['pages'][0]['child_no']).one()
    history = review_history(db, 'suborder', child.id)['items']
    assert history[0]['review_reasons'] == suggested['review_reasons']


@pytest.mark.parametrize('top', [False, True])
def test_preview_no_write_and_per_page_review(case, monkeypatch, top):
    db, actor, _ = case
    root, source_row, show, apply, file, preview = setup_order(case, monkeypatch, top)
    assert show()['certificate_client']
    groups = [[1], [2], [3]]
    items = preview(groups=groups)
    assert [item['pages'] for item in items] == groups
    chosen = [item['certificate'] for item in items]
    assert [item['category'] for item in chosen] == ['成绩单', '获奖证书', '银行流水']
    assert [item['review'] for item in chosen] == [False, True, False]
    assert [item['prices'][0]['amount'] for item in items] == ['65.00', '20.00', None]
    reasons = chosen[1]['review_reasons']
    chosen[0].update(category='毕业证/学位证', documents=2)
    chosen[1].update(review_confirmed=True, review_confirmation_id=str(uuid4()), review=False,
                     review_reasons=['客户端传入的原因不能覆盖系统原因'])
    chosen[2].update(variant='柜台打印版')
    items = preview(groups=groups, certificates=chosen)
    assert [item['prices'][0]['amount'] for item in items] == ['22.00', '20.00', '35.00']
    assert db.query(TranslationPageSplit).count() == 0
    assert db.query(TranslationSubOrder).count() == int(not top)
    assert not db.dirty and not db.new
    data = apply(job_id='mine', groups=groups, certificates=chosen)
    assert [p['order_certificate']['documents'] for p in data['pages']] == [2, 1, 1]
    assert not data['pages'][1]['order_certificate']['review']
    assert data['pages'][1]['certificate']['review']
    assert data['pages'][2]['order_certificate']['variant'] == '柜台打印版'
    assert all('certificate_features' not in item for item in data['pages'])
    record = db.get(TranslationPageSplit, source_row.id)
    assert '不可存储的原文' not in str(record.page_counts)
    number = data['pages'][1]['child_no']
    child = db.query(TranslationSubOrder).filter_by(sub_order_no=number).one()
    history = review_history(db, 'suborder', child.id)['items']
    assert len(history) == 1 and history[0]['review_reasons'] == reasons
    assert history[0]['actor_name'] == actor.full_name
    assert read(db, root.id)['item']['billing_totals'] == {'CNY': '77.00'}
    assert apply(undo_id=data['history'][0]['id'])['history'] == []


@pytest.mark.parametrize('top', [False, True])
def test_remaining_bank_and_post_split_review(case, monkeypatch, top):
    from schemas import TranslationSubOrderUpdate
    db, actor, crud = case
    root, row, show, apply, _, preview = setup_order(case, monkeypatch, top)
    groups = [[2], [1]]
    assert [item['pages'] for item in preview(groups=groups)] == [[2], [1], [3]]
    if not top:
        state = db.get(TranslationOrderInheritance, row.id)
        state.overrides = dict(state.overrides, certificate=dict(category='户口簿', review=False))
        db.commit()
    data = apply(groups=groups, job_id='mine')
    if top:
        [project] = project_items(db, [root], {'project_file_type_level2'})
        assert project['project_file_type_level2'] == '银行流水'
    number = data['pages'][1]['child_no']
    child = db.query(TranslationSubOrder).filter_by(sub_order_no=number).one()
    review = data['pages'][1]['order_certificate']
    patch_word_count_matrix(db, 'suborder', child.id, WordCountMatrixPatch(
        certificate=dict(category='获奖证书', review_confirmed=True),
        expected_category='获奖证书', expected_review_reasons=review['review_reasons']), updated_by=actor.id)
    assert review_history(db, 'suborder', child.id)['items'][0]['review_reasons'] == review['review_reasons']
    patch_word_count_matrix(db, 'project' if top else 'suborder', row.id, WordCountMatrixPatch(
        certificate=dict(category='银行流水', variant='下载版'), expected_category='银行流水',
        expected_variant=None), updated_by=actor.id)
    updated = show()
    assert not updated['pages'][1]['order_certificate']['review']
    assert updated['pages'][2]['order_certificate']['variant'] == '下载版'
    assert Decimal(read(db, root.id)['item']['billing_totals']['CNY']) == 110
    with pytest.raises(HTTPException, match='已锁定'):
        patch_word_count_matrix(db, 'suborder', child.id, WordCountMatrixPatch(
            certificate=dict(category='发票'), expected_category='获奖证书'), updated_by=actor.id)
    with pytest.raises(HTTPException, match='已拆页'):
        crud.update_sub_order(db, child.id, TranslationSubOrderUpdate(certificate=None))
    db.rollback()
    with pytest.raises(HTTPException, match='订单已变化'):
        apply(groups=[[3]], revision=data['revision'])
    assert not apply(undo_id=data['history'][0]['id'])['pages']
    if not top:
        assert db.get(TranslationOrderInheritance, row.id).overrides['certificate']['category'] == '户口簿'


def test_group_count_and_missing_features_do_not_silently_price(case, monkeypatch):
    db, _, _ = case
    root, row, show, apply, file, preview = setup_order(
        case, monkeypatch, texts=('公民身 份号码', '成 绩单', '居　民—身份证'))
    first, rest = preview(groups=[[3, 1]])
    assert first['pages'] == [1, 3] and first['certificate']['documents'] == 1
    assert first['prices'][0]['amount'] == '18.00' and rest['prices'][0]['amount'] == '65.00'
    with pytest.raises(HTTPException, match='证件数量'):
        apply(job_id='mine', groups=[[1, 3]], certificates=[first['certificate']])
    file['page_counts'][2].pop('certificate_features')
    with pytest.raises(HTTPException, match='缺少逐页'):
        apply(job_id='mine', groups=[[1, 3]])
    assert not db.query(TranslationPageSplit).count()
    assert show()['owner_pages'] == 3


def test_legacy_split_can_undo_but_cannot_price_from_word_counts(case, monkeypatch):
    db, _, _ = case
    root, _, show, apply, _ = source(case, monkeypatch)
    assert not show()['certificate_client']
    data = apply(groups=[[1]], job_id='mine')
    client = Client(id=uuid4(), client_name='测试客户', client_short_name='凯琛留学教育')
    db.add(client)
    root.client_id = client.id
    db.commit()
    old = show()
    assert not old['allow_split'] and old['allow_undo'] and old['certificate_note']
    with pytest.raises(HTTPException, match='撤销拆页'):
        apply(groups=[[2]])
    assert apply(undo_id=data['history'][0]['id'])['certificate_client']
