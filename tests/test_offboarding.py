"""离职交接手续与账号自动停用隔离库自动化测试。"""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@compiles(JSONB, 'sqlite')
def _compile_jsonb_sqlite(_type, _compiler, **_kw):
    return 'JSON'

os.environ.setdefault('SECRET_KEY', 'test-offboarding-secret-key-0123456789')

import annotation_models  # noqa: F401
import annotation_ops_models  # noqa: F401
import annotation_notice_models  # noqa: F401
import annotation_material_models  # noqa: F401
import interpretation_models  # noqa: F401
import manuscript_models  # noqa: F401
import recruitment_models  # noqa: F401
import discussion_chat_models  # noqa: F401
from auth_security_models import RevokedAccessToken
from chat_time import BUSINESS_TIMEZONE as HK_TZ, now as hk_now
from daily_report_mail_models import UserMailAccount, UserMailProfile
from database import get_db
from department_models import Department, DepartmentMember
from employee_employment import EmployeeEmployment
from models import (
    AppNotification,
    AppUser,
    Base,
    Client,
    EmployeeShiftOverride,
    PushSubscription,
    Role,
    TranslationProject,
    UserRole,
)
from offboarding_models import (
    OffboardingActionLog,
    OffboardingAttachment,
    OffboardingCase,
    OffboardingChecklistItem,
    OffboardingChecklistTemplate,
)
from offboarding_service import run_scheduled_offboarding_deactivation_once
from routers.auth import create_user_access_token, get_user_from_token_value, hash_password
from routers.offboarding import router as offboarding_router
from system_change_audit import SystemChangeAudit
from task_models import NonProjectTask, NonProjectTaskContent, NonProjectTaskRecurrence
from weekend_duty import WeekendDutyPlan
from workflow_models import WorkflowInstance, WorkflowLog


@pytest.fixture()
def test_env():
    engine = create_engine(
        'sqlite://',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
    )
    def _register_sqlite_funcs(dbapi_conn, _):
        dbapi_conn.create_function(
            'btrim', 1, lambda s: s.strip() if s is not None else None, deterministic=True
        )
        dbapi_conn.create_function('gen_random_uuid', 0, lambda: uuid4().hex)

    event.listen(engine, 'connect', _register_sqlite_funcs)
    tables = [
        AppUser.__table__,
        Role.__table__,
        UserRole.__table__,
        RevokedAccessToken.__table__,
        Department.__table__,
        DepartmentMember.__table__,
        EmployeeEmployment.__table__,
        AppNotification.__table__,
        PushSubscription.__table__,
        UserMailAccount.__table__,
        UserMailProfile.__table__,
        Client.__table__,
        TranslationProject.__table__,
        WorkflowInstance.__table__,
        WorkflowLog.__table__,
        NonProjectTaskRecurrence.__table__,
        NonProjectTask.__table__,
        NonProjectTaskContent.__table__,
        EmployeeShiftOverride.__table__,
        WeekendDutyPlan.__table__,
        OffboardingCase.__table__,
        OffboardingChecklistTemplate.__table__,
        OffboardingChecklistItem.__table__,
        OffboardingAttachment.__table__,
        OffboardingActionLog.__table__,
        SystemChangeAudit.__table__,
    ]
    for extra_table_name in ('client_project_confirmation', 'client_cooperation', 'client_address'):
        extra = Base.metadata.tables.get(extra_table_name)
        if extra is not None and extra not in tables:
            tables.append(extra)
    saved_defaults = []
    for table in tables:
        for col in table.columns:
            sd = col.server_default
            if sd is not None and hasattr(sd, 'arg'):
                txt = str(sd.arg)
                if '::' in txt or 'gen_random_uuid' in txt:
                    saved_defaults.append((col, sd))
                    col.server_default = None
    try:
        for table in tables:
            table.create(bind=engine, checkfirst=True)
    finally:
        for col, sd in saved_defaults:
            col.server_default = sd

    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()

    # 准备测试角色与人员
    pw = hash_password('Password123!')
    hr_user = AppUser(
        id=uuid4(), username='hr_admin', password_hash=pw,
        full_name='行政专员', email='hr@example.com', department='行政与财务部', is_active=True,
    )
    manager_user = AppUser(
        id=uuid4(), username='dept_mgr', password_hash=pw,
        full_name='部门主管', email='mgr@example.com', department='项目部', is_active=True,
    )
    emp_user = AppUser(
        id=uuid4(), username='emp_alice', password_hash=pw,
        full_name='爱丽丝', email='pm01@example.com', department='项目部', is_active=True,
    )
    handover_user = AppUser(
        id=uuid4(), username='emp_bob', password_hash=pw,
        full_name='鲍勃', email='pm02@example.com', department='项目部', is_active=True,
    )
    db.add_all([hr_user, manager_user, emp_user, handover_user])
    db.flush()

    db.add(EmployeeEmployment(user_id=emp_user.id, hire_date=date(2024, 1, 10)))
    db.add(UserMailAccount(
        user_id=emp_user.id,
        email_snapshot='pm01@example.com',
        authorization_ciphertext=b'encrypted-token',
        encryption_key_version='v1',
        is_verified=True,
    ))
    db.add(UserMailProfile(user_id=emp_user.id, signature_enabled=True))
    db.add(PushSubscription(user_id=emp_user.id, endpoint='https://push.test/1', p256dh='k', auth='a'))
    db.commit()

    app = FastAPI()
    app.include_router(offboarding_router, prefix='/api')

    def override_get_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    tokens = {
        'hr': create_user_access_token(hr_user),
        'manager': create_user_access_token(manager_user),
        'emp': create_user_access_token(emp_user),
        'bob': create_user_access_token(handover_user),
    }

    yield {
        'client': client,
        'db': db,
        'SessionLocal': SessionLocal,
        'users': {'hr': hr_user, 'manager': manager_user, 'emp': emp_user, 'bob': handover_user},
        'tokens': tokens,
    }
    db.close()
    engine.dispose()


