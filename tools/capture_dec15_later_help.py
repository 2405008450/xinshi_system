"""Capture late-day help from actual components with every business API mocked."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from urllib.request import urlopen
from playwright.sync_api import expect, sync_playwright

BASE='http://localhost:3000'
OUT=Path(__file__).resolve().parents[1]/'frontend/public/help/20261215'


def run():
    def dep(path,name):
        source=urlopen(BASE+path,timeout=30).read().decode()
        return re.search(r'from ["\x27]([^"\x27]*/'+name+r'\.js[^"\x27]*)',source).group(1)
    vue=dep('/src/main.js','vue');router=dep('/src/router/index.js','vue-router')
    OUT.mkdir(parents=True,exist_ok=True)
    errors=[]
    def api(route):
        req=route.request;path=urlsplit(req.url).path
        if path=='/api/data-analysis/manager-deals':
            types=[dict(type='笔译',count=6,confirmed=3,rate=50),dict(type='口译',count=4,confirmed=1,rate=25)]
            data=dict(managers=[dict(id='demo-manager',name='演示经理',count=10,confirmed=4,rate=40,types=types)])
        elif path=='/api/data-analysis/manager-deals/records':
            data=dict(total=1,page=1,items=[dict(id='demo-consultation',consultation_code='CS-DEMO-001',project_name='证件翻译咨询演示',client_name='演示客户',consultation_type='笔译',status='success',consultation_time='2026-12-15T15:30:00+08:00',contact_name='演示联系人',client_source='网站咨询',consultation_description='核对翻译方向、份数及交付日期',follow_up_remarks='演示跟进记录')])
        elif path=='/api/chat/mentions':
            rows=[dict(message_id='m'+str(i),project_id='a' if i<2 or i==3 else 'b',project_type='translation',title='证件翻译演示' if i<2 or i==3 else '产品文档演示',sender_name='演示同事'+str(i%2+1),preview='请核对第'+str(i+1)+'份资料和交付安排',created_at='2026-12-15T22:'+str(50-i*5)+':00+08:00',unread=True,sequence_no=10-i) for i in range(4)]
            for row in rows:row['key']='translation:'+row['project_id']
            if parse_qs(urlsplit(req.url).query).get('sort')==['session_desc']:rows=[rows[0],rows[1],rows[3],rows[2]]
            data=dict(items=rows,total=4,has_more=False,senders=[],next_before=None)
        elif path=='/api/customer-translation-rates/demo':
            items=[dict(key='bank-c',category='银行流水',variant='柜台打印版',metric='company_pages',amount=35,currency='CNY',project_subtype='翻译'),dict(key='bank-d',category='银行流水',variant='下载版',metric='company_pages',amount=25,currency='CNY',project_subtype='翻译'),dict(key='other-small',category='其余各类证明文件',metric='company_pages',amount=25,currency='CNY',project_subtype='翻译'),dict(key='other-large',category='其余各类证明文件',metric='company_characters_no_spaces',amount=125,currency='CNY',project_subtype='翻译'),dict(key='naati',category='',metric='company_pages',amount=25,currency='CNY',project_subtype='NAATI盖章')]
            data=dict(ready=True,version=1,items=[],certificate_rates=dict(directions=['中文（简体）→英语（美国）','中文（简体）→日语','中文（简体）→韩语'],items=items))
        elif path.endswith('/history'):data=dict(items=[],total=0)
        else:data=[]
        route.fulfill(json=data)
    def html(body):
        return '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{padding:20px;margin:0;font-family:Arial,'Microsoft Yahei',sans-serif}h2{font-size:20px}#demo{font-size:12px;color:#64748b;margin-bottom:16px}</style><div id="demo">操作帮助 · 隔离演示数据</div><div id="app"></div><script type="module">
        import {createApp,h,ref,reactive} from VUE;import {createRouter,createMemoryHistory} from ROUTER;
        import '/src/styles/theme.css';import '/src/styles/common.css';import '/src/styles/controlSizing.css';
        localStorage.setItem('user_id','help-demo');localStorage.setItem('user_roles','["admin"]');
        const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});
        BODY</script>'''.replace('VUE',json.dumps(vue)).replace('ROUTER',json.dumps(router)).replace('BODY',body)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        context=browser.new_context(viewport=dict(width=1600,height=1050),service_workers='block')
        def guard(route):
            if not route.request.url.startswith(BASE+'/'):route.abort()
            elif urlsplit(route.request.url).path.startswith('/api/'):api(route)
            else:route.continue_()
        context.route('**/*',guard)
        page=context.new_page();page.set_default_timeout(10000);page.on('pageerror',lambda e:errors.append(str(e)))
        def open_demo(name,body):
            url=BASE+'/late-help-'+name;page.route(url,lambda r:r.fulfill(body=html(body),content_type='text/html'));page.goto(url)
        def shot(name,locator=None):
            expect(page.locator('.el-loading-mask:visible')).to_have_count(0)
            target=page if locator is None else locator
            target.screenshot(path=str(OUT/(name+'.png')),animations='disabled',**(dict(full_page=True) if locator is None else {}))
            print(name,flush=True)
        open_demo('managers',"""import Page from '/src/components/consultation/ManagerDeals.vue';createApp({render:()=>h('main',[h('h2','数据分析 → 客户经理成交'),h(Page)])}).use(router).mount('#app');""")
        expect(page.get_by_role('button',name='查看项目类型',exact=True)).to_be_visible();shot('manager-deals-pies')
        page.get_by_role('button',name='查看项目类型',exact=True).click()
        expect(page.get_by_role('button',name='查看具体项目',exact=True)).to_have_count(2);shot('manager-deals-projects')
        page.get_by_role('button',name='查看具体项目',exact=True).first.click()
        page.get_by_role('button',name='查看详情',exact=True).click()
        expect(page.get_by_text('咨询项目详情',exact=True)).to_be_visible();shot('manager-deals-detail',page.locator('.el-popover:visible'))
        open_demo('mentions',"""import Page from '/src/components/chat/ChatMentionInbox.vue';const filters=reactive({mentionKind:'personal',sort:'time_desc'});createApp({render:()=>h('main',{style:'width:700px;border:1px solid #dbe3ed;padding:16px'},[h('h2','@我 → 近期群聊'),h(Page,{active:true,filters,onSort:value=>filters.sort=value})])}).use(router).mount('#app');""")
        expect(page.locator('.chat-mention-inbox__message')).to_have_count(4);shot('mention-group-time',page.locator('main'))
        page.get_by_role('button',name='按会话',exact=True).click()
        expect(page.get_by_text('按会话 · 最新提及在前',exact=True)).to_be_visible();expect(page.locator('.mention-group')).to_have_count(2);shot('mention-group-session',page.locator('main'))
        open_demo('local-preview',"""import Page from '/src/components/chat/ChatLocalPreview.vue';createApp({render:()=>h('main',{style:'width:700px;border:1px solid #dbe3ed;padding:16px'},[h('h2','会话 → 本机记录预览'),h(Page,{error:'同步失败，请检查网络',rows:[{id:'demo-message',senderName:'演示同事',createdAt:'2026-12-15T22:50:00+08:00',content:'请核对文件类型和交付安排。'},{id:'demo-card',senderName:'演示同事',createdAt:'2026-12-15T22:51:00+08:00',content:''}]})])}).mount('#app');""")
        expect(page.get_by_role('button',name='重试',exact=True)).to_be_visible();shot('chat-local-preview-retry',page.locator('main'))
        open_demo('rates',"""import Page from '/src/components/common/CustomerTranslationRates.vue';createApp({render:()=>h(Page,{clientId:'demo',canWrite:true,openOnMount:true})}).use(router).mount('#app');""")
        expect(page.locator('.certificate-table')).to_be_visible();shot('certificate-rate-catalog',page.locator('.customer-reference-dialog:visible'))
        open_demo('statement',"""import Page from '/src/components/common/CustomerStatementPaper.vue';
        const rows=[['甲同学','身份证',35],['甲同学','成绩单',25],['乙同学','毕业证/学位证',25]].map(([student,category,price],i)=>({line_id:'line'+i,task_ids:['task'+i],order_no:'TP-DEMO-001.00'+(i+1),received_date:'2026-12-15',student_name:student,project_name:category+'.pdf',file_type_secondary:category,language_pair:'中文（简体）→英语（美国）',quantity:1,workload_unit:'页',basis:'按页计价',unit_price:price,subtotal:price,currency:'CNY',remarks:'示例资料'}));
        createApp({render:()=>h(Page,{statement:{company:'演示翻译公司',title:'凯琛留学教育对账单（演示）',client_name:'凯琛留学教育',module:'translation',month:'2026-12',student_statement:true,rows,pending:[],settings:{},totals:{CNY:85}},canOpenOrder:false,materialsEditable:false})}).use(router).mount('#app');""")
        expect(page.locator('tbody tr')).to_have_count(3);expect(page.locator('td[rowspan="3"]')).to_have_count(1);shot('statement-student-layout')
        open_demo('development-report',"""import Page from '/src/views/schedule/components/DailyReportEditor.vue';const rows=[{source_type:'manual',task_type:'资源开拓',task_name:'资源开拓登记',progress_content:'开拓记录登记成功24条，其中已添加微信或企微0条',duration_minutes:40,display_metadata:{report_types:['资源与渠道'],quantity:24,quantity_unit:'条'}}];createApp({render:()=>h('main',[h('h2','工作报告 → 具体任务'),h(Page,{rows,editable:false})])}).mount('#app');""")
        expect(page.get_by_text('开拓记录登记成功24条，其中已添加微信或企微0条',exact=True).first).to_be_visible();shot('development-report-counts')
        assert not errors,errors
        browser.close()
    print('PASS: manager drilldown, mention grouping, catalog, statement spans and report wording')


if __name__=='__main__':run()
