"""证件分类与重提确认。所有输入均为合成数据。"""
from uuid import uuid4
import pytest
from fastapi import HTTPException
from translation_certificates import classify
from tests.test_chat_participant_access import environment
from tests.test_translation_direction_children import case
from tests.test_document_word_counts import count_client, completed_count


@pytest.mark.parametrize('name,texts,pages,category,count,review', [
    ('身份证', ['居民 身份证','公民身份 号码'], 2, '身份证', 1, False),
    ('无标题', ['公民身份号码','公民身份号码'], 2, '身份证', 2, False),
    ('无标题', ['公民身份号码']*3+['居民身份证'], 4, '身份证', 3, True),
    ('成绩', [''], 1, '成绩单', 1, True),
    ('无标题', ['成 绩\n单'], 1, '成绩单', 1, False),
    ('成绩单', [], 2, '成绩单', 2, True),
    ('毕业证与学位证', [], 1, '毕业证/学位证', 2, True),
    ('无标题', ['学 位证 毕业 证'], 1, '毕业证/学位证', 2, True),
    ('优秀学生', [], 1, '获奖证书', 1, True),
    ('竞赛', [], 1, '获奖证书', 1, True),
    ('获奖', [], 1, '获奖证书', 1, True),
    ('无标题', ['一 等 奖'], 1, '获奖证书', 1, True),
    ('无标题', ['', '奖'], 2, '获奖证书', 2, True),
    ('无标题', ['优秀选手参加比赛'], 1, '其余各类证明文件', 1, True),
    ('无标题', ['成绩单 奖学金'], 1, '成绩单', 1, False),
    ('无标题', ['荣誉 证书'], 1, '获奖证书', 1, False),
    ('无标题', ['荣誉证书 一等奖'], 1, '获奖证书', 1, True),
    ('户口资料', [], 5, '户口簿', 1, True),
    ('无标题', ['常驻人口登记卡'], 4, '户口簿', 1, False),
    ('无标题', ['营业执照'], 3, '营业执照', 3, True),
    ('无标题', ['结婚证 离婚证'], 1, '结婚证/离婚证', 2, True),
    ('离婚证', [], 1, '结婚证/离婚证', 1, False),
    ('出生证', [], 1, '出生证', 1, False),
    ('无标题', ['银行流水'], 2, '银行流水', 2, True),
    ('发票', [], 4, '发票', 4, True),
    ('其他', [], 3, '其余各类证明文件', 1, True),
])
def test_classify(name, texts, pages, category, count, review):
    assert classify(name+'.pdf', texts, pages) == dict(category=category, documents=count, review=review)


def test_filename_and_body_across_sources(count_client, tmp_path):
    import pymupdf
    path = tmp_path/'成绩单.pdf'
    with pymupdf.open() as pdf:
        for _ in range(2):
            pdf.new_page().insert_text((20, 40), 'test')
        pdf.save(path)
    def run(flag):
        return completed_count(count_client, count_client.post('/document-word-count/single-path',
            json={'path':path.name,'certificate':flag}))
    assert run(False)['documents'] == 1
    assert run(True)['documents'] == 2
    assert 'certificate' not in run(False)['files'][0]
    result = completed_count(count_client, count_client.post('/document-word-count/upload',
        files={'files':('毕业证.pdf',path.read_bytes())}, data={'certificate':'true'}))
    assert result['files'][0]['certificate']['category'] == '毕业证/学位证'
    assert result['documents'] == 2 and '_texts' not in result['files'][0]
    (tmp_path/'sample.txt').write_text('公 民 身份 号码',encoding='utf8')
    result = completed_count(count_client, count_client.post('/document-word-count/paths',
        json={'path':'.','relative_paths':['sample.txt'],'certificate':True}))
    assert result['files'][0]['certificate']['category'] == '身份证'


