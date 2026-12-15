"""Actual component screenshots and UI checks; all business APIs are synthetic."""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from datetime import date, timedelta
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

BASE = 'http://localhost:3000'
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'frontend/public/help/20261215'


def run():
    def dependency(path, name):
        source = urlopen(BASE + path, timeout=30).read().decode()
        return re.search(r'from ["\x27]([^"\x27]*/' + name + r'\.js[^"\x27]*)', source).group(1)
    vue = dependency('/src/main.js', 'vue')
    router = dependency('/src/router/index.js', 'vue-router')
    OUT.mkdir(parents=True, exist_ok=True)
    qualification = dict(id='demo-qualification', name='语言服务质量资质', scenario='翻译', custom_scenario='', arranger='演示安排人', implementer='演示实施人', creator='演示登记人', filled_on='2026-12-15', planned_on='2026-12-25', completed_on=None, version=1)
    requests = []
    errors = []

    def api(route):
        req = route.request
        path = urlsplit(req.url).path
        requests.append((req.method, path))
        if path == '/api/bid-qualifications':
            data = dict(items=[qualification], total=1) if req.method == 'GET' else {**qualification, **(req.post_data_json or {})}
        elif path == '/api/translation-projects/ai-sync/options':
            steps = [dict(step_key='translate', name='翻译', step_type='translation'), dict(step_key='review', name='审校', step_type='review')]
            data = dict(configured=True, available=True, languages=[dict(code='zh-CN',name='中文'),dict(code='en-US',name='英语')], workflow_templates=[dict(id='translate_review',name='翻译与审校',steps=steps),dict(id='proofread_only',name='Excel直接校对',steps=[dict(step_key='proofread',name='校对',step_type='proofread')])], term_bases=[], glossary_bases=[])
        elif path == '/api/translation-projects/demo/ai-sync':
            data = dict(binding=None, remote_candidates=[], unc_files=[], defaults=dict(order_no='TP-DEMO-001',name='演示翻译项目',source_language='zh-CN',target_language='en-US',workflow_template_id='translate_review',access_level='team'))
        elif path == '/api/data-analysis/consultation-volume':
            query = parse_qs(urlsplit(req.url).query)
            start = date.fromisoformat(query.get('start',['2026-12-10'])[0]);end = date.fromisoformat(query.get('end',['2026-12-15'])[0])
            days = [start + timedelta(days=n) for n in range((end-start).days+1)]
            data = dict(days=[dict(date=d.isoformat(),count=(d.day*3)%8,day_type='weekend' if d.weekday()>=5 else 'workday') for d in days])
        elif path.startswith('/api/data-analysis/customer-sources'):
            data = dict(total=0,client_count=0,sources=[],periods=[],undated_count=0,items=[])
        elif path == '/api/users/options':
            data = [dict(id='demo-arranger', display_name='演示安排人', username='demo-arranger'), dict(id='demo-implementer', display_name='演示实施人', username='demo-implementer')]
        elif path == '/api/daily-reports/review-directory':
            data = dict(people=[], departments=[], can_statistics=True, can_read_reports=False, can_supervise=False)
        elif path == '/api/daily-reports/missing-alerts':
            people = [dict(id='demo-person', name='演示人员', department_name='演示部门', alerts=[dict(size=5, written=3)], days=[dict(date=d, written=written) for d, written in [('2026-12-14', False), ('2026-12-11', True), ('2026-12-10', True), ('2026-12-09', False), ('2026-12-08', True)]])]
            data = dict(viewer_id='help-demo', today='2026-12-15', cutoff='2026-12-14', people=people)
        elif path == '/api/daily-reports/statistics':
            data = None
        elif path == '/api/attendance/team-overview':
            weekly = [dict(user_id='demo-'+str(i), name='演示'+str(i+1), department='演示部门', shift=shift, day='2026-12-15', periods=[period]) for i, (shift, period) in enumerate([('晚晚班', '13:00—22:00'), ('早班', '09:00—18:00'), ('晚班', '10:00—19:00'), ('早早班', '08:00—17:00')])]
            data = dict(day='2026-12-15', week_start='2026-12-14', week_end='2026-12-20', leaves=[], delays=[], home=[], weekly=weekly, weekend=[])
        elif path == '/api/editor-drafts':
            data = dict(payload=None, revision=0)
        elif path.startswith('/api/daily-reports'):
            data = dict(items=[], total=0, report_date='2026-12-15', user_name='演示人员', status='draft', unfinished_tasks=[], supplemental_note='', work_time_leave=dict(enabled=False, entries=[]), source=None)
        elif path.endswith('/page'):
            data = dict(items=[], total=0)
        elif path.endswith('/access'):
            data = dict(can_read=True, can_write=True, summary_ready=True)
        else:
            data = []
        route.fulfill(json=data)

    def html(body):
        return '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{padding:24px;margin:0;font-family:Arial,'Microsoft Yahei',sans-serif}#demo{font-size:13px;color:#64748b;margin-bottom:18px}h2{font-size:20px}</style><div id="demo">操作帮助 · 隔离演示数据</div><div id="app"></div><script type="module">
        import {createApp,h,ref,reactive} from VUE;import {createRouter,createMemoryHistory} from ROUTER;
        import '/src/styles/theme.css';import '/src/styles/common.css';import '/src/styles/controlSizing.css';
        localStorage.setItem('user_id','help-demo');localStorage.setItem('user_roles','["admin"]');localStorage.setItem('user_full_name','演示登记人');
        const routes=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});window.testRouter=routes;
        BODY</script>'''.replace('VUE', json.dumps(vue)).replace('ROUTER', json.dumps(router)).replace('BODY', body)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        context = browser.new_context(viewport=dict(width=1580, height=1050), service_workers='block')
        def guard(route):
            if not route.request.url.startswith(BASE + '/'):
                route.abort()
            elif urlsplit(route.request.url).path.startswith('/api/'):
                api(route)
            else:
                route.continue_()
        context.route('**/*', guard)
        page = context.new_page()
        page.set_default_timeout(12000)
        page.on('pageerror', lambda error: errors.append(str(error)))
        def open_demo(name, body):
            url = BASE + '/dec15-help-' + name
            page.route(url, lambda r: r.fulfill(body=html(body), content_type='text/html'))
            page.goto(url)
        def shot(name, locator=None):
            expect(page.locator('.el-loading-mask:visible')).to_have_count(0)
            expect(page.locator('.dialog-fade-enter-active')).to_have_count(0)
            target = locator if locator is not None else page
            target.screenshot(path=str(OUT / (name + '.png')), animations='disabled', **({} if locator is not None else dict(full_page=True)))
            print(name, flush=True)

        open_demo('consultation', """import Page from '/src/views/client/DataAnalysis.vue';createApp({render:()=>h(Page)}).use(routes).mount('#app');""")
        page.get_by_role('tab', name='咨询数量', exact=True).click()
        expect(page.locator('.volume-controls')).to_be_visible()
        inputs = page.locator('.volume-controls .el-range-input')
        inputs.nth(0).fill('2026-12-10');inputs.nth(1).fill('2026-12-15');inputs.nth(1).press('Enter')
        page.get_by_role('button', name='查询', exact=True).click()
        expect(page.locator('.consultation-volume .el-table__row')).to_have_count(6)
        shot('consultation-volume-days')
        page.get_by_text('工作日', exact=True).first.click()
        expect(page.locator('.consultation-volume .el-table__row')).to_have_count(4)
        shot('consultation-volume-workdays')
        page.get_by_text('周末', exact=True).first.click()
        expect(page.locator('.consultation-volume .el-table__row')).to_have_count(2)
        shot('consultation-volume-weekend')
        if '--consultation-only' in sys.argv:
            assert not errors, errors
            browser.close()
            print('PASS: consultation volume date range and three day types')
            return

        open_demo('cat', """import Page from '/src/views/project/translation/components/TranslationAiSyncPanel.vue';createApp({render:()=>h(Page,{projectId:'demo',canWrite:true})}).use(routes).mount('#app');""")
        expect(page.get_by_text('项目流程阶段', exact=True)).to_be_visible()
        section = page.locator('.ai-sync-panel .el-collapse-item').first
        expect(section.get_by_role('button', name='+ 添加阶段', exact=True)).to_be_visible()
        shot('cat-workflow-stages', section)
        section.locator('.el-form-item').filter(has=page.locator('label').filter(has_text='项目流程')).locator('.el-select').click()
        page.get_by_role('option', name='Excel直接校对', exact=False).click()
        expect(section.get_by_text('该校对流程的阶段固定，不可增删修改；源/目标语种可留空或按需填写。',exact=True)).to_be_visible()
        shot('cat-proofread-workflow', section)
        if '--cat-only' in sys.argv:
            assert not errors, errors
            browser.close()
            print('PASS: CAT workflow stage screenshots')
            return

        open_demo('qualifications', """import Page from '/src/views/SalesManagement.vue';createApp({render:()=>h(Page)}).use(routes).mount('#app');""")
        page.get_by_role('button', name=re.compile('所需资质')).click()
        expect(page.get_by_text('语言服务质量资质', exact=True)).to_be_visible()
        shot('qualification-list')
        page.locator('.qualifications .el-pagination .el-select').click()
        page.get_by_role('option', name='50/page', exact=True).click()
        page.wait_for_function("()=>document.querySelector('.qualifications .el-pagination').textContent.includes('50')")
        page.get_by_role('button', name='新增资质', exact=True).click()
        page.get_by_placeholder('请输入资质名称').fill('AI翻译质量评估资质')
        page.locator('.fields .el-select').first.click()
        page.get_by_role('option', name='AI技术', exact=True).click()
        shot('qualification-form')
        page.locator('.fields .el-select').first.click()
        page.get_by_role('option', name='其他（自定义）', exact=True).click()
        page.get_by_placeholder('请输入需求场景').fill('多语种招投标材料')
        shot('qualification-other')
        page.get_by_role('button', name='取消', exact=True).click()
        page.get_by_role('button', name='工作报告', exact=True).click()
        report = page.locator('.work-report-dialog:visible')
        expect(report).to_be_visible()
        expect(report.get_by_text('我的工作报告', exact=True).first).to_be_visible()
        shot('qualification-report', report)

        open_demo('missing', """import Page from '/src/views/schedule/components/ReceivedWorkReports.vue';createApp({render:()=>h('main',[h('h2','工作台 → 查看工作报告 → 工作日缺报统计'),h(Page,{statisticsOnly:true})])}).use(routes).mount('#app');""")
        expect(page.locator('.missing-count')).to_have_text('1')
        page.locator('.missing-count').click()
        expect(page.get_by_role('button', name='今日忽略', exact=True)).to_be_visible()
        shot('report-missing-count')
        shot('report-missing-days', page.locator('.missing-alerts'))
        page.get_by_role('button', name='今日忽略', exact=True).click()
        expect(page.locator('.missing-count')).to_have_count(0)
        page.get_by_role('button', name='今日已忽略（1）', exact=True).click()
        expect(page.get_by_role('button', name='恢复提醒', exact=True)).to_be_visible()
        shot('report-missing-ignored', page.locator('.missing-alerts'))
        page.get_by_role('button', name='恢复提醒', exact=True).click()
        expect(page.locator('.missing-count')).to_have_text('1')

        open_demo('reminder', """import Page from '/src/components/chat/ChatRequestNotifications.vue';
        const feed={filters:reactive({keyword:'',notificationType:'',readStatus:'all',senderUserId:'',executionStatus:''}),options:ref({types:['work_report_reminder'],senders:[]}),items:ref([{id:'demo-reminder',title:'工作报告补填提醒 · 2026-12-14',content:'你上一个工作日（2026-12-14）的工作报告尚未提交，请及时补填并确认提交。也别忘了填写今天的工作报告。',notification_type:'work_report_reminder',created_at:'2026-12-15T16:00:00+08:00',report_date:'2026-12-14',is_read:false,metadata:{report_date:'2026-12-14'}}]),loading:ref(false),error:ref(''),page:ref(1),pageSize:ref(20),total:ref(1),query(){},reset(){},keywordInput(){},refreshOptions(){},pageChanged(){},pageSizeChanged(){},async read(){}};
        createApp({render:()=>h('main',{style:'height:700px'},[h(Page,{feed})])}).use(routes).mount('#app');""")
        expect(page.get_by_text('工作报告补填提醒 · 2026-12-14', exact=True)).to_be_visible()
        shot('report-reminder-notification')
        page.locator('.el-select').first.click()
        expect(page.get_by_role('option', name='工作报告补填提醒', exact=True)).to_be_visible()
        shot('report-reminder-type')

        open_demo('evidence', """import Page from '/src/components/annotation/LanguageTranscriptionEvidence.vue';
        const record=(code,name,agreement)=>({languageCode:code,language:name,reportDate:'2026-12-15',public:{agreement,model:'演示模型',samples:30,coverage:1},human:{agreement:agreement-.02,model:'演示模型',samples:10}});
        createApp({render:()=>h('main',[h('h2','标注项目 → 语种详情 → 西班牙语'),h(Page,{languageItem:{sourceLanguageId:'es',sourceLanguageLabel:'西班牙语'},reserves:{es:{transcriptionEvaluation:{matches:[record('es_419','西班牙语（拉丁美洲）',.96),record('es_es','西班牙语（欧洲）',.94)]}}}})])}).mount('#app');""")
        expect(page.get_by_text('西班牙语（拉丁美洲）', exact=True)).to_be_visible()
        expect(page.get_by_text('西班牙语（欧洲）', exact=True)).to_be_visible()
        shot('annotation-region-evaluations')

        open_demo('annotation', """import Page from '/src/views/project/AnnotationProjects.vue';createApp({render:()=>h(Page)}).use(routes).mount('#app');""")
        page.get_by_role('button', name='新增标注项目', exact=True).click()
        footer = page.locator('.annotation-editor-dialog:visible .el-dialog__footer')
        expect(footer.get_by_role('button', name='保存并发送会话', exact=True)).to_be_visible()
        shot('annotation-delivery-actions', footer)

        open_demo('shifts', """import Page from '/src/components/chat/ChatAttendanceDialog.vue';createApp({render:()=>h(Page)}).use(routes).mount('#app');""")
        page.get_by_text('本周班次安排', exact=True).click()
        expect(page.locator('.attendance-department .el-table__row')).to_have_count(4)
        names = page.locator('.attendance-department .el-table__row').all_inner_texts()
        assert ['早早班', '早班', '晚班', '晚晚班'] == [next(s for s in ['早早班','晚晚班','早班','晚班'] if s in value) for value in names]
        shot('chat-weekly-shift-order', page.locator('.chat-attendance-dialog:visible'))
        assert not errors, errors
        browser.close()
    print('PASS: 17 screenshots; actual components; isolated APIs; ignore/restore and shift order verified')


if __name__ == '__main__':
    run()
