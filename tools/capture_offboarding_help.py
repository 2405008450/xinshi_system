"""离职交接管理图文帮助截图脚本；真实组件，全部业务接口模拟，不写入真实数据库。需本机 Vite 运行于 3000 端口。"""
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://localhost:3000'
OUT = ROOT / 'frontend/public/help/20261210'

compiled = urlopen(BASE + '/src/components/common/ProjectBillingPeriods.vue', timeout=20).read().decode()
vue_url = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', compiled).group(1)
router_url = re.search(
    r'from ["\']([^"\']*/vue-router\.js[^"\']*)',
    urlopen(BASE + '/src/views/project/ProjectWorkspace.vue', timeout=20).read().decode(),
).group(1)

DEMO_CASE_1 = {
    'id': 'case-demo-1',
    'case_no': 'OFF-202612-0001',
    'initiate_source': 'self_apply',
    'employee_id': 'u-emp-1',
    'employee_name': '林小雨',
    'username': 'xiaoyu',
    'department': '标注业务部',
    'position': '高级项目经理',
    'hire_date': '2023-05-15',
    'resignation_type': 'voluntary',
    'resignation_reason': '个人职业规划发展，已完成主要客户与标注项目资料梳理。',
    'apply_date': '2026-12-08',
    'last_working_date': '2026-12-18',
    'scheduled_deactivate_at': '2026-12-18T18:30:00+08:00',
    'auto_deactivate_enabled': True,
    'release_email_on_deactivate': True,
    'clean_future_shifts_on_deactivate': True,
    'account_deactivated_at': None,
    'account_deactivated_by_name': None,
    'email_released_at': None,
    'current_email': 'xiaoyu@xinshify.com.cn',
    'released_email': None,
    'manager_approver_id': 'u-mgr-1',
    'manager_approver_name': '陈主管',
    'manager_approved_at': '2026-12-09T10:15:00+08:00',
    'manager_decision_note': '同意离职申请，请按期完成标注与笔译项目归属移交及工作手机归还。',
    'hr_owner_id': 'u-hr-1',
    'hr_owner_name': '王行政',
    'hr_approved_at': '2026-12-09T14:20:00+08:00',
    'hr_approved_by_name': '王行政',
    'hr_decision_note': '已开启多部门交接流程，请于最后工作日前完成全部必办项。',
    'status': 'handover_in_progress',
    'remarks': '请优先安排客户经理交接并同步项目群。',
    'created_at': '2026-12-08T09:30:00+08:00',
    'completed_at': None,
    'checklist_progress': {
        'total': 5,
        'completed': 2,
        'required_pending': 2,
        'deactivate_blocker_pending': 1,
    },
    'permissions': {
        'is_hr_admin': True,
        'can_approve': False,
        'can_cancel': True,
        'can_manage_handover': True,
        'can_transfer_business': True,
        'can_deactivate': True,
        'can_release_email': True,
        'can_complete': True,
    },
    'checklist_items': [
        {
            'id': 'chk-1',
            'category': 'admin_asset',
            'title': '电脑及办公外设归还',
            'description': '核对并收回公司配发的电脑、显示器、键鼠、耳机、办公钥匙等资产。',
            'assignee_user_id': 'u-hr-1',
            'assignee_name': '王行政',
            'is_required_before_complete': True,
            'is_required_before_deactivate': True,
            'status': 'completed',
            'completed_by_name': '王行政',
            'completed_at': '2026-12-10T11:20:00+08:00',
            'note': '笔记本与显示器已验收归库',
            'can_operate': True,
        },
        {
            'id': 'chk-2',
            'category': 'admin_asset',
            'title': '工作手机及工作号码归还',
            'description': '核对并收回公司配发的工作手机、工作SIM卡及配件，确认工作微信与客户联系资料已移交（未配发可标记为不涉及）。',
            'assignee_user_id': 'u-hr-1',
            'assignee_name': '王行政',
            'is_required_before_complete': True,
            'is_required_before_deactivate': False,
            'status': 'pending',
            'completed_by_name': None,
            'completed_at': None,
            'note': None,
            'can_operate': True,
        },
        {
            'id': 'chk-3',
            'category': 'business',
            'title': '在途项目与客户资源移交确认',
            'description': '确认系统内在途项目任务、项目主责、客户负责人及非项目任务已全部转交。',
            'assignee_user_id': 'u-mgr-1',
            'assignee_name': '陈主管',
            'is_required_before_complete': True,
            'is_required_before_deactivate': True,
            'status': 'pending',
            'completed_by_name': None,
            'completed_at': None,
            'note': None,
            'can_operate': True,
        },
        {
            'id': 'chk-4',
            'category': 'it_account',
            'title': '企业邮箱密码重置与数据备份',
            'description': '备份重要历史往来邮件、重置企业邮箱密码，确保释放后可供新员工复用。',
            'assignee_user_id': 'u-hr-1',
            'assignee_name': '王行政',
            'is_required_before_complete': True,
            'is_required_before_deactivate': False,
            'status': 'completed',
            'completed_by_name': '王行政',
            'completed_at': '2026-12-10T14:05:00+08:00',
            'note': '邮件已归档备份',
            'can_operate': True,
        },
        {
            'id': 'chk-5',
            'category': 'hr',
            'title': '社保与公积金减员办理',
            'description': '按离职生效月份办理社保、公积金减员停缴手续。',
            'assignee_user_id': 'u-hr-1',
            'assignee_name': '王行政',
            'is_required_before_complete': False,
            'is_required_before_deactivate': False,
            'status': 'not_applicable',
            'completed_by_name': '王行政',
            'completed_at': '2026-12-10T15:00:00+08:00',
            'note': '次月统一申报',
            'can_operate': True,
        },
    ],
    'attachments': [],
    'action_logs': [
        {
            'id': 'log-1',
            'action': 'hr_approved',
            'actor_name': '王行政',
            'detail': '行政终审通过，进入多部门交接阶段。意见：已开启多部门交接流程',
            'created_at': '2026-12-09T14:20:00+08:00',
        },
        {
            'id': 'log-2',
            'action': 'manager_approved',
            'actor_name': '陈主管',
            'detail': '直属主管审批通过。意见：同意离职申请，请按期完成交接',
            'created_at': '2026-12-09T10:15:00+08:00',
        },
    ],
    'business_scan': {
        'cutoff_date': '2026-12-18',
        'summary': {
            'workflow_task_count': 1,
            'manager_project_count': 3,
            'non_project_task_count': 1,
            'active_recurrence_count': 0,
            'future_shift_count': 1,
            'pending_attendance_count': 0,
            'has_bound_email': True,
        },
        'workflow_tasks': [
            {
                'id': 'wf-1',
                'kind': 'workflow_instance',
                'module': 'translation',
                'order_no': 'TP-261205-008',
                'title': '产品手册英译中审校任务',
                'status': 'arranged',
            }
        ],
        'project_responsibilities': [],
        'manager_projects': [
            {
                'key': 'annotation:project_manager:p1',
                'id': 'p1',
                'module': 'annotation',
                'role': 'project_manager',
                'order_no': 'AP-261118-002',
                'title': '【演示客户】多语种对话采标二期',
                'client_short_name': '演示科技',
                'status': 'trial_preparation',
            },
            {
                'key': 'annotation:client_manager:p2',
                'id': 'p2',
                'module': 'annotation',
                'role': 'client_manager',
                'order_no': 'AP-261201-005',
                'title': '【演示客户】医疗影像语义标注',
                'client_short_name': '康健医疗',
                'status': 'project_in_progress',
            },
            {
                'key': 'translation:client_manager:p3',
                'id': 'p3',
                'module': 'translation',
                'role': 'client_manager',
                'order_no': 'TP-261208-012',
                'title': '年度合规制度手册笔译',
                'client_short_name': '华信咨询',
                'status': 'confirmed',
            },
        ],
        'non_project_tasks': [
            {
                'id': 'npt-1',
                'title': '整理客户交付规范说明文档',
                'status': 'in_progress',
                'due_date': '2026-12-15',
            }
        ],
        'future_shift_overrides': [
            {'id': 'sh-1', 'date': '2026-12-21', 'shift_code': 'early'},
        ],
        'future_weekend_duties': [],
        'future_night_duties': [],
        'attendance': {'annual_leave_days': 5},
    },
}