def test_award_body_on_initial_count_and_refresh(count_client, tmp_path):
    from docx import Document
    import pymupdf

    word = tmp_path / '01.docx'
    doc = Document()
    doc.add_paragraph('一等奖')
    doc.save(word)
    pdf = tmp_path / '02.pdf'
    with pymupdf.open() as document:
        document.new_page().insert_text((20, 40), '二等奖', fontname='china-s')
        document.save(pdf)

    def submit(endpoint, **payload):
        return completed_count(count_client, count_client.post(
            '/document-word-count/' + endpoint, **payload))['files']

    expected = {'category': '获奖证书', 'review': True, 'documents': 1}
    assert 'certificate' not in submit('single-path', json={'path': word.name})[0]
    assert submit('single-path', json={'path': word.name, 'certificate': True})[0]['certificate'] == expected
    uploaded = submit('upload', files={'files': (pdf.name, pdf.read_bytes())}, data={'certificate': 'true'})
    assert uploaded[0]['certificate'] == expected
    for refresh in (False, True):
        rows = submit('paths', json={'path': '.', 'relative_paths': [word.name, pdf.name],
                                     'certificate': True, 'refresh': refresh})
        assert [row['certificate'] for row in rows] == [expected, expected]
        assert all('_texts' not in row for row in rows)


def test_original_category_follows_file_when_adding_children(case):
    from models import Client, TranslationProject
    from schemas import ProjectFileCreate, TranslationSubOrderCreate
    from translation_list_projection import child_items, parse_fields, project_items
    from translation_certificate_rates import CLIENT
    from translation_customer_finance import read
    from statement_certificates import refresh

    db, user, crud = case
    client = Client(id=uuid4(), client_code='TEST', client_name=CLIENT, client_short_name=CLIENT)
    root = TranslationProject(id=uuid4(), order_no='TP-261107-973', project_name='流水.pdf',
                              file_type_secondary='成绩单', client_id=client.id, created_by=user.id)
    db.add_all([client, root])
    db.commit()
    file = crud.create_project_file(db, ProjectFileCreate(
        translation_project_id=root.id, file_name=root.order_no, storage_path=r'D:\流水.pdf',
        file_type='证件类', file_type_secondary='银行流水', bank_variant='下载版', uploaded_by=user.id))

    def add(parent=None):
        return crud.create_sub_order(db, TranslationSubOrderCreate(
            parent_project_id=root.id, parent_sub_order_id=parent, sub_project_name='身份证.pdf',
            certificate={'category': '身份证'}, created_by=user.id, preserve_original_file=True))

    second = add()
    root_id, file_id, client_id = root.id, file.id, client.id
    db.expire_all()
    project = crud.get_translation_project(db, root_id)
    first = next(row for row in project.sub_orders if row.sub_order_no.endswith('.001'))
    assert first.certificate['variant'] == '下载版' and second.certificate['category'] == '身份证'
    assert project.project_file_type_level2 is None
    assert crud.get_project_file(db, file_id).file_type_secondary == '银行流水'
    first_id = first.id
    add(first_id)
    db.expunge_all()
    fields = parse_fields('projectFileTypeLevel2')
    projected = project_items(db, crud.get_translation_projects(db, list_fields=fields), fields)
    assert projected[0]['project_file_type_level2'] is None
    db.expunge_all()
    assert crud.get_sub_order(db, first_id).certificate is None
    rows = child_items(db, root_id, 'subProjectName')
    by_id = {item['id']: item['certificate'] for item in rows}
    original = next(item['id'] for item in rows if item['sub_order_no'].endswith('.001.001'))
    assert by_id[first_id] is None and by_id[original]['variant'] == '下载版'
    db.expunge_all()
    item = read(db, root_id)['item']
    branch = next(row for row in item['children'] if row['id'] == str(first_id))
    for summary in (item, branch):
        assert summary['certificate_category'] is None and summary['certificate_applicable'] is False
    assert branch['children'][0]['certificate']['variant'] == '下载版'
    # 未展开的对账单只有上级快照，仍按当前订单层级处理，归档行不改。
    lines = [dict(task_id=str(key), root_id=str(root_id), file_type_secondary='历史') for key in (root_id, first_id)]
    archive = dict(lines[0])
    refresh(db, client_id, dict(boards=[], tasks={
        'active': dict(pending=True, rows=lines), 'archive': dict(rows=[archive])}))
    assert [line['file_type_secondary'] for line in lines] == ['', '']
    assert archive['file_type_secondary'] == '历史'