def _auth(token: str) -> dict:
    return {'Authorization': f'Bearer {token}'}


def test_self_apply_approval_checklist_and_email_reuse(test_env):
    client = test_env['client']
    db = test_env['db']
    users = test_env['users']
    tokens = test_env['tokens']

    # 1. 普通员工不可直接访问行政全量离职列表
    resp_forbidden = client.get('/api/offboarding/cases', headers=_auth(tokens['emp']))
    assert resp_forbidden.status_code == 403

    # 2. 员工发起离职申请
    last_day = (hk_now().date() + timedelta(days=5)).isoformat()
    resp = client.post(
        '/api/offboarding/cases',
        headers=_auth(tokens['emp']),
        json={
            'initiate_source': 'self_apply',
            'manager_approver_id': str(users['manager'].id),
            'resignation_type': 'voluntary',
            'last_working_date': last_day,
            'resignation_reason': '个人职业发展规划',
        },
    )
    assert resp.status_code == 201, resp.text
    case_data = resp.json()
    case_id = case_data['id']
    assert case_data['status'] == 'pending_manager'
    assert case_data['case_no'].startswith('OFF-')

    # 同一员工重复发起被拒绝
    dup = client.post(
        '/api/offboarding/cases',
        headers=_auth(tokens['emp']),
        json={
            'initiate_source': 'self_apply',
            'manager_approver_id': str(users['manager'].id),
            'resignation_type': 'voluntary',
            'last_working_date': last_day,
        },
    )
    assert dup.status_code == 409

    # 3. 直属主管审批通过 -> pending_hr
    resp_mgr = client.post(
        f'/api/offboarding/cases/{case_id}/approve',
        headers=_auth(tokens['manager']),
        json={'note': '同意离职，请做好工作交接'},
    )
    assert resp_mgr.status_code == 200
    assert resp_mgr.json()['status'] == 'pending_hr'

    # 4. 行政终审通过 -> handover_in_progress，自动实例化默认交接清单
    resp_hr = client.post(
        f'/api/offboarding/cases/{case_id}/approve',
        headers=_auth(tokens['hr']),
        json={'note': '开启离职交接手续'},
    )
    assert resp_hr.status_code == 200
    detail = resp_hr.json()
    assert detail['status'] == 'handover_in_progress'
    assert len(detail['checklist_items']) >= 8

    # 5. 停用前有阻塞项，非强制停用应报错
    resp_block = client.post(
        f'/api/offboarding/cases/{case_id}/deactivate-account',
        headers=_auth(tokens['hr']),
        json={'force_ignore_blockers': False},
    )
    assert resp_block.status_code == 400

    # 6. 核销全部必办交接项
    for item in detail['checklist_items']:
        r_chk = client.patch(
            f"/api/offboarding/checklist-items/{item['id']}",
            headers=_auth(tokens['hr']),
            json={'status': 'completed', 'note': '已核实'},
        )
        assert r_chk.status_code == 200

    # 7. 手动办结（同步停用账号并释放企业邮箱）
    resp_done = client.post(
        f'/api/offboarding/cases/{case_id}/complete',
        headers=_auth(tokens['hr']),
        json={'note': '全部手续办结'},
    )
    assert resp_done.status_code == 200
    done_detail = resp_done.json()
    assert done_detail['status'] == 'completed'
    assert done_detail['released_email'] == 'pm01@example.com'
    assert done_detail['account_deactivated_at'] is not None

    # 8. 验证账号已停用、旧 Token 立即失效、邮箱已清空且发件授权已删除、新员工可复用该邮箱
    db.expire_all()
    emp_refreshed = db.get(AppUser, users['emp'].id)
    assert emp_refreshed.is_active is False
    assert emp_refreshed.email is None
    assert db.get(UserMailAccount, users['emp'].id) is None
    assert db.query(PushSubscription).filter(PushSubscription.user_id == users['emp'].id).count() == 0
    assert get_user_from_token_value(db, tokens['emp']) is None

    # 新入职员工无缝复用原企业邮箱 pm01@example.com
    new_hire = AppUser(
        id=uuid4(),
        username='new_hire_carol',
        password_hash=hash_password('Password123!'),
        full_name='卡罗尔',
        email='pm01@example.com',
        department='项目部',
        is_active=True,
    )
    db.add(new_hire)
    db.commit()
    assert db.get(AppUser, new_hire.id).email == 'pm01@example.com'


