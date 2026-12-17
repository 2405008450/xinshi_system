from uuid import UUID

from fastapi import APIRouter, Depends

import ai_subscriptions as service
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