def test_standalone_order_without_extension_keeps_legacy_category(case):
    from models import Client, TranslationProject
    from translation_certificate_rates import CLIENT, attach_categories

    db, user, _ = case
    client = Client(id=uuid4(), client_code='TEST', client_name=CLIENT, client_short_name=CLIENT)
    root = TranslationProject(id=uuid4(), order_no='TP-261107-974', project_name='单文件',
                              file_type_secondary='成绩单', client_id=client.id, created_by=user.id)
    db.add_all([client, root])
    db.commit()
    target = dict(id=root.id, client_short_name=CLIENT)
    attach_categories(db, [target])
    assert target['certificate_category'] == '成绩单'


def test_saved_types_and_conflict(case):
    from models import Client, TranslationProject, ProjectFile
    from translation_folder_orders import FolderImport, import_folders
    from word_count_schemas import WordCountMatrixPatch
    from word_count_service import patch_word_count_matrix
    db,user,crud = case
    client = Client(id=uuid4(), client_code='TEST', client_name='凯琛留学教育', client_short_name='凯琛留学教育')
    root = TranslationProject(id=uuid4(), order_no='TP-261107-971', project_name='演示.pdf',
                              client_id=client.id, created_by=user.id)
    file = ProjectFile(id=uuid4(), translation_project_id=root.id, file_name='演示.pdf', storage_path=r'D:\演示.pdf')
    db.add_all([client,root,file])
    db.commit()
    payload=FolderImport(parent_project_id=root.id,source_kind='local',root_path=r'D:\资料',
        entries=[dict(relative_path='资料',files=['成绩.pdf'])],
        file_counts=[dict(relative_path='成绩.pdf',values={'documents':1},certificate={'category':'成绩单','review':True})])
    row=import_folders(db,payload,user.id)['created'][0]
    child_id=row.id
    db.expire_all()
    assert crud.get_sub_order(db,child_id).certificate == {'category':'成绩单','review':True}
    change = WordCountMatrixPatch(certificate={'category':'毕业证/学位证','review':True},
        changes=[dict(scope='entity',dimension='company',metric_type='documents',expected_value=1,value=2)])
    patch_word_count_matrix(db,'suborder',child_id,change,updated_by=user.id)
    assert crud.get_sub_order(db,child_id).certificate['category']=='毕业证/学位证'
    with pytest.raises(HTTPException) as exc:
        patch_word_count_matrix(db,'suborder',child_id,change,updated_by=user.id)
    assert exc.value.status_code==409
    db.rollback()
    patch_word_count_matrix(db,'project',root.id,WordCountMatrixPatch(
        certificate={'category':'发票'},project_file_id=file.id),updated_by=user.id)
    assert file.file_type_secondary=='发票' and file.file_type=='证件类'
    with pytest.raises(HTTPException) as exc:
        patch_word_count_matrix(db,'project',root.id,WordCountMatrixPatch(
            certificate={'category':'成绩单'},project_file_id=file.id,expected_category='身份证'),updated_by=user.id)
    assert exc.value.status_code == 409
    db.rollback()
    root.network_file_path = r'D:\新样本.pdf'
    db.delete(file)
    db.commit()
    result = patch_word_count_matrix(db,'project',root.id,WordCountMatrixPatch(
        certificate={'category':'成绩单'},expected_category=None,expected_path=root.network_file_path),updated_by=user.id)
    saved = db.query(ProjectFile).filter_by(translation_project_id=root.id).one()
    assert saved.file_type_secondary == '成绩单' and result['project_file_id'] == saved.id