def test_business_scan_transfer_and_scheduled_auto_deactivation(test_env):
    client = test_env['client']
    db = test_env['db']
    users = test_env['users']
    tokens = test_env['tokens']

    # 构造离职员工名下的在途项目、任务、未来排班与周末值班
    client_row = Client(
        id=uuid4(), client_code='C001', client_name='测试客户', client_short_name='测客'
    )
    db.add(client_row)
    db.flush()

    proj = TranslationProject(
        id=uuid4(),
        client_id=client_row.id,
        order_no='TR-202612-001',
        project_name='测试笔译项目',
        project_manager_id=users['emp'].id,
        project_status='in_progress',
    )
    db.add(proj)
    db.flush()

    wf = WorkflowInstance(
        id=uuid4(),
        translation_project_id=proj.id,
        current_assignee_id=users['emp'].id,
        current_stage_key='translation',
        project_status='in_progress',
    )
    task = NonProjectTask(
        id=uuid4(),
        task_type='general',
        task_name='整理年度术语库',
        assigner_id=users['manager'].id,
        assignee_id=users['emp'].id,
        assigned_at=hk_now().replace(tzinfo=None),
        status='in_progress',
    )
    last_day = hk_now().date()
    future_day = last_day + timedelta(days=3)
    shift_override = EmployeeShiftOverride(
        id=uuid4(),
        user_id=users['emp'].id,
        schedule_date=future_day,
        shift_code='day',
    )
    weekend_plan = WeekendDutyPlan(
        month=future_day.replace(day=1),
        assignments=[{'user_id': str(users['emp'].id), 'department': 'project', 'date': future_day.isoformat()}],
        revision=1,
        updated_by=users['hr'].id,
    )
    db.add_all([wf, task, shift_override, weekend_plan])
    db.commit()

    # 行政直接发起离职，设定停用时间为 5 分钟前（模拟已到期）
    past_deactivate_time = (hk_now() - timedelta(minutes=5)).isoformat()
    resp = client.post(
        '/api/offboarding/cases',
        headers=_auth(tokens['hr']),
        json={
            'initiate_source': 'hr_direct',
            'employee_id': str(users['emp'].id),
            'manager_approver_id': str(users['manager'].id),
            'resignation_type': 'contract_end',
            'last_working_date': last_day.isoformat(),
            'scheduled_deactivate_at': past_deactivate_time,
            'auto_deactivate_enabled': True,
        },
    )
    assert resp.status_code == 201, resp.text
    detail = resp.json()
    case_id = detail['id']
    scan = detail['business_scan']
    assert scan['summary']['workflow_task_count'] == 1
    assert scan['summary']['manager_project_count'] == 1
    assert scan['summary']['non_project_task_count'] == 1
    assert scan['summary']['future_shift_count'] == 2

    # 一键转交全部执行/个人任务至 bob
    r_tr_tasks = client.post(
        f'/api/offboarding/cases/{case_id}/transfer-tasks',
        headers=_auth(tokens['hr']),
        json={'target_user_id': str(users['bob'].id), 'transfer_all': True},
    )
    assert r_tr_tasks.status_code == 200
    assert r_tr_tasks.json()['case']['business_scan']['summary']['workflow_task_count'] == 0
    assert r_tr_tasks.json()['case']['business_scan']['summary']['non_project_task_count'] == 0

    # 一键转交全部项目主责至 bob
    r_tr_pm = client.post(
        f'/api/offboarding/cases/{case_id}/transfer-managers',
        headers=_auth(tokens['hr']),
        json={'target_user_id': str(users['bob'].id), 'transfer_all': True},
    )
    assert r_tr_pm.status_code == 200
    assert r_tr_pm.json()['case']['business_scan']['summary']['manager_project_count'] == 0

    # 触发后台定时停用任务：应自动停用账号、释放邮箱、清理未来排班与值班
    SessionLocal = test_env['SessionLocal']
    with SessionLocal() as job_db:
        count = run_scheduled_offboarding_deactivation_once(job_db)
        assert count == 1
        # 幂等性验证：再次执行应为 0
        assert run_scheduled_offboarding_deactivation_once(job_db) == 0

    db.expire_all()
    emp_after = db.get(AppUser, users['emp'].id)
    assert emp_after.is_active is False
    assert emp_after.email is None
    assert db.query(EmployeeShiftOverride).filter(EmployeeShiftOverride.user_id == users['emp'].id).count() == 0
    refreshed_plan = db.get(WeekendDutyPlan, future_day.replace(day=1))
    assert refreshed_plan.assignments == []


