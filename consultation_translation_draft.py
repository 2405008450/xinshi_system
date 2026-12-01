"""咨询笔译临时订单只存咨询 JSON；确认后在同一事务转换，保留编号映射。"""
from collections import defaultdict
from types import SimpleNamespace
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from typing import Literal
from annotation_progress_time import business_now
from word_count_schemas import WordCountCreateMatrix

KEY = 'translation_draft'
PREPARE_MESSAGE = '请先返回新咨询新增/编辑窗口，填写原文路径并提取文件名和工作量；核对提取结果，补齐未能自动统计的内容后，再确认建项。'


class Draft(BaseModel):
    model_config = ConfigDict(extra='forbid')
    version: Literal[1] = 1
    mode: Literal['single','folder'] = 'single'
    source_path: str = Field(default='',max_length=2000)
    source_file_name: str = Field(default='',max_length=255)
    extracted: bool = False
    folder_import: dict | None = None
    sub_order_details: dict[str,dict] = Field(default_factory=dict,max_length=5000)
    customer_type: Literal['个人客户','企业客户','行政/事业单位','社会团体','国际组织','NGO'] | None = None
    statement_required: bool = True
    statement_explicit: bool = False
    quotation_draft: dict | None = None
    remarks: str = Field(default='',max_length=20000)
    conversion: dict | None = None


def normalize(value):
    if value is None:return None
    try:
        data=Draft.model_validate(value).model_dump(mode='json')
        if data['folder_import']:
            from translation_folder_orders import FolderDraft,normalized_entries
            plan=FolderDraft.model_validate(data['folder_import'])
            normalized_entries(plan.entries)
            data['folder_import']=plan.model_dump(mode='json')
        from translation_project_submission import validate_initial_details
        data['sub_order_details']={key:row.model_dump(mode='json',exclude_unset=True) for key,row in validate_initial_details(data['sub_order_details']).items()}
        if data['quotation_draft']:
            from translation_document_requirements import QuotationDraft
            data['quotation_draft']=QuotationDraft.model_validate(data['quotation_draft']).model_dump(mode='json')
        return data
    except (ValidationError,ValueError) as exc:
        raise ValueError('笔译临时订单资料有误，请检查文件名称、层级、工作量及报价内容') from exc


def preserve(existing,incoming):
    """转换标记由服务器维护；转换后仍可查阅当时的原始临时订单。"""
    result=dict(incoming or {})
    old=(existing or {}).get(KEY)
    if old and old.get('conversion'):
        result[KEY]=old
    elif KEY in result:
        result[KEY]=normalize(result[KEY])
        if result[KEY]:result[KEY]['conversion']=None
    return result


def temporary_number(code):
    return 'EQ/TP-'+str(code or '').removeprefix('EQ-') if code else '咨询编号生成后显示'


def rows(intake,number='临时订单'):
    """与笔译目录预览采用同一顺序，空目录跳过，方向追加一个层级。"""
    from language_catalog import normalize_language_pairs
    from translation_folder_orders import FolderDraft,normalized_entries
    from translation_file_name_rules import normalize_single_file_name
    draft=intake.get(KEY) or {}
    details=draft.get('sub_order_details') or {}
    root_pairs=normalize_language_pairs(intake.get('language_pair')) or ''
    result=[]
    def add(suffix,name,folder=False,pairs=root_pairs,matrix=None):
        own=details.get(suffix,{})
        pairs=normalize_language_pairs(own.get('language_pair') or pairs) or ''
        row=SimpleNamespace(id=suffix,sub_order_no=number+'.'+suffix,sub_project_name=name,folder_info={'temporary':True} if folder else None,
            language_pair=pairs,word_count_matrix=own.get('word_count_matrix') or matrix or (intake.get('word_count_matrix') if not draft.get('folder_import') else {}) or {})
        result.append(row)
        directions=[pair for pair in pairs.split('；') if pair]
        if not folder and len(directions)>1:
            if suffix.count('.')>=4:raise ValueError('第五级方向子订单只能选择一个翻译方向')
            for index,pair in enumerate(directions,1):add(suffix+'.'+f'{index:03d}',name,pairs=pair,matrix=row.word_count_matrix)
        return row
    if draft.get('folder_import'):
        entries=normalized_entries(FolderDraft.model_validate(draft['folder_import']).entries)
        root=next(path for path in entries if '/' not in path)
        numbers={root:''};counts=defaultdict(int)
        def next_suffix(parent):
            counts[parent]+=1
            return '.'.join(filter(None,[parent,f'{counts[parent]:03d}']))
        for path,files in sorted(entries.items(),key=lambda item:(len(item[0].split('/')),item[0])):
            if not any(names for key,names in entries.items() if key==path or key.startswith(path+'/')):continue
            parent=numbers.get(path,'')
            if path!=root:
                parent=next_suffix(numbers[path.rsplit('/',1)[0]])
                numbers[path]=parent;add(parent,path.rsplit('/',1)[-1],True)
            for name in files:add(next_suffix(parent),name)
    elif len(root_pairs.split('；'))>1:
        for index,pair in enumerate(root_pairs.split('；'),1):add(f'{index:03d}',draft.get('source_file_name') or '',pairs=pair)
    return result


