"""Capture actual Vue components with synthetic data; intercept every business API."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

BASE = 'http://localhost:3000'
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'frontend/public/help/20261214'


def capture():
    source = urlopen(BASE + '/src/main.js', timeout=20).read().decode()
    vue = re.search(r'from ["\x27]([^"\x27]*/vue\.js[^"\x27]*)', source).group(1)
    source = urlopen(BASE + '/src/router/index.js', timeout=20).read().decode()
    router = re.search(r'from ["\x27]([^"\x27]*/vue-router\.js[^"\x27]*)', source).group(1)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [dict(id='demo-category', title='语言服务类招投标', children=[dict(id='demo-bid', title='多语种资料翻译项目', children=[])])]
    party = dict(title='演示子客户有限公司', tax_number='DEMO-001', address='演示地址', phone='', bank='', bank_account='', email='', remarks='')
    profile = dict(party=party, parties=[party], subject_keys=[], invoice_type='electronic_normal', revision=1)
    requests = []

    def api(route):
        req = route.request
        path = urlsplit(req.url).path
        requests.append((req.method, path))
        if path.endswith('/tree'):
            data = rows if '/bids/' in path else [dict(id='demo-notice', title='投标流程与资料规范', section_key='demo', has_content=True, children=[], is_active=True)]
        elif path.endswith('/attachments'):
            data = [dict(id='demo-file', original_name='招投标资料示例.pdf', file_size=10240, uploaded_by_name='演示人员', uploaded_at='2026-12-14T15:00:00+08:00')]
        elif path.startswith('/api/project-notices/'):
            data = dict(id=path.split('/')[-1], content_json=dict(type='doc', content=[dict(type='paragraph', content=[dict(type='text', text='演示说明：核对资格、报价、提交时限及附件版本。')])]), updated_at=None, has_content=True, title='投标流程与资料规范')
        elif 'idle-statistics' in path or 'overtime-statistics' in path:
            day = dict(date='2026-12-14', standard_minutes=480, task_minutes=540, task_overtime=60, clock_minutes=660, lunch_minutes=30, dinner_minutes=30, net_minutes=570, clock_overtime=90, idle_minutes=35, over_limit=False)
            items = [dict(id='demo-user', name='演示人员', department_name='演示部门', average_idle_minutes=35, idle_minutes=35, declared_count=1, missing_idle_count=0, over_limit_days=0, task_minutes=60, clock_minutes=90, average_task_minutes=60, average_clock_minutes=90, task_days=1, clock_days=1, days=[day])]
            data = dict(date_from='2026-12-14', date_to='2026-12-14', total=1, items=items, basis='隔离演示数据：任务、打卡分别按有效天数计算，休息日均只统计已填日期。')
        elif '/invoice-parties/subjects' in path:
            data = []
        elif '/invoice-parties/clients/' in path:
            data = profile
        elif path == '/api/projects/annotation/demo-project':
            data = dict(id='demo-project', order_no='AP-DEMO-001', project_name='标注进度布局演示', project_status='trial_preparation', is_deleted=False, language_pairs=[], prices=[], assignments=[], materials=[])
        elif path == '/api/editor-drafts':
            data = dict(payload=None, revision=0)
        elif path.endswith('/access'):
            data = dict(can_read=True, can_write=True, summary_ready=True)
        elif path.endswith('/page'):
            data = dict(items=[], total=0)
        else:
            data = []
        route.fulfill(json=data)

    def html(body):
        return '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:0;padding:24px;font-family:Arial,'Microsoft Yahei',sans-serif;background:#fff}h2{font-size:20px}#demo-label{color:#64748b;font-size:13px;margin-bottom:18px}</style><div id="demo-label">操作帮助 · 隔离演示数据</div><div id="app"></div><script type="module">
        import {createApp,h,ref,reactive} from VUE;import {createRouter,createWebHistory} from ROUTER;
        import '/src/styles/theme.css';import '/src/styles/common.css';import '/src/styles/controlSizing.css';
        localStorage.setItem('user_roles','["admin"]');localStorage.setItem('user_id','help-demo');
        BODY</script>'''.replace('VUE', json.dumps(vue)).replace('ROUTER', json.dumps(router)).replace('BODY', body)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        context = browser.new_context(viewport=dict(width=1780, height=1050), service_workers='block')
        errors = []

        def guard(route):
            url = route.request.url
            if not url.startswith(BASE + '/'):
                route.abort()
            elif urlsplit(url).path.startswith('/api/'):
                api(route)
            else:
                route.continue_()

        context.route('**/*', guard)
        page = context.new_page()
        page.set_default_timeout(10000)
        page.on('pageerror', lambda e: errors.append(str(e)))

        def open_demo(name, body):
            url = BASE + '/help-capture-' + name
            page.route(url + '**', lambda r: r.fulfill(body=html(body), content_type='text/html') if r.request.resource_type == 'document' else r.fallback())
            page.goto(url)

        def shot(name, locator=None):
            expect(page.locator('.el-loading-mask:visible')).to_have_count(0)
            (locator or page).screenshot(path=str(OUT / (name + '.png')), animations='disabled', **({} if locator else {'full_page': True}))
            print(name, flush=True)

        open_demo('sales', """import Page from '/src/views/SalesManagement.vue';
        createApp({render:()=>h(Page)}).use(createRouter({history:createWebHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]})).mount('#app');""")
        expect(page.get_by_role('tab', name='招投标管理')).to_be_visible()
        shot('sales-bids-collapsed')
        page.get_by_text('招投标资料', exact=True).click()
        page.get_by_text('语言服务类招投标', exact=False).first.click()
        expect(page.get_by_placeholder('招投标项目名称')).to_be_visible()
        shot('sales-bids-category')
        page.get_by_text('多语种资料翻译项目', exact=True).click()
        expect(page.get_by_placeholder('填写招投标项目说明')).to_be_visible()
        page.get_by_placeholder('填写招投标项目说明').fill('核对投标截止时间，完成资格审查、报价和文件复核。')
        page.get_by_role('button', name='保存说明', exact=True).last.click()
        shot('sales-bids-project')
        page.get_by_role('tab', name='销售/营销须知').click()
        page.get_by_text('投标流程与资料规范', exact=True).first.click()
        shot('sales-notices')

        for overtime in [False, True]:
            open_demo('overtime' if overtime else 'idle', """import Page from '/src/views/schedule/components/ReportIdleStatistics.vue';
            createApp({render:()=>h('main',[h('h2','工作台 → 查看工作报告 → TITLE'),h(Page,{overtime:OVERTIME})])}).mount('#app');""".replace('TITLE', '加班时间统计' if overtime else '休息时间统计').replace('OVERTIME', str(overtime).lower()))
            expect(page.get_by_text('演示人员', exact=True)).to_be_visible()
            if overtime:
                expect(page.get_by_text('60 分钟', exact=True).first).to_be_visible()
                expect(page.get_by_text('90 分钟', exact=True).first).to_be_visible()
            shot('report-overtime-comparison' if overtime else 'report-idle-average')
            page.get_by_text('不分部门排序', exact=True).click()
            if overtime:
                page.locator('.idle-statistics-filters .el-select').first.click()
                expect(page.get_by_role('option', name='日均休息时间', exact=True)).to_be_visible()
                shot('report-overtime-sort')
                page.get_by_role('option', name='日均休息时间', exact=True).click()
            else:
                page.locator('.idle-statistics-filters .el-select').last.click()
                page.get_by_role('option', name='日均从高到低', exact=True).click()
                shot('report-idle-global-sort')

        open_demo('invoice', """import Page from '/src/components/common/CustomerInvoiceProfile.vue';
        createApp({render:()=>h('main',[h('h2','客户管理 → 财务信息 → 发票 → 子客户开票信息'),h(Page,{clientId:'demo-client',subClientId:'demo-subclient',canWrite:true})])}).mount('#app');""")
        expect(page.get_by_role('button', name='编辑子客户开票信息')).to_be_enabled()
        shot('subclient-invoice-entry')
        page.get_by_role('button', name='编辑子客户开票信息').click()
        dialog = page.get_by_role('dialog')
        dialog.get_by_role('button', name='增加客户开票信息', exact=True).click()
        dialog.locator('section[data-dialog-field-search-group]').last.scroll_into_view_if_needed()
        expect(dialog.get_by_text('客户开票信息 2', exact=False).first).to_be_visible()
        dialog.locator('.el-dialog__body').evaluate('(el)=>el.scrollTop=el.scrollHeight')
        expect(dialog.get_by_role('button', name='增加客户开票信息', exact=True)).to_be_visible()
        shot('subclient-invoice-multiple', dialog)

        open_demo('navigation', """import Menu from '/src/components/common/NavigationHiddenMenu.vue';import {useHiddenNavigation} from '/src/composables/useHiddenNavigation.js';
        const items=[{key:'translation',label:'笔译项目'},{key:'recruitment',label:'招聘项目'},{key:'sales',label:'销售/营销管理'},{key:'technology',label:'技术管理'}];
        createApp({setup(){const preferences=useHiddenNavigation('help-demo',()=>items);return()=>h('main',[h('h2','系统／会话导航 → 隐藏 → 管理导航'),h(Menu,{items,preferences})])}}).mount('#app');""")
        page.get_by_role('button', name='隐藏导航', exact=True).click()
        page.get_by_text('管理导航 · 排序与隐藏', exact=True).click()
        expect(page.get_by_role('button', name='恢复默认顺序')).to_be_visible()
        shot('navigation-order-manage', page.locator('.el-popper:visible').filter(has_text='管理导航 · 排序与隐藏'))

        open_demo('annotation', """import Page from '/src/views/project/AnnotationProjects.vue';
        createApp({render:()=>h(Page,{embedded:true,progressOnly:true,progressProjectId:'demo-project'})}).use(createRouter({history:createWebHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]})).mount('#app');""")
        dialog = page.locator('.annotation-progress-dialog:visible')
        expect(dialog).to_be_visible()
        expect(dialog.locator('textarea').first).to_be_visible()
        dialog.locator('textarea').first.fill('已完成首轮标注，正在核对质检反馈；状态提示、时间与说明应分行显示。')
        shot('annotation-progress-layout', dialog)

        open_demo('customer-progress', """import Page from '/src/components/annotation/AnnotationCustomerProgressTimeline.vue';
        createApp({render:()=>h('main',[h('h2','标注项目 → 进度归属 → 客户进度'),h(Page,{rows:[{id:'demo-progress',changeNote:'客户已确认首批样本，后续按反馈继续调整。说明直接完整展示，不需要展开操作提示。',changedByName:'演示人员',effectiveOn:'2026-12-14T16:00:00+08:00',changedAt:'2026-12-14T16:00:00+08:00',updatedAt:'2026-12-14T16:00:00+08:00',chatSources:[]}],canWrite:true})])}).mount('#app');""")
        expect(page.get_by_text('填写人：演示人员')).to_be_visible()
        shot('annotation-customer-progress')
        assert not errors, errors
        assert any(method == 'PUT' and '/bids/' in path for method, path in requests)
        browser.close()
    print('PASS: 13 screenshots, isolated API, actual components')


if __name__ == '__main__':
    capture()
