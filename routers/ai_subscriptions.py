from uuid import UUID

from fastapi import APIRouter, Depends

import ai_subscriptions as service
import ai_api_usage as apis
from database import get_db
from routers.auth import get_current_user

router = APIRouter(prefix='/ai-subscriptions', tags=['ai_subscriptions'])


@router.get('/accounts')
def listing(db=Depends(get_db), user=Depends(get_current_user)):
    return service.list_accounts(db, user)


@router.post('/accounts')
def create(data: service.AccountWrite, db=Depends(get_db), user=Depends(get_current_user)):
    return service.create_account(db, user, data)


@router.put('/accounts/{account_id}')
def update(account_id: UUID, data: service.AccountUpdate, db=Depends(get_db), user=Depends(get_current_user)):
    return service.update_account(db, user, account_id, data)


@router.delete('/accounts/{account_id}')
def delete(account_id: UUID, revision: int, db=Depends(get_db), user=Depends(get_current_user)):
    return service.delete_account(db, user, account_id, revision)


@router.get('/accounts/{account_id}/password')
def password(account_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    return service.reveal_password(db, user, account_id)


@router.get('/charges')
def charges(start: str, end: str, db=Depends(get_db), user=Depends(get_current_user)):
    return service.list_charges(db, user, start, end)


@router.post('/charges/expected')
def record_expected(data: service.ChargeBatch, db=Depends(get_db), user=Depends(get_current_user)):
    return service.record_expected(db, user, data)


@router.get('/accounts/{account_id}/history')
def history(account_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    return service.history(db, user, account_id)


@router.post('/accounts/{account_id}/bills')
def create_bill(account_id: UUID, data: service.BillWrite, db=Depends(get_db), user=Depends(get_current_user)):
    return service.create_bill(db, user, account_id, data)


@router.post('/accounts/{account_id}/bills/batch')
def create_bills(account_id: UUID, data: service.BillBatch, db=Depends(get_db), user=Depends(get_current_user)):
    return service.create_bills(db, user, account_id, data)


@router.post('/accounts/{account_id}/plan-changes/batch')
def create_plan_changes(account_id: UUID, data: service.PlanChangeBatch, db=Depends(get_db), user=Depends(get_current_user)):
    return service.create_plan_changes(db, user, account_id, data)


@router.put('/bills/{bill_id}')
def update_bill(bill_id: UUID, data: service.BillWrite, db=Depends(get_db), user=Depends(get_current_user)):
    return service.update_bill(db, user, bill_id, data)


@router.delete('/bills/{bill_id}')
def delete_bill(bill_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    return service.delete_bill(db, user, bill_id)


@router.post('/accounts/{account_id}/plan-changes')
def create_plan_change(account_id: UUID, data: service.PlanChangeWrite, db=Depends(get_db), user=Depends(get_current_user)):
    return service.create_plan_change(db, user, account_id, data)


@router.delete('/plan-changes/{change_id}')
def delete_plan_change(change_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    return service.delete_plan_change(db, user, change_id)


# ---------- LLM API 接口与月度用量 ----------

@router.get('/api-endpoints')
def api_endpoints(db=Depends(get_db), user=Depends(get_current_user)):
    return apis.list_endpoints(db, user)


@router.post('/api-endpoints')
def create_api_endpoint(data: apis.EndpointWrite, db=Depends(get_db), user=Depends(get_current_user)):
    return apis.create_endpoint(db, user, data)


@router.put('/api-endpoints/{endpoint_id}')
def update_api_endpoint(endpoint_id: UUID, data: apis.EndpointUpdate, db=Depends(get_db), user=Depends(get_current_user)):
    return apis.update_endpoint(db, user, endpoint_id, data)


@router.delete('/api-endpoints/{endpoint_id}')
def delete_api_endpoint(endpoint_id: UUID, revision: int, db=Depends(get_db), user=Depends(get_current_user)):
    return apis.delete_endpoint(db, user, endpoint_id, revision)


@router.get('/api-usage')
def api_usage(start: str, end: str, endpoint_id: UUID | None = None, db=Depends(get_db), user=Depends(get_current_user)):
    return apis.list_usage(db, user, start, end, endpoint_id)


@router.post('/api-endpoints/{endpoint_id}/usage/batch')
def save_api_usage(endpoint_id: UUID, data: apis.UsageBatch, db=Depends(get_db), user=Depends(get_current_user)):
    return apis.save_usage_batch(db, user, endpoint_id, data)


@router.put('/api-usage/{usage_id}')
def update_api_usage(usage_id: UUID, data: apis.UsageWrite, db=Depends(get_db), user=Depends(get_current_user)):
    return apis.update_usage(db, user, usage_id, data)


@router.delete('/api-usage/{usage_id}')
def delete_api_usage(usage_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    return apis.delete_usage(db, user, usage_id)


@router.get('/api-endpoints/{endpoint_id}/topups')
def api_topups(endpoint_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    return apis.list_topups(db, user, endpoint_id)


@router.post('/api-endpoints/{endpoint_id}/topups')
def create_api_topup(endpoint_id: UUID, data: apis.TopupWrite, db=Depends(get_db), user=Depends(get_current_user)):
    return apis.create_topup(db, user, endpoint_id, data)


@router.delete('/api-topups/{topup_id}')
def delete_api_topup(topup_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    return apis.delete_topup(db, user, topup_id)
