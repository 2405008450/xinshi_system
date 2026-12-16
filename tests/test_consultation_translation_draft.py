"""临时订单只使用内存 SQLite；禁止访问业务数据库。"""
from uuid import uuid4
import pytest
from tests.test_chat_participant_access import environment
from tests.test_translation_direction_children import case
from consultation_translation_draft import KEY,normalize,preserve,rows,require_ready,project_values,attach_conversion,mail_values


def test_extraction_mode_keeps_pages_only_data_and_old_drafts_default_full():
    assert normalize({'source_file_name':'旧资料'})['extraction_mode']=='full'
    data=intake(True)
    data[KEY]['extraction_mode']='pages_only'
    data[KEY]['sub_order_details']={'001':{'word_count_matrix':{'company':{'pages':3}}}}
    saved=preserve({},data)
    assert saved[KEY]['extraction_mode']=='pages_only'
    assert saved[KEY]['sub_order_details']['001']['word_count_matrix']['company']=={'pages':3}
    values=project_values(saved)
    assert values['initial_sub_order_details']['001']['word_count_matrix']['company']=={'pages':3}
    assert 'extraction_mode' not in values
    with pytest.raises(ValueError):normalize({'extraction_mode':'invalid'})


def intake(folder=False):
    draft={'source_path':r'D:\资料' if folder else r'D:\原文.pdf','source_file_name':'资料' if folder else '原文.pdf','mode':'folder' if folder else 'single','extracted':True,'customer_type':'企业客户','statement_required':False,'remarks':'补充说明',
           'quotation_draft':{'title':'报价单','items':[{'description':'翻译','language_pair':'中文→英语','quantity':10,'unit':'页','unit_price':20,'currency':'CNY'}],'notes':'报价备注'}}
    if folder:
        draft['folder_import']={'root_path':r'D:\资料','source_kind':'local','entries':[{'relative_path':'资料','files':['a.pdf']},{'relative_path':'资料/二级','files':['b.docx']}]}
        draft['sub_order_details']={'001':{'word_count_matrix':{'company':{'pages':2}}},'002.001':{'word_count_matrix':{'company':{'words':100}}}}
    return {'service_content':'翻译','language_pair':'中文→英语','word_count_matrix':{'company':{'words':100}},'customer_requirement_professional':'专业要求','customer_requirement_special':'特殊要求',KEY:normalize(draft)}


@pytest.mark.parametrize('mode', ['full', 'pages_only'])
def test_single_file_keeps_document_count_without_page_metadata(mode):
    data = intake()
    data[KEY]['extraction_mode'] = mode
    data['word_count_matrix']['company'] = {'documents': 1}
    saved = preserve({}, data)
    assert project_values(saved)['word_count_matrix']['company'] == {'documents': 1}


def test_persist_does_not_create_project_and_cannot_forge_conversion(case):
    from models import TranslationProject
    db,user,crud=case
    from schemas import ConsultationCreate,ConsultationUpdate
    data=intake();data[KEY]['conversion']={'order_no':'伪造'}
    consultation=crud.create_consultation(db,ConsultationCreate(client_short_name='临时客户',client_name='临时客户全称',sub_client_short_name='子客户',sub_client_name='子客户全称',contact_name='联系人',contact_people=[{'name':'联系人','contact_method':''}],consultation_type='笔译项目',consultation_method='email',client_source='邮件',consultation_description='咨询',project_intake=data))
    assert db.query(TranslationProject).count()==0
    assert consultation.project_intake[KEY]['conversion'] is None
    assert consultation.project_intake[KEY]['source_file_name']=='原文.pdf'
    assert consultation.sub_client_id is not None
    assert consultation.sub_client_name=='子客户全称'


def test_folder_and_direction_preview_share_numbers_and_require_leaf_counts():
    data=intake(True);data['language_pair']='中文→英语；中文→法语'
    children=rows(data,'EQ/TP-261201-001')
    assert [row.id for row in children]==['001','001.001','001.002','002','002.001','002.001.001','002.001.002']
    assert require_ready(data)['source_file_name']=='资料'
    data[KEY]['sub_order_details']['002.001']={}
    assert require_ready(data)


