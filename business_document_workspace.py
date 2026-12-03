"""三类项目单据工作区：读取账单进度，按修订号调整对账单需求。"""
from copy import deepcopy
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Query
from pydantic import BaseModel,Field
from database import get_db
from routers.auth import get_current_user

router=APIRouter(prefix='/document-workspace',tags=['项目单据工作区'])
Module=Literal['interpretation','annotation','recruitment']


@router.get('/{module}/progress')
def progress(module:Module,client_ids:list[UUID]=Query(...),db=Depends(get_db),user=Depends(get_current_user)):
    import interpretation_customer_finance as oral
    oral.permission(db,user,'project')
    if len(client_ids)>1000:raise HTTPException(422,'一次最多读取1000个客户')
    rows=db.query(oral.InterpretationCustomerFinance).filter(oral.InterpretationCustomerFinance.client_id.in_(client_ids)).all()
    result=[]
    for row in rows:
        workspace=row.payload.get('_oral_workspace') or {}
        for board in workspace.get('boards',[]):
            if not board.get('group','').startswith(module+':'):continue
            result.append(dict(client_id=str(row.client_id),id=board['id'],mode=board['group'].split(':')[1],months=board['months'],status=board['status'],project_ids=sorted({line['root_id'] for line in board['statement']['rows']})))
    return {'documents':result}


class RequirementWrite(BaseModel):
    project_ids:list[UUID]=Field(min_length=1,max_length=500)
    revisions:dict[str,int]
    required:bool


@router.patch('/{module}/statement-requirements')
def requirements(module:Module,data:RequirementWrite,db=Depends(get_db),user=Depends(get_current_user)):
    import interpretation_customer_finance as oral
    import project_customer_finance as source
    import business_finance as business
    from interpretation_models import InterpretationProject
    from models import Client
    oral.permission(db,user,'project',True)
    ids=set(data.project_ids)
    if len(ids)!=len(data.project_ids) or set(data.revisions)!={str(uid) for uid in ids}:raise HTTPException(422,'项目和修订号必须一一对应')
    Model=InterpretationProject if module=='interpretation' else source.MODELS[module]
    projects=db.query(Model).filter(Model.id.in_(ids)).order_by(Model.id).all()
    if len(projects)!=len(ids):raise HTTPException(404,'部分项目不存在')
    clients={project.client_id or (project.sub_client.parent_client_id if project.sub_client else None) for project in projects}-{None}
    db.query(Client).filter(Client.id.in_(clients)).order_by(Client.id).with_for_update().all()
    db.query(Model).filter(Model.id.in_(ids)).order_by(Model.id).with_for_update().all()
    plans=[]
    for project in projects:
        row=oral.record(db,'project',project.id) if module=='interpretation' else business.record(db,module,project.id)
        if data.revisions[str(project.id)]!=(row.revision if row else 0):raise HTTPException(409,'项目财务已变化，请重新加载后调整')
        payload=deepcopy(row.payload if row else oral.FinanceWrite(revision=0).model_dump(mode='json',exclude={'revision','update_library','library_revision','sync_confirmed'}))
        before=deepcopy(payload);payload.setdefault('settlement',{})['statement_required']=data.required
        plans.append((project,row,before,payload))
    for project,row,before,payload in plans:
        if module=='interpretation':
            from customer_finance_sync import store_oral
            from interpretation_settlement_settings import sync_project
            store_oral(db,user,'project',project.id,payload,row)
            sync_project(db,user,project,before,payload)
        else:business.append(db,module,project,payload,user)
    db.commit()
    return {'updated':len(plans),'required':data.required}