DEMO_CASE_2 = {
    'id': 'case-demo-2',
    'case_no': 'OFF-202612-0002',
    'initiate_source': 'hr_direct',
    'employee_id': 'u-emp-2',
    'employee_name': '周子轩',
    'username': 'zixuan',
    'department': '笔译项目部',
    'position': '项目专员',
    'resignation_type': 'contract_end',
    'last_working_date': '2026-12-05',
    'status': 'deactivated',
    'account_deactivated_at': '2026-12-05T18:30:00+08:00',
    'email_released_at': '2026-12-05T18:30:00+08:00',
    'released_email': 'zixuan@xinshify.com.cn',
    'checklist_progress': {'total': 5, 'completed': 4},
}

html = (
    '''<html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
<style>
  body { margin: 0; background: #f1f5f9; font-family: "Microsoft YaHei", Arial, sans-serif; }
  .demo-shell { padding: 16px; }
</style>
<div id="app"></div>
<script type="module">
import { createApp, h, ref } from VUE;
import { createRouter, createMemoryHistory } from ROUTER;
import ElementPlus from '/node_modules/.vite/deps/element-plus.js';
import Offboarding from '/src/views/hr/Offboarding.vue';
import OffboardingDetailDialog from '/src/components/hr/OffboardingDetailDialog.vue';
import DraggableFormDialog from '/src/components/common/DraggableFormDialog.vue';
import AppForm from '/src/components/common/AppForm.vue';

const mode = ref('list');
const detailVisible = ref(false);
window.demoCtrl = {
  showList() { mode.value = 'list'; detailVisible.value = false; },
  showDetail() { mode.value = 'detail'; detailVisible.value = true; },
};

const app = createApp({
  setup() {
    return () => h('div', { class: 'demo-shell' }, [
      mode.value === 'list' ? h(Offboarding) : null,
      h(OffboardingDetailDialog, {
        modelValue: detailVisible.value,
        caseId: 'case-demo-1',
        'onUpdate:modelValue': (v) => { detailVisible.value = v; },
      }),
    ]);
  },
});
app.component('DraggableFormDialog', DraggableFormDialog);
app.component('AppForm', AppForm);
app.use(ElementPlus);
app.use(createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] }));
app.mount('#app');
</script></html>'''
    .replace('from VUE', 'from ' + json.dumps(vue_url))
    .replace('from ROUTER', 'from ' + json.dumps(router_url))
)