def test_conversion_creates_files_counts_quote_and_keeps_immutable_mapping(case):
    from models import Client,Consultation,TranslationProject,ProjectFile
    from schemas import TranslationProjectCreate
    from translation_document_requirements import TranslationProjectDocuments
    db,user,crud=case
    client=Client(id=uuid4(),client_name='客户全称',client_short_name='客户');db.add(client);db.flush()
    data=intake(True)
    data[KEY]['sub_order_details']['001']['word_count_matrix']['company']['documents'] = 1
    data[KEY]['sub_order_details']['002.001']['word_count_matrix']['company']['documents'] = 4
    data[KEY]['sub_order_details']['002.001']['word_count_matrix']['company']['foreign_words'] = 37
    consultation=Consultation(id=uuid4(),consultation_code='EQ-261201-001',client_id=client.id,consultation_type='笔译项目',project_intake=data)
    db.add(consultation);db.flush()
    project=crud.create_translation_project(db,TranslationProjectCreate(**project_values(data),client_id=client.id,consultation_id=consultation.id,created_by=user.id,submission_mode='normal_children',sub_orders_reviewed=True),order_no='TP-261201-101',commit=False)
    attach_conversion(db,consultation,project,user.id);db.commit()
    assert len(project.sub_orders)==3
    counts = {row.sub_order_no.removeprefix(project.order_no + '.'): row.word_count_matrix['company']
              for row in crud.get_sub_orders_by_project(db, project.id)}
    assert {key: value['documents'] for key, value in counts.items()} == {'001': 1, '002': None, '002.001': 4}
    assert {key: value['foreign_words'] for key, value in counts.items()} == {'001': None, '002': None, '002.001': 37}
    assert project.source_file_name=='资料'
    assert project.customer_type=='企业客户'
    assert db.query(ProjectFile).filter_by(translation_project_id=project.id).one().storage_path==r'D:\资料'
    document=db.get(TranslationProjectDocuments,project.id)
    assert document.statement_required is False
    assert document.quotation_data['notes']=='报价备注'
    conversion=consultation.project_intake[KEY]['conversion']
    assert conversion['orders'][1]['temporary_order_no']=='EQ/TP-261201-001.001'
    assert conversion['orders'][1]['order_no']=='TP-261201-101.001'
    assert conversion['converted_at'].endswith('+08:00')
    changed=preserve(consultation.project_intake,{KEY:{'source_file_name':'被改.pdf'}})
    assert changed[KEY]==consultation.project_intake[KEY]
    attach_conversion(db,consultation,project,user.id)
    assert db.query(TranslationProject).count()==1


def test_new_confirm_requires_extraction_and_manual_counts_and_contact():
    from schemas import ConsultationCreate
    from routers.consultations import validate_consultation_required_fields
    data=intake();data[KEY]['extracted']=False;data[KEY]['source_path']='';data[KEY]['customer_type']=None;data['word_count_matrix']={}
    assert require_ready(data)
    data[KEY]['source_file_name']=''
    with pytest.raises(ValueError,match='项目名称'):require_ready(data)
    missing=ConsultationCreate(client_short_name='客户',consultation_type='笔译项目',consultation_method='email',client_source='邮件',consultation_description='需求')
    with pytest.raises(ValueError,match='联系人'):validate_consultation_required_fields(missing)
    validate_consultation_required_fields(missing.model_copy(update={'contact_people':[{'name':'联系人','contact_method':''}]}))


@pytest.mark.parametrize('folder,expected', [(True, 2), (False, 0)])
def test_confirmation_preview_counts_temporary_children(case, monkeypatch, folder, expected):
    from routers import consultations
    db, user, _ = case
    data = intake(folder)
    if folder:
        draft = data[KEY]
        draft['source_file_name'] = '1. 原文'
        draft['source_path'] = draft['folder_import']['root_path'] = r'D:\1. 原文'
        draft['folder_import']['entries'] = [{'relative_path':'1. 原文','files':['001.docx','002.docx']}]
        draft['sub_order_details'] = {}
    monkeypatch.setattr(consultations, 'generate_order_no', lambda db: 'TP-261215-021')
    request = consultations.ConsultationConfirmationPreviewRequest(
        consultation_type='笔译项目', client_short_name='客户', project_intake=data)
    preview = consultations._confirmation_preview_values(db, request, user)
    assert preview['project_name'] == ('1. 原文' if folder else '原文.pdf')
    assert preview['sub_order_count'] == expected


def test_preview_contains_subclient_path_quote_hierarchy(case):
    from models import Client,SubClient
    db,user,crud=case
    client=Client(id=uuid4(),client_name='客户',client_short_name='客户');db.add(client);db.flush()
    sub=SubClient(id=uuid4(),parent_client_id=client.id,sub_client_code='SC-001',client_name='子客户全称',client_short_name='子客户');db.add(sub);db.flush()
    data=intake(True)
    values=mail_values(db,data,sub_client_id=sub.id)
    assert values['sub_client_code']=='SC-001'
    assert values['original_storage_path']==r'D:\资料'
    assert values['quotation_draft']['notes']=='报价备注'
    assert values['sub_order_hierarchy']==[{'level':1,'orders':2,'files':1},{'level':2,'orders':1,'files':1}]
    from business_mail_service import build_preview
    preview=build_preview(db,'translation',source={**data,**values,'order_no':'TP-261201-001','project_name':'资料','client_short_name':'客户'},current_user=user)
    for content in ['SC-001',r'D:\资料','报价备注','200.00','一级子订单','补充说明','专业要求','不需要']:
        assert content in preview['body']


