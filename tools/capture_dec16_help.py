"""Capture actual Vue components for December 16 help; business APIs are synthetic."""
import json
import re
import sys
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import expect, sync_playwright

BASE = 'http://localhost:3000'
OUT = Path(__file__).resolve().parents[1] / 'frontend/public/help/20261216'


def run():
    def dependency(path, name):
        text = urlopen(BASE + path, timeout=30).read().decode()
        return re.search(r'from ["\x27]([^"\x27]*/' + name + r'\.js[^"\x27]*)', text).group(1)
    vue = dependency('/src/main.js', 'vue')
    router = dependency('/src/router/index.js', 'vue-router')
    expired = False
    errors = []
    assignment = dict(id='demo-dispatch', dispatch_order_no='RC000123-TP261216-01', translation_project_id='demo-project',
                      order_no_snapshot='TP-261216-007', entity_type='project', status='sent', translator_name_snapshot='演示译员',
                      number_record=dict(reason='backfill', previous_order_no='TP-261216-007', recorded_at='2026-12-16T20:30:00+08:00', assigned_at='2026-12-16T15:00:00+08:00'))

    def api(route):
        path = urlsplit(route.request.url).path
        if path == '/api/chat/mentions':
            rows = [dict(message_id='demo-'+str(i), key='translation:demo', project_id='demo-project', project_type='translation',
                         title='演示资料翻译', sender_name='演示同事', preview='请核对资料和交付时间', created_at='2026-12-16T22:30:00+08:00', unread=True) for i in range(2)]
            data = dict(items=rows, total=2, has_more=False, senders=[], next_before=None)
        elif path == '/api/projects/translation/demo-project':
            data = dict(id='demo-project', order_no='TP-261216-007', project_name='演示资料翻译', source_file_name='演示资料.docx',
                        client_short_name='演示客户', language_pair='中文→英语', project_status='confirmed', assigned_translators=[dict(translator_name='演示译员',dispatch_order_no=assignment['dispatch_order_no'])])
        elif path == '/api/daily-reports/preview':
            data = dict(report_date='2026-12-16', user_name='演示人员', status='draft', items=[], unfinished_tasks=[],
                        makeup_expired=expired, makeup_message='已超过补填期限，该日工作报告仅可查看。' if expired else '请在下一个实际工作日结束前补填并确认提交；每天07:00换日。',
                        makeup_deadline=None, work_time_leave=dict(enabled=False,entries=[]))
        elif path == '/api/daily-reports/editor-context':
            data = dict(user_name='演示人员',departments=['演示部门'],work_categories=[],common_types=[],category_storage_ready=True)
        elif path == '/api/editor-drafts':data = dict(payload=None,revision=0)
        elif path.startswith('/api/business-options'):
            data = dict(items=[dict(id='demo-account',name='演示收款账户')],can_add=False,can_manage=False)
        elif path == '/api/users/options':
            data = [dict(id='demo-recipient',display_name='演示收款人',username='demo-receiver')]
        elif path == '/api/daily-reports/missing-alerts':
            data = dict(viewer_id='demo',today='2026-12-16',cutoff='2026-12-15',people=[dict(id='demo-user',name='演示人员',department_name='演示部门',alerts=[dict(size=5,written=3)],days=[dict(date='2026-12-15',written=False)])])
        elif path.endswith('/page'):data = dict(items=[],total=0)
        elif path.endswith('/access'):data = dict(can_read=True,can_write=True)
        else:data = []
        route.fulfill(json=data)

    def html(body):
        return '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
        <style>body{margin:0;padding:22px;font:14px/1.6 Arial,'Microsoft Yahei',sans-serif;color:#334155}h2{font-size:20px}main{max-width:1150px}#demo{font-size:12px;color:#64748b;margin-bottom:14px}table{border-collapse:collapse;width:100%}th,td{border:1px solid #dbe3ed;padding:12px;text-align:left}th{background:#f1f5f9}</style>
        <div id="demo">操作帮助 · 真实组件 · 隔离演示数据</div><div id="app"></div><script type="module">
        import {createApp,h,ref,reactive} from VUE;import {createRouter,createMemoryHistory} from ROUTER;
        import '/src/styles/theme.css';import '/src/styles/common.css';import '/src/styles/controlSizing.css';
        localStorage.setItem('user_id','demo');localStorage.setItem('user_full_name','演示人员');localStorage.setItem('user_roles','["admin"]');
        const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});BODY</script>'''.replace('VUE',json.dumps(vue)).replace('ROUTER',json.dumps(router)).replace('BODY',body)

    OUT.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge',headless=True)
        context = browser.new_context(viewport=dict(width=1440,height=1050),service_workers='block')
        def guard(route):
            if not route.request.url.startswith(BASE+'/'):route.abort()
            elif urlsplit(route.request.url).path.startswith('/api/'):api(route)
            else:route.continue_()
        context.route('**/*',guard)
        page = context.new_page();page.set_default_timeout(12000)
        page.on('pageerror',lambda e:(errors.append(str(e)),print('PAGEERROR',str(e),flush=True)))
        def open_demo(name, body):
            url=BASE+'/dec16-help-'+name
            page.route(url,lambda r:r.fulfill(body=html(body),content_type='text/html'));page.goto(url)
        def shot(name,locator=None):
            expect(page.locator('.el-loading-mask:visible')).to_have_count(0)
            if locator is None:page.screenshot(path=str(OUT/(name+'.png')),full_page=True,animations='disabled')
            else:locator.screenshot(path=str(OUT/(name+'.png')),animations='disabled')
            print(name,flush=True)

        if '--lunch-only' in sys.argv:
            open_demo('lunch',"""import Page from '/src/views/schedule/components/DailyReportEditor.vue';const rows=[{source_type:'manual',task_type:'非项目工作',task_name:'演示资料核对',progress_content:'核对术语与交付清单',duration_minutes:30,display_metadata:{report_types:['非项目工作'],lunch_overtime:true,lunch_overtime_confirmed:true,lunch_start:'12:15',lunch_end:'12:45'}}];createApp({render:()=>h('main',[h('h2','我的工作报告 → 中午加班'),h(Page,{rows,editable:true})])}).use(router).mount('#app');""")
            expect(page.get_by_text('请如实填写12:00–13:30内的实际项目和工作时段，各项目时段不得重叠。',exact=False)).to_be_visible()
            page.locator('.el-date-editor--time').first.click()
            expect(page.locator('.el-time-panel:visible')).to_be_visible();shot('report-lunch-time-window')
            assert not errors,errors
            browser.close();print('PASS: lunch time window');return

        open_demo('emoji',"""import Picker from '/src/components/chat/ChatEmojiPicker.vue';import Sticker from '/src/components/chat/ChatSticker.vue';import {chatEmojiGroups} from '/src/utils/chatEmoji.js';const field=ref(null),selected=ref('');createApp({render:()=>h('main',{style:'width:760px'},[h('h2','聊天 → 输入框工具栏 → 表情'),h('textarea',{ref:field,rows:4,style:'width:100%',placeholder:'点击笑脸选择表情',onInput:e=>selected.value=e.target.value}),h(Picker,{input:{textarea:field.value}}),h('p',selected.value),h(Sticker,{sticker:chatEmojiGroups[1].items[0]})])}).use(router).mount('#app');""")
        page.get_by_role('button',name='表情',exact=True).click()
        expect(page.locator('.chat-emoji-panel')).to_be_visible();shot('chat-emoji-common',page.locator('.chat-emoji-popover:visible'))
        page.get_by_role('button',name='翻译梗',exact=True).click();shot('chat-emoji-translation',page.locator('.chat-emoji-popover:visible'))
        page.get_by_role('button',name='工作交流',exact=True).click();shot('chat-emoji-work',page.locator('.chat-emoji-popover:visible'))
        page.locator('.chat-emoji-grid button').first.click();expect(page.locator('textarea')).not_to_have_value('');shot('chat-emoji-insert',page.locator('main'))

        open_demo('mentions',"""import Page from '/src/components/chat/ChatMentionInbox.vue';const filters=reactive({mentionKind:'personal',sort:'session_desc'});createApp({render:()=>h('main',{style:'width:680px;border:1px solid #dbe3ed;padding:14px'},[h('h2','会话 → @我 → 按会话'),h(Page,{active:true,filters,onSort:value=>filters.sort=value})])}).use(router).mount('#app');""")
        expect(page.locator('.mention-group')).to_have_count(1);expect(page.get_by_role('button',name='今天',exact=True)).to_have_attribute('aria-pressed','true');shot('chat-mention-history-today',page.locator('main'))
        page.get_by_role('button',name='过去一周',exact=True).click();expect(page.get_by_role('button',name='过去一周',exact=True)).to_have_attribute('aria-pressed','true');shot('chat-mention-history-week',page.locator('main'))

        open_demo('pagination',"""import Page from '/src/components/chat/ChatListPagination.vue';const a=ref(1),b=ref(1),sa=ref(20),sb=ref(20);createApp({render:()=>h('main',{style:'width:700px'},[h('h2','近期群聊'),h(Page,{page:a.value,pageSize:sa.value,total:65,'onUpdate:page':v=>a.value=v,'onUpdate:pageSize':v=>sa.value=v}),h('h2','收藏夹'),h(Page,{page:b.value,pageSize:sb.value,total:34,'onUpdate:page':v=>b.value=v,'onUpdate:pageSize':v=>sb.value=v})])}).use(router).mount('#app');""")
        page.locator('.el-select').first.click();expect(page.get_by_role('option',name='50 条/页',exact=True)).to_be_visible();shot('chat-list-page-size')
        page.get_by_role('option',name='50 条/页',exact=True).click();expect(page.locator('.chat-list-pagination').first).to_contain_text('50 条/页');shot('chat-list-independent-pages',page.locator('main'))

        open_demo('manager',"""import Page from '/src/components/common/FinanceManagerFilterButton.vue';const query=ref({only_mine:true,manager_ids:[],manager_basis:'customer',excluded_customers:''});createApp({render:()=>h('main',[h('h2','财务管理 → 客户经理筛选'),h(Page,{modelValue:query.value,'onUpdate:modelValue':v=>query.value=v,scopeKey:'help-dec16'})])}).use(router).mount('#app');""")
        page.get_by_role('button',name=re.compile('客户经理：')).click();dialog=page.get_by_role('dialog',name='客户经理筛选',exact=True);expect(dialog).to_be_visible();shot('finance-manager-scope',dialog)
        page.locator('label.el-radio').filter(has_text='不指定人（全部订单）').click();page.locator('label.el-radio').filter(has_text='仅项目登记经理').click();shot('finance-manager-basis',dialog);dialog.get_by_role('button',name='确定',exact=True).click();expect(dialog).not_to_be_visible()

        open_demo('dispatch',"""import Page from '/src/views/project/translation/components/FinanceOrderNumbers.vue';const row={id:'demo-project',rootId:'demo-project',orderNo:'TP-261216-007',dispatchOrders:[ASSIGNMENT]};createApp({render:()=>h('main',{style:'padding-left:760px'},[h('h2','财务主表 → 订单号'),h(Page,{row})])}).use(router).mount('#app');""".replace('ASSIGNMENT',json.dumps(assignment,ensure_ascii=False)))
        expect(page.get_by_role('button',name=assignment['dispatch_order_no'],exact=True)).to_be_visible();shot('dispatch-finance-number')
        page.get_by_role('button',name=assignment['dispatch_order_no'],exact=True).click();expect(page.locator('.dispatch-order-popover:visible')).to_be_visible();expect(page.locator('.dispatch-order-popover:visible')).to_contain_text('历史编号调整');expect(page.locator('.dispatch-order-popover:visible')).to_contain_text('演示资料.docx');shot('dispatch-linked-order',page.locator('.dispatch-order-popover:visible'))

        open_demo('assigned',"""import Names from '/src/views/project/translation/components/AssignedTranslatorCell.vue';import Returns from '/src/views/project/translation/components/TranslatorCompletionPopover.vue';const row={id:'demo-project',assignedTranslators:[{arrangementId:'demo-a',translatorName:'演示译员甲',dispatchOrderNo:'RC000123-TP261216-01',status:'sent',translatorReturnTime:'2026-12-17T15:00:00+08:00'},{arrangementId:'demo-b',translatorName:'演示译员乙',dispatchOrderNo:'RC000456-TP261216-01',status:'sent',translatorReturnTime:'2026-12-17T16:00:00+08:00'}]};createApp({render:()=>h('main',[h('h2','笔译项目／子订单 → 译员列'),h('table',[h('tr',[h('th','已分配译员'),h('th','译员回稿时间')]),h('tr',[h('td',[h(Names,{row})]),h('td',[h(Returns,{translators:row.assignedTranslators})])])])])}).use(router).mount('#app');""")
        expect(page.get_by_text('演示译员甲',exact=True)).to_be_visible();shot('dispatch-translator-columns',page.locator('main'))

        open_demo('payment',"""import Page from '/src/components/common/PaymentProofFields.vue';import Form from '/src/components/common/AppForm.vue';
        const form=ref(null),timing=ref({date:'2026-12-16'}),method=ref('演示收款账户'),proofs=ref('客户支付截图演示备注'),receipt=ref('信实到账核对备注');
        window.paymentDemo={range:()=>timing.value={start:'2026-12-15',end:'2026-12-16'},complete:()=>timing.value={date:'2026-12-16',transfer:{date:'2026-12-15',method:'微信支付',recipient:'demo-recipient',name:'演示收款人'}}};
        createApp({render:()=>h('main',[h('h2','价格与付款 → 全款／分次付款'),h(Form,{ref:form,model:{timing:timing.value,method:method.value}},()=>[h(Page,{timing:timing.value,'onUpdate:timing':v=>timing.value=v,method:method.value,'onUpdate:method':v=>method.value=v,proofs:proofs.value,'onUpdate:proofs':v=>proofs.value=v,receiptProofs:receipt.value,'onUpdate:receiptProofs':v=>receipt.value=v,path:'timing',methodPath:'method'}),h('button',{type:'button',onClick:()=>form.value.validate().catch(()=>{})},'核对必填项')])])}).use(router).mount('#app');""")
        expect(page.locator('.transfer-panel')).not_to_have_attribute('open','');shot('payment-date-default',page.locator('main'))
        page.evaluate('window.paymentDemo.range()');expect(page.get_by_placeholder('开始日期')).to_be_visible();shot('payment-date-range',page.locator('main'))
        page.locator('.transfer-panel summary').click();page.locator('.transfer-panel .el-switch').click();page.get_by_role('button',name='核对必填项',exact=True).click();expect(page.get_by_text('请选择接受人姓名',exact=True)).to_be_visible();shot('payment-transfer-required',page.locator('main'))
        page.evaluate('window.paymentDemo.complete()');page.get_by_role('button',name='核对必填项',exact=True).click();expect(page.locator('.el-form-item__error')).to_have_count(0);expect(page.locator('.transfer-panel').get_by_text('客户支付截图及备注',exact=True)).to_be_visible();expect(page.locator('.transfer-panel textarea')).to_have_value('客户支付截图演示备注');shot('payment-transfer-proof',page.locator('main'))

        for expired in [False,True]:
            open_demo('report-'+str(expired),"""import Page from '/src/views/schedule/components/DailyReportPanel.vue';createApp({render:()=>h('main',[h('h2','我的工作报告 → 补填期限'),h(Page,{reportDate:'2026-12-16'})])}).use(router).mount('#app');""")
            expect(page.get_by_text('已超过补填期限，该日工作报告仅可查看。' if expired else '请在下一个实际工作日结束前补填并确认提交；每天07:00换日。',exact=True)).to_be_visible()
            if expired:expect(page.get_by_role('button',name='提交报告',exact=True)).to_have_count(0)
            shot('report-makeup-expired' if expired else 'report-makeup-deadline',page.locator('.daily-report-panel'))
        assert not errors,errors
        browser.close()
    print('PASS: emoji insertion, mention ranges, independent pagination, manager filters, dispatch links and makeup expiry')


if __name__ == '__main__':run()
