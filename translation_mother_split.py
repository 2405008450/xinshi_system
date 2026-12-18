"""首次手工补充子订单时，将原单文件母订单保留为第一个子订单。"""
from uuid import UUID
from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, Uuid, inspect
from sqlalchemy.orm import Mapped, mapped_column
from fastapi.encoders import jsonable_encoder
from models import Base, TranslationProject, TranslationSubOrder, ProjectFile
from annotation_progress_time import business_now, business_datetime


class TranslationMotherSplit(Base):
    __tablename__='translation_mother_split'
    project_id:Mapped[UUID]=mapped_column(Uuid,ForeignKey('translation_project.id',ondelete='CASCADE'),primary_key=True)
    first_sub_order_id:Mapped[UUID|None]=mapped_column(Uuid,ForeignKey('translation_sub_order.id',ondelete='SET NULL'),unique=True)
    original_information:Mapped[dict]=mapped_column(JSON,nullable=False)
    needs_review:Mapped[bool]=mapped_column(Boolean,nullable=False,default=True)
    actor_id:Mapped[UUID|None]=mapped_column(Uuid,ForeignKey('app_user.id',ondelete='SET NULL'))
    created_at=mapped_column(DateTime(timezone=True),nullable=False,default=business_now)
    reviewed_by=mapped_column(Uuid,ForeignKey('app_user.id',ondelete='SET NULL'))
    reviewed_at=mapped_column(DateTime(timezone=True))


def ready(db):
    return inspect(db.connection()).has_table(TranslationMotherSplit.__tablename__)


def attach(db,projects=(),children=()):
    owners={row.id for row in projects}|{row.parent_project_id for row in children}
    if not owners or not ready(db):return
    records={row.project_id:row for row in db.query(TranslationMotherSplit).filter(TranslationMotherSplit.project_id.in_(owners))}
    first_ids={row.first_sub_order_id for row in records.values() if row.first_sub_order_id}
    first_orders={row.id:row for row in db.query(TranslationSubOrder).filter(TranslationSubOrder.id.in_(first_ids))} if first_ids else {}
    for owner in [*projects,*children]:
        record=records.get(owner.id if isinstance(owner,TranslationProject) else owner.parent_project_id)
        first=first_orders.get(record.first_sub_order_id) if record else None
        owner.mother_split_review=None if not record else {
            'required':record.needs_review,'first_sub_order_id':str(record.first_sub_order_id) if record.first_sub_order_id else None,
            'first_sub_order_no':first.sub_order_no if first else None,
            'first_sub_order_name':first.sub_project_name if first else None,
            'original_name':record.original_information.get('source_file_name') or record.original_information.get('project_name'),
            'created_at':business_datetime(record.created_at).isoformat(),
        }
        if record and isinstance(owner,TranslationSubOrder) and owner.id==record.first_sub_order_id:
            owner.original_project_information=record.original_information