@pytest.mark.parametrize('folder,expected_count', [(True, 3), (False, 0)])
def test_confirmation_preview_matches_converted_orders(case, monkeypatch, folder, expected_count):
    from models import Client, Consultation
    from routers.consultations import (
        ConsultationConfirmationFields, ConsultationConfirmationPreviewRequest,
        _confirmation_preview_values, _confirm_consultation_project,
    )
    db, user, _ = case
    data = intake(folder)
    if folder:
        draft = data[KEY]
        draft['source_file_name'] = '1. 原文'
        draft['source_path'] = draft['folder_import']['root_path'] = r'D:\1. 原文'
        for entry in draft['folder_import']['entries']:
            entry['relative_path'] = entry['relative_path'].replace('资料', '1. 原文')
    client = Client(id=uuid4(), client_name='客户', client_short_name='客户')
    consultation = Consultation(id=uuid4(), consultation_code='EQ-261201-003', client_id=client.id,
                                consultation_type='笔译项目', contact_name='联系人', project_intake=data)
    db.add_all([client, consultation])
    db.flush()
    monkeypatch.setattr('routers.consultations.generate_order_no', lambda _: 'TP-261201-103')
    request = ConsultationConfirmationPreviewRequest(
        consultation_id=consultation.id, consultation_type='笔译项目', project_intake=data,
    )
    preview = _confirmation_preview_values(db, request, user)
    assert preview['project_name'] == data[KEY]['source_file_name']
    assert preview['sub_order_count'] == expected_count
    fields = ConsultationConfirmationFields(expected_order_no=preview['order_no'], project_intake=data)
    project, _ = _confirm_consultation_project(db, consultation, fields, user.id)
    assert project.source_file_name == preview['project_name']
    assert len(project.sub_orders) == expected_count
    assert all(child.sub_project_name != project.source_file_name for child in project.sub_orders)


def test_confirmation_converts_once_and_retry_does_not_overwrite_project(case,monkeypatch):
    from models import Client,Consultation,TranslationProject
    from routers.consultations import _confirm_consultation_project,ConsultationConfirmationFields
    db,user,crud=case
    client=Client(id=uuid4(),client_name='客户',client_short_name='客户');db.add(client);db.flush()
    data=intake()
    data['word_count_matrix']['company']['foreign_words'] = 18
    consultation=Consultation(id=uuid4(),consultation_code='EQ-261201-002',client_id=client.id,consultation_type='笔译项目',contact_name='联系人',project_intake=data)
    db.add(consultation);db.flush()
    monkeypatch.setattr('routers.consultations._confirmation_preview_values',lambda *args,**kwargs:{'project_type':'translation','order_no':'TP-261201-102','project_name':'原文.pdf','client_short_name':'客户','manager_contact':None,'email_subject_preview':'TP-261201-102，客户，中译英'})
    fields=ConsultationConfirmationFields(expected_order_no='TP-261201-102',project_intake=data)
    project,_=_confirm_consultation_project(db,consultation,fields,user.id)
    db.commit()
    assert project.source_file_name=='原文.pdf'
    assert crud.get_translation_project(db, project.id).word_count_matrix['company']['foreign_words'] == 18
    assert consultation.project_intake[KEY]['conversion']['order_no']=='TP-261201-102'
    project.customer_requirement_professional='正式项目后续修改';db.commit()
    repeated,_=_confirm_consultation_project(db,consultation,fields,user.id)
    assert repeated.id==project.id
    assert repeated.customer_requirement_professional=='正式项目后续修改'
    assert db.query(TranslationProject).count()==1
    from routers.consultations import CreateConfirmedConsultationRequest,create_confirmed_consultation
    from consultation_work_report import mark_pending
    mark_pending(consultation, user)
    consultation.idempotency_key='consultation-retry-key';db.commit()
    monkeypatch.setattr('routers.consultations._send_confirmation_deliveries',lambda *args:(None,None,[]))
    body=CreateConfirmedConsultationRequest(consultation={'client_id':str(client.id),'contact_name':'联系人','consultation_type':'笔译项目','consultation_method':'email','client_source':'邮件','consultation_description':'需求'},confirmation=fields)
    result=create_confirmed_consultation(body,db,user,idempotency_key='consultation-retry-key')
    assert result['project_id']==project.id
    assert db.query(TranslationProject).count()==1