def test_hr_direct_immediate_deactivation_for_absconded_employee(test_env):
    """管理人员直接对未走流程离岗员工发起离职并立即停用账号、释放邮箱，仍保留交接清单。"""
    client = test_env['client']
    db = test_env['db']
    users = test_env['users']
    tokens = test_env['tokens']

    resp = client.post(
        '/api/offboarding/cases',
        headers=_auth(tokens['hr']),
        json={
            'initiate_source': 'hr_direct',
            'employee_id': str(users['emp'].id),
            'resignation_type': 'involuntary',
            'last_working_date': hk_now().date().isoformat(),
            'deactivate_immediately': True,
            'resignation_reason': '员工未走流程直接离岗',
        },
    )
    assert resp.status_code == 201, resp.text
    detail = resp.json()
    assert detail['status'] == 'deactivated'
    assert detail['account_deactivated_at'] is not None
    assert detail['released_email'] == 'pm01@example.com'
    assert len(detail['checklist_items']) >= 8

    db.expire_all()
    emp = db.get(AppUser, users['emp'].id)
    assert emp.is_active is False
    assert emp.email is None
    assert get_user_from_token_value(db, tokens['emp']) is None


def test_offboarding_manager_transfer_aligns_annotation_and_client_manager_logs(test_env):
    """离职办理主责交接应统一覆盖标注项目经理/客户经理与笔译客户经理，并同步原生变更记录。"""
    from annotation_manager_change_models import AnnotationManagerChangeLog
    from annotation_models import AnnotationProject
    from project_client_manager import ProjectClientManagerChange
    from workflow_models import (
        ProjectManagerHandoverItem,
        ProjectManagerHandoverRequest,
        ProjectWorkbenchResponsibility,
    )

    client = test_env['client']
    db = test_env['db']
    users = test_env['users']
    tokens = test_env['tokens']

    bind = db.get_bind()
    saved_defaults = []
    target_tables = (
        AnnotationProject.__table__,
        AnnotationManagerChangeLog.__table__,
        ProjectClientManagerChange.__table__,
        ProjectWorkbenchResponsibility.__table__,
        ProjectManagerHandoverRequest.__table__,
        ProjectManagerHandoverItem.__table__,
    )
    try:
        for tbl in target_tables:
            for col in tbl.columns:
                if col.server_default is not None and '::' in str(getattr(col.server_default, 'arg', '')):
                    saved_defaults.append((col, col.server_default))
                    col.server_default = None
            tbl.create(bind=bind, checkfirst=True)
    finally:
        for col, default in saved_defaults:
            col.server_default = default

    ann_active = AnnotationProject(
        id=uuid4(),
        order_no='AP-261210-901',
        project_name='在途标注项目',
        project_status='trial_preparation',
        client_manager_id=users['emp'].id,
    )
    ann_ended = AnnotationProject(
        id=uuid4(),
        order_no='AP-261210-902',
        project_name='历史已结束标注项目',
        project_status='ended',
        client_manager_id=users['emp'].id,
    )
    tp = TranslationProject(
        id=uuid4(),
        order_no='TP-261210-901',
        project_name='笔译客户经理项目',
        project_status='confirmed',
        project_manager_id=users['manager'].id,
    )
    db.add_all([ann_active, ann_ended, tp])
    db.flush()

    ann_pm_resp = ProjectWorkbenchResponsibility(
        id=uuid4(),
        annotation_project_id=ann_active.id,
        role_code='project_manager',
        assignee_id=users['emp'].id,
    )
    tp_cm_change = ProjectClientManagerChange(
        project_type='translation',
        project_id=tp.id,
        revision=1,
        new_manager_id=users['emp'].id,
        new_manager_name=users['emp'].full_name,
        actor_user_id=users['hr'].id,
        actor_name=users['hr'].full_name,
        reason='初始客户经理',
    )
    db.add_all([ann_pm_resp, tp_cm_change])
    db.commit()

    resp = client.post(
        '/api/offboarding/cases',
        headers=_auth(tokens['hr']),
        json={
            'initiate_source': 'hr_direct',
            'employee_id': str(users['emp'].id),
            'manager_approver_id': str(users['manager'].id),
            'resignation_type': 'voluntary',
            'last_working_date': hk_now().date().isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text
    detail = resp.json()
    case_id = detail['id']
    scan = detail['business_scan']

    # 标注项目经理应归入 manager_projects，不再重复出现在 project_responsibilities
    assert scan['summary']['workflow_task_count'] == 0
    keys = {(item['module'], item['role'], item['id']) for item in scan['manager_projects']}
    assert ('annotation', 'project_manager', str(ann_active.id)) in keys
    assert ('annotation', 'client_manager', str(ann_active.id)) in keys
    assert ('translation', 'client_manager', str(tp.id)) in keys
    assert ('annotation', 'client_manager', str(ann_ended.id)) not in keys

    # 开启 include_terminal 后应包含已结束的标注项目
    resp_all = client.get(
        f'/api/offboarding/cases/{case_id}?include_terminal=true',
        headers=_auth(tokens['hr']),
    )
    assert resp_all.status_code == 200
    all_keys = {(item['module'], item['role'], item['id']) for item in resp_all.json()['business_scan']['manager_projects']}
    assert ('annotation', 'client_manager', str(ann_ended.id)) in all_keys

    # 精确勾选移交：标注项目经理 + 历史标注客户经理 + 笔译客户经理 -> bob
    r_tr = client.post(
        f'/api/offboarding/cases/{case_id}/transfer-managers',
        headers=_auth(tokens['hr']),
        json={
            'target_user_id': str(users['bob'].id),
            'transfer_all': False,
            'include_terminal': True,
            'note': '离职统一交接给 Bob',
            'items': [
                {'module': 'annotation', 'role': 'project_manager', 'project_id': str(ann_active.id)},
                {'module': 'annotation', 'role': 'client_manager', 'project_id': str(ann_ended.id)},
                {'module': 'translation', 'role': 'client_manager', 'project_id': str(tp.id)},
            ],
        },
    )
    assert r_tr.status_code == 200, r_tr.text
    result = r_tr.json()['result']
    assert result['transferred_annotation_project_managers'] == 1
    assert result['transferred_annotation_client_managers'] == 1
    assert result['transferred_translation_projects'] == 1
    assert result['total_transferred'] == 3

    # 未勾选的 ann_active 客户经理应保持原样（未误改）
    remaining_keys = {(item['module'], item['role'], item['id']) for item in r_tr.json()['case']['business_scan']['manager_projects']}
    assert remaining_keys == {('annotation', 'client_manager', str(ann_active.id))}

    # 校验原生审计表：AnnotationManagerChangeLog 与 ProjectClientManagerChange 均已落库
    db.expire_all()
    ann_logs = db.query(AnnotationManagerChangeLog).filter(
        AnnotationManagerChangeLog.change_mode == 'direct_transfer',
        AnnotationManagerChangeLog.new_manager_id == users['bob'].id,
    ).all()
    assert {(row.project_id, row.manager_role) for row in ann_logs} == {
        (ann_active.id, 'project_manager'),
        (ann_ended.id, 'client_manager'),
    }
    latest_tp_cm = (
        db.query(ProjectClientManagerChange)
        .filter_by(project_type='translation', project_id=tp.id)
        .order_by(ProjectClientManagerChange.revision.desc())
        .first()
    )
    assert latest_tp_cm.new_manager_id == users['bob'].id
    assert '离职统一交接给 Bob' in latest_tp_cm.reason


def test_batch_complete_checklist_items(test_env):
    client = test_env['client']
    users = test_env['users']
    tokens = test_env['tokens']

    last_day = (hk_now().date() + timedelta(days=3)).isoformat()
    resp = client.post(
        '/api/offboarding/cases',
        headers=_auth(tokens['hr']),
        json={
            'initiate_source': 'hr_direct',
            'employee_id': str(users['emp'].id),
            'manager_approver_id': str(users['manager'].id),
            'resignation_type': 'voluntary',
            'last_working_date': last_day,
        },
    )
    assert resp.status_code == 201, resp.text
    detail = resp.json()
    case_id = detail['id']
    total_items = detail['checklist_progress']['total']
    assert total_items >= 8
    assert detail['checklist_progress']['completed'] == 0

    # 1. 无关人员（既非行政也非任何交接项经办人）不可一键办结
    resp_forbidden = client.post(
        f'/api/offboarding/cases/{case_id}/checklist-items/complete-all',
        headers=_auth(tokens['bob']),
        json={'note': '越权尝试'},
    )
    assert resp_forbidden.status_code == 403

    # 2. 直属主管（作为部分交接项经办人）仅能一键办结指派给自己的待办项
    mgr_items = [
        item for item in detail['checklist_items']
        if item['assignee_user_id'] == str(users['manager'].id)
    ]
    assert len(mgr_items) >= 1
    resp_mgr = client.post(
        f'/api/offboarding/cases/{case_id}/checklist-items/complete-all',
        headers=_auth(tokens['manager']),
        json={'note': '主管统一确认'},
    )
    assert resp_mgr.status_code == 200, resp_mgr.text
    after_mgr = resp_mgr.json()
    assert after_mgr['checklist_progress']['completed'] == len(mgr_items)
    for item in after_mgr['checklist_items']:
        if item['assignee_user_id'] == str(users['manager'].id):
            assert item['status'] == 'completed'
            assert item['note'] == '主管统一确认'
        else:
            assert item['status'] == 'pending'

    # 3. 行政一键办结剩余全部待处理项
    resp_hr = client.post(
        f'/api/offboarding/cases/{case_id}/checklist-items/complete-all',
        headers=_auth(tokens['hr']),
        json={'note': '行政统一办结'},
    )
    assert resp_hr.status_code == 200, resp_hr.text
    after_hr = resp_hr.json()
    assert after_hr['checklist_progress']['completed'] == total_items
    assert after_hr['checklist_progress']['required_pending'] == 0
    assert after_hr['checklist_progress']['deactivate_blocker_pending'] == 0
    assert any(log['action'] == 'checklist_batch_completed' for log in after_hr['action_logs'])

    # 4. 已全部完成时再次一键办结返回 400
    resp_again = client.post(
        f'/api/offboarding/cases/{case_id}/checklist-items/complete-all',
        headers=_auth(tokens['hr']),
        json={},
    )
    assert resp_again.status_code == 400