def preserve_original(db,root,actor,*,existing_child=None,original_matrix=None):
    """调用方持有母订单行锁；默认仅首次补单时复制，指定已有002可补拆历史原单。"""
    from translation_file_name_rules import normalize_single_file_name
    from schemas import TranslationSubOrderCreate, TranslationSubOrderChargeItemInput
    from crud import _create_sub_order_in_transaction, get_translation_project
    from word_count_service import hierarchy_matrix
    from translation_order_inheritance import TranslationOrderInheritance, FIELDS, values
    name=root.source_file_name or root.project_name
    try:name=normalize_single_file_name(name)
    except ValueError:return None
    children=db.query(TranslationSubOrder).filter_by(parent_project_id=root.id).all()
    if children:
        if existing_child is None:return None
        if len(children)!=1 or children[0].id!=existing_child.id or existing_child.sub_order_no!=root.order_no+'.002' or original_matrix is None:
            raise ValueError('补拆原母订单时必须仅有一个已调整为002的子订单，并提供原单独立工作量')
    elif existing_child is not None:
        raise ValueError('待调整的子订单不存在')
    if not ready(db):raise ValueError('母订单转子订单记录表尚未初始化')
    if db.get(TranslationMotherSplit,root.id):return None
    root=get_translation_project(db,root.id)
    hierarchy_matrix(db,'project',root)
    if original_matrix is not None:
        from copy import deepcopy
        # 已有子订单时，界面上的母订单工作量可能已是汇总值，必须使用原单独立值。
        root.word_count_matrix=deepcopy(original_matrix)
    excluded={'id','order_no','client_id','sub_client_id','customer_order_no','customer_reception_time','consultation_id','created_at','updated_at','created_by','idempotency_key'}
    encode=lambda value:jsonable_encoder(value,custom_encoder={datetime:lambda moment:business_datetime(moment).isoformat()})
    snapshot=encode({col.key:getattr(root,col.key,None) for col in root.__table__.columns if col.key not in excluded})
    snapshot['word_count_matrix']=jsonable_encoder(root.word_count_matrix)
    for key in ('role_assignments','project_manager_name','project_specialist_name','project_assistant_name','layout_specialist_name','assigned_translators','translator_name'):
        if hasattr(root,key):snapshot[key]=encode(getattr(root,key))
    snapshot['project_files']=[jsonable_encoder({col.key:getattr(row,col.key,None) for col in row.__table__.columns if col.key not in {'id','translation_project_id','uploaded_by','created_at'}}) for row in db.query(ProjectFile).filter_by(translation_project_id=root.id)]
    snapshot['customer_charge_items']=[jsonable_encoder(TranslationSubOrderChargeItemInput.model_validate(row,from_attributes=True).model_dump(exclude={'id'})) for row in root.customer_charge_items]
    data={key:getattr(root,key,None) for key in TranslationSubOrderCreate.model_fields if hasattr(root,key) and key not in {'sub_order_no','parent_project_id','parent_sub_order_id','folder_info','created_by','customer_charge_items'}}
    from translation_certificate_rates import CLIENT, legacy_project_category
    if (root.client_short_name or '').strip() == CLIENT:
        # 原单分类存在项目文件上，不能把“文本类型”或这次补充文件的分类当作原文件分类。
        files = snapshot['project_files']
        file = next((row for row in files if (row.get('file_name') or '').strip().casefold() == name.casefold()), None)
        if not file and len(files) == 1 and files[0].get('file_name') in (root.order_no, '项目文件', '', None):
            file = files[0]
        category = root.file_type_secondary if not files else None
        if file and file.get('file_type') == '证件类':
            category = file.get('file_type_secondary')
        category = legacy_project_category({'出生证明': '出生证', '户口本': '户口簿'}.get(category, category))
        if category:
            from translation_certificate_review import pending_projects
            pending = pending_projects(db, [root.id])[root.id]
            data['certificate'] = pending if pending.get('category') == category else {'category': category}
            if category == '银行流水':
                from project_bank_variant import load_variants
                data['certificate']['variant'] = load_variants(db, [root.id]).get(root.id)
    from translation_simple_requirement_counts import without_additions
    data.update(parent_project_id=root.id,sub_order_no=root.order_no+'.001',sub_project_name=name,status=root.project_status,created_by=actor,word_count_matrix=without_additions(db,root,root.word_count_matrix),customer_charge_items=snapshot['customer_charge_items'])
    child=_create_sub_order_in_transaction(db,TranslationSubOrderCreate(**data))
    # 原文件信息固定保存，后续修改母订单不会覆盖这一份原始内容。
    state=db.get(TranslationOrderInheritance,child.id)
    if state:state.overrides={**(state.overrides or {}),**values(root)}
    stem=name.rpartition('.')[0]
    root.source_file_name=stem;root.project_name=stem
    db.add(TranslationMotherSplit(project_id=root.id,first_sub_order_id=child.id,original_information=snapshot,actor_id=actor))
    db.flush()
    return child


def review(db,root,actor):
    if not ready(db):return
    record=db.get(TranslationMotherSplit,root.id)
    if record and record.needs_review:
        record.needs_review=False;record.reviewed_by=actor;record.reviewed_at=business_now()


def preserve_parent_file(db, root, parent_id, actor):
    """小量新增下级订单时，原文件先占用直属 .001；调用方持有母订单行锁。"""
    from schemas import TranslationSubOrderCreate, TranslationSubOrderChargeItemInput
    from crud import _create_sub_order_in_transaction, get_sub_order
    from translation_file_name_rules import normalize_single_file_name
    from translation_order_inheritance import TranslationOrderInheritance, values
    parent = db.query(TranslationSubOrder).filter_by(id=parent_id, parent_project_id=root.id).first()
    if not parent:
        raise ValueError('上级子订单不存在或不属于本项目')
    try:
        name = normalize_single_file_name(parent.sub_project_name)
    except ValueError:
        return None
    prefix = parent.sub_order_no + '.'
    if db.query(TranslationSubOrder.id).filter(
        TranslationSubOrder.parent_project_id == root.id,
        TranslationSubOrder.sub_order_no.startswith(prefix),
    ).first():
        return None
    parent = get_sub_order(db, parent.id)
    data = {key: getattr(parent, key) for key in TranslationSubOrderCreate.model_fields
            if hasattr(parent, key) and key not in {'sub_order_no', 'folder_info', 'customer_charge_items', 'created_by'}}
    data.update(parent_sub_order_id=parent.id, sub_order_no=prefix + '001', sub_project_name=name,
                created_by=actor, preserve_original_file=False,
                customer_charge_items=[TranslationSubOrderChargeItemInput.model_validate(item, from_attributes=True)
                                       for item in parent.customer_charge_items])
    child = _create_sub_order_in_transaction(db, TranslationSubOrderCreate(**data))
    state = db.get(TranslationOrderInheritance, child.id)
    if state:
        state.overrides = {**(state.overrides or {}), **values(parent)}
    parent.sub_project_name = name.rpartition('.')[0]
    db.flush()
    return {'parent_sub_order_id': str(parent.id), 'parent_order_no': parent.sub_order_no,
            'original_name': name, 'first_sub_order_no': child.sub_order_no}