def test_invalid_child_details_roll_back_entire_conversion(case):
    from models import TranslationProject,TranslationSubOrder,Client
    from schemas import TranslationProjectCreate
    db,user,crud=case
    client=Client(id=uuid4(),client_name='客户',client_short_name='客户');db.add(client);db.commit()
    data=intake(True);data[KEY]['sub_order_details']['999']={'remarks':'不存在的子订单'}
    with pytest.raises(ValueError,match='不匹配'):
        crud.create_translation_project(db,TranslationProjectCreate(**project_values(data),client_id=client.id,created_by=user.id),order_no='TP-261201-103',commit=False)
    db.rollback()
    assert db.query(TranslationProject).count()==0
    assert db.query(TranslationSubOrder).count()==0


def test_delivery_failure_is_not_reported_as_project_creation_failure(monkeypatch):
    from types import SimpleNamespace
    from routers.consultations import _send_confirmation_deliveries,ConsultationConfirmationFields
    errors=[]
    db=SimpleNamespace(rollback=lambda:errors.append('rollback'))
    monkeypatch.setattr('routers.consultations._send_confirmation_mail',lambda *args:(_ for _ in ()).throw(RuntimeError('mail unavailable')))
    monkeypatch.setattr('translation_chat_delivery.send',lambda *args:(_ for _ in ()).throw(RuntimeError('chat unavailable')))
    fields=ConsultationConfirmationFields(expected_order_no='TP-261201-001',send_project_chat=True,chat_request_key=uuid4())
    mail,chat,messages=_send_confirmation_deliveries(db,None,SimpleNamespace(id=uuid4()),{},fields,None)
    assert mail is None and chat is None
    assert len(messages)==2 and all('项目已生成' in value for value in messages)


def test_confirmation_deliveries_sends_chat_when_mail_id_is_uuid_or_str(monkeypatch):
    from types import SimpleNamespace
    from uuid import UUID
    from routers.consultations import _send_confirmation_deliveries,ConsultationConfirmationFields
    for raw_type in ('uuid', 'str'):
        mail_uuid=uuid4()
        project_uuid=uuid4()
        request_key=uuid4()
        captured={}
        db=SimpleNamespace(rollback=lambda:captured.setdefault('rollback',True))
        monkeypatch.setattr(
            'routers.consultations._send_confirmation_mail',
            lambda *args, mid=(mail_uuid if raw_type=='uuid' else str(mail_uuid)): {'id':mid,'status':'sent'},
        )
        def fake_send(_db,_actor,project_id,chat_key,audience,mail_id):
            captured.update(project_id=project_id,chat_key=chat_key,audience=audience,mail_id=mail_id)
            return {'room_id':'room-1','mail_count':1,'chat_count':1,'warnings':[]}
        monkeypatch.setattr('translation_chat_delivery.send',fake_send)
        fields=ConsultationConfirmationFields(
            expected_order_no='TP-261201-001',
            send_project_chat=True,
            chat_request_key=request_key,
            chat_audience=['user:u1'],
        )
        mail,chat,messages=_send_confirmation_deliveries(
            db,None,SimpleNamespace(id=project_uuid),{'project_type':'translation'},fields,None)
        assert messages==[]
        assert mail['status']=='sent'
        assert chat['room_id']=='room-1'
        assert captured['project_id']==project_uuid
        assert captured['chat_key']==request_key
        assert captured['audience']==['user:u1']
        assert isinstance(captured['mail_id'], UUID) and captured['mail_id']==mail_uuid
        assert 'rollback' not in captured


def test_manual_project_name_without_optional_fields_can_create_and_send(case):
    from models import Client,Consultation,ProjectFile
    from routers.consultations import _confirm_consultation_project,ConsultationConfirmationFields
    from translation_project_submission import mail_policy
    db,user,crud=case
    client=Client(id=uuid4(),client_name='客户',client_short_name='客户');db.add(client);db.flush()
    data={'service_content':'翻译','language_pair':'中文→英语',KEY:normalize({'source_file_name':'人工项目名称'})}
    c=Consultation(id=uuid4(),consultation_code='EQ-261201-009',client_id=client.id,consultation_type='笔译项目',contact_name='联系人',project_intake=data)
    db.add(c);db.flush()
    from schemas import TranslationProjectCreate
    project=crud.create_translation_project(db,TranslationProjectCreate(**project_values(data),client_id=client.id,consultation_id=c.id,created_by=user.id,submission_mode='draft'),order_no='TP-261201-109',commit=False,folder_root=True)
    attach_conversion(db,c,project,user.id);db.commit()
    assert project.source_file_name=='人工项目名称'
    assert not db.query(ProjectFile).filter_by(translation_project_id=project.id).first()
    assert mail_policy(db,project)==(False,'')

def test_folder_requires_two_physical_files_even_with_multiple_directions():
    data=intake(True);data['language_pair']='中文→英语；中文→法语'
    data[KEY]['folder_import']['entries']=data[KEY]['folder_import']['entries'][:1]
    with pytest.raises(ValueError,match='至少两个文件名'):require_ready(data)