errors = []


def mock_api(route):
    path = urlparse(route.request.url).path
    if path == '/api/offboarding/cases':
        data = {
            'items': [DEMO_CASE_1, DEMO_CASE_2],
            'total': 2,
            'stats': {
                'pending_approval': 1,
                'handover_in_progress': 1,
                'deactivating_soon': 1,
                'deactivated': 1,
                'completed': 3,
            },
        }
    elif path == '/api/offboarding/cases/case-demo-1':
        data = DEMO_CASE_1
    elif path == '/api/offboarding/people-options':
        data = [
            {'id': 'u-mgr-1', 'display_name': '陈主管', 'department': '标注业务部'},
            {'id': 'u-hr-1', 'display_name': '王行政', 'department': '行政人事部'},
            {'id': 'u-peer-1', 'display_name': '张敏', 'department': '标注业务部'},
            {'id': 'u-peer-2', 'display_name': '刘洋', 'department': '笔译项目部'},
        ]
    else:
        data = {'items': [], 'total': 0}
    route.fulfill(json=data)


def capture():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width': 1380, 'height': 900})
        page.set_default_timeout(20000)
        page.add_init_script(
            "localStorage.setItem('user_id','u-hr-1');"
            "localStorage.setItem('user_name','王行政');"
            "localStorage.setItem('user_permissions',JSON.stringify(['hr:read','hr:write','offboarding:manage']));"
        )
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.route(BASE + '/api/**', mock_api)
        page.route(BASE + '/offboarding-help-demo', lambda route: route.fulfill(content_type='text/html', body=html))

        page.goto(BASE + '/offboarding-help-demo')
        expect(page.locator('.offboarding-page')).to_be_visible()
        page.wait_for_timeout(300)
        page.locator('.offboarding-page').screenshot(path=str(OUT / 'offboarding-overview.png'), animations='disabled')

        # 打开离职办理详情弹窗并点击第 2 个节点弹出气泡
        page.evaluate('demoCtrl.showDetail()')
        dialog = page.locator('.offboarding-detail-dialog')
        expect(dialog).to_be_visible()
        expect(page.locator('.timeline-step').nth(1)).to_be_visible()
        page.locator('.timeline-step').nth(1).click()
        expect(page.locator('.offboarding-step-popover:visible')).to_be_visible()
        page.wait_for_timeout(250)
        box = dialog.bounding_box()
        page.screenshot(path=str(OUT / 'offboarding-detail-timeline.png'), clip=box, animations='disabled')

        # 关闭气泡并切换到「业务全景扫描与一键联动」并勾选两条项目
        page.locator('.timeline-step').nth(1).click()
        page.wait_for_timeout(150)
        page.get_by_role('tab', name='业务全景扫描与一键联动').click()
        expect(page.get_by_text('AP-261118-002')).to_be_visible()
        page.wait_for_timeout(200)
        checkboxes = dialog.locator('.el-collapse-item').nth(1).locator('tbody .el-checkbox')
        checkboxes.nth(0).click()
        checkboxes.nth(1).click()
        page.wait_for_timeout(200)
        page.screenshot(path=str(OUT / 'offboarding-business-handover.png'), clip=dialog.bounding_box(), animations='disabled')

        # 切换到「离职交接清单」
        page.get_by_role('tab', name=re.compile(r'离职交接清单')).click()
        expect(page.get_by_text('工作手机及工作号码归还')).to_be_visible()
        page.wait_for_timeout(200)
        page.screenshot(path=str(OUT / 'offboarding-checklist.png'), clip=dialog.bounding_box(), animations='disabled')

        assert not errors, errors
        browser.close()
    print(json.dumps({'screenshots': 4, 'errors': errors}, ensure_ascii=False))


if __name__ == '__main__':
    capture()