def require_ready(intake):
    from translation_file_name_rules import normalize_single_file_name
    draft=normalize((intake or {}).get(KEY))
    if not draft or not draft['source_path'].strip() or not draft['source_file_name'].strip() or not draft['extracted']:
        raise ValueError(PREPARE_MESSAGE)
    if draft['mode']=='folder' and not draft['folder_import']:raise ValueError(PREPARE_MESSAGE)
    if draft['folder_import']:
        from translation_folder_orders import folder_root_name
        if draft['folder_import']['root_path'].rstrip('\\/')!=draft['source_path'].rstrip('\\/') or folder_root_name(draft['source_path'])!=draft['source_file_name']:
            raise ValueError('原文路径与已提取的根文件夹不一致，请重新读取路径')
    if draft['mode']=='single':normalize_single_file_name(draft['source_file_name'])
    if not draft['customer_type']:raise ValueError('请先在新咨询新增/编辑窗口选择客户类型')
    matrix=WordCountCreateMatrix.model_validate(intake.get('word_count_matrix') or {}).model_dump()
    children=rows({**intake,KEY:draft})
    parents={row.sub_order_no.rsplit('.',1)[0] for row in children}
    matrices=[row.word_count_matrix for row in children if row.sub_order_no not in parents] if children else [matrix]
    if not matrices or any(not any(value is not None for values in metric.values() if isinstance(values,dict) for value in values.values()) for metric in matrices):
        raise ValueError('请先在新咨询新增/编辑窗口补齐每个文件的工作量，自动提取失败的项目可人工填写后再建项')
    return draft


def project_values(intake):
    draft=require_ready(intake)
    values={'source_file_name':draft['source_file_name'],'project_name':draft['source_file_name'],
        'network_file_path':draft['source_path'],'customer_type':draft['customer_type'],
        'statement_required':draft['statement_required'],'quotation_draft':draft['quotation_draft'],
        'remarks':draft['remarks'],'word_count_matrix':intake.get('word_count_matrix') or {},
        'initial_sub_order_details':draft['sub_order_details']}
    for key in ('service_content','language_pair','customer_deadline_time','file_type_secondary','priority','customer_requirement_professional','customer_requirement_special'):
        if key in intake:values[key]=intake[key]
    if draft['folder_import']:values['initial_folder_import']=draft['folder_import']
    return values


def attach_conversion(db,consultation,project,actor):
    from models import ProjectFile,TranslationSubOrder
    draft=(consultation.project_intake or {}).get(KEY)
    if not draft or draft.get('conversion'):return
    if not db.query(ProjectFile.id).filter_by(translation_project_id=project.id).first():
        db.add(ProjectFile(translation_project_id=project.id,file_name=draft['source_file_name'],storage_path=draft['source_path'],uploaded_by=actor))
    db.flush()
    root_number=temporary_number(consultation.consultation_code)
    mapping=[{'temporary_order_no':root_number,'order_no':project.order_no,'project_name':project.source_file_name}]
    for child in db.query(TranslationSubOrder).filter_by(parent_project_id=project.id).order_by(TranslationSubOrder.sub_order_no):
        mapping.append({'temporary_order_no':root_number+child.sub_order_no[len(project.order_no):], 'order_no':child.sub_order_no,'project_name':child.sub_project_name})
    conversion={'project_id':str(project.id),'order_no':project.order_no,'converted_at':business_now().isoformat(),'orders':mapping}
    consultation.project_intake={**consultation.project_intake,KEY:{**draft,'conversion':conversion}}


def mail_values(db,intake,*,sub_client_id=None):
    from models import SubClient
    from translation_order_inheritance import hierarchy_summary
    draft=(intake or {}).get(KEY) or {}
    values={'source_file_name':draft.get('source_file_name'),'original_storage_path':draft.get('source_path'),
        'quotation_draft':draft.get('quotation_draft'),'remarks':draft.get('remarks'),
        'customer_type':draft.get('customer_type'),'statement_required':draft.get('statement_required')}
    children=rows(intake)
    values.update(sub_order_count=len(children),sub_order_hierarchy=hierarchy_summary(children))
    sub=db.get(SubClient,sub_client_id) if sub_client_id else None
    if sub:values.update(sub_client_code=sub.sub_client_code,sub_client_name=sub.client_name,sub_client_short_name=sub.client_short_name)
    return values