def test_bank_variant_save_read_conflict_and_clear(case):
    from models import Client, TranslationProject
    from project_bank_variant import load_variants
    from schemas import ProjectFileCreate, ProjectFileUpdate, ProjectFileResponse, TranslationSubOrderUpdate
    from translation_certificate_rates import attach_categories
    from translation_certificates import Certificate
    from translation_folder_orders import FolderImport, import_folders
    from word_count_schemas import WordCountMatrixPatch
    from word_count_service import patch_word_count_matrix

    db, user, crud = case
    client = Client(id=uuid4(), client_code='TEST', client_name='凯琛留学教育', client_short_name='凯琛留学教育')
    root = TranslationProject(id=uuid4(), order_no='TP-261107-972', project_name='流水.pdf',
                              client_id=client.id, created_by=user.id)
    db.add_all([client, root])
    db.commit()
    file = crud.create_project_file(db, ProjectFileCreate(
        translation_project_id=root.id, file_name='流水.pdf', storage_path=r'D:\流水.pdf',
        file_type='证件类', file_type_secondary='银行流水', bank_variant='下载版', uploaded_by=user.id))
    assert ProjectFileResponse.model_validate(file).bank_variant == '下载版'
    assert load_variants(db, [root.id]) == {root.id: '下载版'}
    assert crud.get_project_files_by_project(db, root.id)[0].bank_variant == '下载版'
    assert crud.update_project_file(db, file.id, ProjectFileUpdate(file_format='PDF')).bank_variant == '下载版'
    payload = FolderImport(parent_project_id=root.id, source_kind='local', root_path=r'D:\资料',
        entries=[dict(relative_path='资料', files=['流水.pdf'])],
        file_counts=[dict(relative_path='流水.pdf', values={'documents': 1},
                          certificate={'category': '银行流水', 'variant': '下载版'})])
    # 此处同时检查母、子两份独立文件的流水版本，不将“流水.pdf”替换成目录名。
    child_id = import_folders(db, payload, user.id, update_root=False)['created'][0].id
    db.expire_all()
    assert crud.get_sub_order(db, child_id).certificate['variant'] == '下载版'
    for kind, uid, kwargs in [('project', root.id, dict(project_file_id=file.id)), ('suborder', child_id, {})]:
        req = WordCountMatrixPatch(certificate={'category': '银行流水', 'variant': '柜台打印版'},
                                   expected_variant='下载版', **kwargs)
        patch_word_count_matrix(db, kind, uid, req, updated_by=user.id)
        with pytest.raises(HTTPException) as err:
            patch_word_count_matrix(db, kind, uid, req, updated_by=user.id)
        assert err.value.status_code == 409 and '银行流水版本' in err.value.detail
        db.rollback()
    assert crud.get_project_file(db, file.id).bank_variant == '柜台打印版'
    assert crud.get_sub_order(db, child_id).certificate['variant'] == '柜台打印版'
    parent = dict(id=root.id, client_short_name=client.client_short_name,
                  children=[dict(id=child_id, root_id=root.id)])
    attach_categories(db, [parent])
    assert parent['certificate']['variant'] == parent['children'][0]['certificate']['variant'] == '柜台打印版'
    other = Certificate(category='身份证', variant='下载版')
    assert other.model_dump() == {'category': '身份证', 'review': False}
    crud.update_sub_order(db, child_id, TranslationSubOrderUpdate(certificate=other))
    assert 'variant' not in crud.get_sub_order(db, child_id).certificate
    assert crud.update_project_file(db, file.id, ProjectFileUpdate(file_type_secondary='发票')).bank_variant is None
    assert not load_variants(db, [root.id])
    update = ProjectFileUpdate(file_type_secondary='银行流水', bank_variant='下载版')
    assert crud.update_project_file(db, file.id, update).bank_variant == '下载版'
    assert crud.update_project_file(db, file.id, ProjectFileUpdate(bank_variant=None)).bank_variant is None
    client.client_short_name = '其他客户'
    db.commit()
    assert crud.update_project_file(db, file.id, update).bank_variant is None
    assert not load_variants(db, [root.id])
