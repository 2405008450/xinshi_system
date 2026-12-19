"""Actual Vue help screenshots, synthetic APIs and receipts; no business DB or messages."""
import json,re
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'frontend/public/help/20261217'
IMAGE='11111111-1111-4111-8111-111111111111'
RECEIPT='22222222-2222-4222-8222-222222222222'
TABLE=dict(layout='grid',elapsed_seconds=3.2,rows=[[dict(text=t,rowspan=1,colspan=1) for t in row] for row in [
    ['对方户名','交易日期','交易时间','贷方发生额'],['演示客户','2026-12-17','14:30:00','+1,000.00']]])
GROUPS={
    '公司账户':{'gz_gf':'（广州总公司）广发网银','sz_pa_web':'（深圳分公司）平安电脑网页版','sz_pa_mobile':'（深圳分公司）平安手机版','sh_gf':'（上海分公司）广发网银'},
    '个人银行':{k:'演示个人账户'+str(i+1) for i,k in enumerate(['zzf_icbc','zzf_boc','zzf_cmb','zzf_abc','ljq_boc','ljq_cmb'])},
    '其他账户':{'alipay':'演示支付宝','lulu':'演示微信一','shop':'演示微信二'}}


def run():
    def dep(path,name):
        text=urlopen(BASE+path,timeout=30).read().decode()
        return re.search(r'from ["\x27]([^"\x27]*/'+name+r'\.js[^"\x27]*)',text).group(1)
    vue=dep('/src/main.js','vue');router=dep('/src/router/index.js','vue-router');element=dep('/src/components/common/PaymentScreenshotsButton.vue','element-plus')
    accounts={k:dict(key=k,name=v) for group in GROUPS.values() for k,v in group.items()}
    target=dict(key='demo-unit',signature='demo-signature',module='translation',clientName='演示客户',label='TP-261217-007',period='2026-12 第1期',date='2026-12-17',amount='1000.00',remaining='1000.00',received='0.00',gap='0.00',paid=False,references=[dict(label='项目计费金额',amount='1000.00',gap='0.00')])
    entries=[dict(account='gz_gf',receipt=RECEIPT,image=IMAGE,line=2,payer='演示客户',amount='1000.00',at='2026-12-17T14:30:00+08:00',counterparty='尾号1234',fingerprint='demo-fingerprint',matched_client=True,target=None,excluded=False,reason='同额多单，需人工核对',reviewed_at='',history=[])]
    entries[0].update(extracted_at='2026-12-17T14:50:00+08:00')
    errors=[];writes=[];ocr=False;pending_image=False;pending_routes=[]
    original=ROOT/'scratch/dec17-receipt-demo.png'

    def api(route):
        nonlocal ocr
        req=route.request;path=urlsplit(req.url).path
        if path=='/api/finance-payment-screenshots':
            data=dict(groups=GROUPS,can_write=True,can_confirm=True,can_review_line=True,drafts={'gz_gf':dict(id=RECEIPT,revision=1,content=f'演示进账备注\n![截图](screenshot://{IMAGE})',results={IMAGE:dict(text='旧识别结果') if pending_image else TABLE})})
        elif path=='/api/finance-payment-screenshots/gz_gf/incoming':data=entries
        elif path=='/api/finance-payment-screenshots/gz_gf/files':data=dict(items=[],total=0,latest=None)
        elif path=='/api/finance-payment-screenshots/reconciliation/outstanding':
            data=[dict(**target,balances=[dict(currency='CNY',amount='1000.00',received='0.00',remaining='1000.00')])]
        elif '/incoming/' in path and req.method=='POST':
            action=req.post_data_json.get('action');writes.append(action)
            if action=='options':data=[target]
            else:
                r=entries[0]
                if action in ('exclude','restore'):r['excluded']=action=='exclude';r['reason']='人工剔除' if r['excluded'] else '恢复待核对'
                elif action=='manual':r.update(target=target,stage=req.post_data_json.get('stage','full'),reviewer='演示行政',reviewed_at='2026-12-17T15:00:00+08:00',resolution='人工确认',reason='')
                elif action=='cancel':r.update(target=None,reviewer='演示行政',resolution='已取消核对',reason='人工撤销',reviewed_at='2026-12-17T15:01:00+08:00')
                data=r
        elif '/source/' in path:data=TABLE
        elif '/ocr/' in path:
            if req.method=='GET':data=dict(phase='restoring',estimate=5,remaining=2,ahead=0)
            else:
                if pending_image:pending_routes.append(route);return
                ocr=True;data={IMAGE:TABLE}
        elif path=='/api/finance-payment-screenshots/gz_gf':data=[]
        elif path==f'/api/editor-screenshots/{IMAGE}':route.fulfill(path=str(original),content_type='image/png');return
        elif path=='/api/translation-customer-finance/statement-customer-groups':
            data=dict(total=1,items=[dict(id='demo-client',name='演示客户全称',short_name='演示客户',code='CL-DEMO',project_count=3,progress='partial',progress_revision=1,client_managers=['演示经理'])])
        elif path=='/api/invoice-parties/settlement-units/translation':
            items=[]
            for i,month in enumerate(['2026-12','2026-12','2026-11']):
                items.append(dict(id='demo-order-'+str(i),root_id='demo-order-'+str(i),order_no='TP-261217-00'+str(i+1),project_name='演示开票项目'+str(i+1),client_id='demo-client',client_short_name='演示客户',client_name='演示客户全称',client_code='CL-DEMO',project_status='confirmed',pricing_mode='fixed',currency='CNY',adjusted_total='1000',adjusted_total_incl_tax='1000',billing_tax_mode='incl_tax',effective_billing_tax_mode='incl_tax',billing_totals={'CNY':'1000'},totals_excl_tax={'CNY':'1000'},totals_incl_tax={'CNY':'1000'},billing_month=month,first_billing_period={'number':1},invoice_required=True,statement_required=False,children=[],prices=[],word_count_matrix={},payment_confirmation={'is_paid':False},invoice_status='unissued'))
            data=dict(items=items,total=len(items))
        elif path=='/api/client-contact-people':
            data=dict(can_view_contacts=True,contact_people=[dict(name='演示联系人',contact_method='邮箱：help@example.invalid',job_title='项目联络员',department='演示部门',company='演示客户',description='演示联系偏好',version='demo-version')])
        elif path.endswith('/page'):data=dict(items=[],total=0)
        elif path.endswith('/access'):data=dict(can_read=True,can_write=True)
        elif path.endswith('/options'):data=[]
        elif path=='/api/editor-drafts':data=dict(payload=None,revision=0)
        else:data=[]
        route.fulfill(json=data)

    def html(body):
        return '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>
        body{margin:0;padding:20px;font:14px/1.65 Arial,'Microsoft Yahei',sans-serif;color:#334155}h2{font-size:20px}main{max-width:1380px}#demo{font-size:12px;color:#64748b;margin-bottom:12px}.receipt-demo{border:1px solid #94a3b8;padding:20px;width:700px}.receipt-demo table{border-collapse:collapse;width:100%}.receipt-demo td,.receipt-demo th{border:1px solid #cbd5e1;padding:12px}</style>
        <div id="demo">操作帮助 · 真实组件 · 隔离演示数据</div><div id="app"></div><script type="module">
        import {createApp,h,ref,reactive} from VUE;import {createRouter,createMemoryHistory} from ROUTER;
        import '/src/styles/theme.css';import '/src/styles/common.css';import '/src/styles/controlSizing.css';
        import '/src/components/common/DraggableFormDialog.vue';
        localStorage.setItem('user_id','help-demo');localStorage.setItem('user_roles','["admin"]');localStorage.setItem('user_full_name','演示行政');
        localStorage.setItem('hr_management_user_id','help-demo');localStorage.setItem('hr_management_allowed','1');
        const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]});BODY</script>'''.replace('VUE',json.dumps(vue)).replace('ROUTER',json.dumps(router)).replace('BODY',body.replace("'element-plus'",json.dumps(element)))

    OUT.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        context=browser.new_context(viewport=dict(width=1600,height=1100),service_workers='block')
        def guard(route):
            if not route.request.url.startswith(BASE+'/'):route.abort()
            elif urlsplit(route.request.url).path.startswith('/api/'):api(route)
            else:route.continue_()
        context.route('**/*',guard)
        page=context.new_page();page.set_default_timeout(12000)
        page.on('pageerror',lambda e:(errors.append(str(e)),print('PAGEERROR',str(e),flush=True)))
        def open_demo(name,body):
            url=BASE+'/dec17-help-'+name;page.route(url,lambda r:r.fulfill(body=html(body),content_type='text/html'));page.goto(url)
        def shot(name,locator=None,folder=OUT):
            expect(page.locator('.el-loading-mask:visible')).to_have_count(0)
            if locator is None:page.screenshot(path=str(folder/(name+'.png')),full_page=True,animations='disabled')
            else:locator.screenshot(path=str(folder/(name+'.png')),animations='disabled')
            print(name,flush=True)

        open_demo('receipt-demo',"""createApp({render:()=>h('section',{class:'receipt-demo'},[h('h2','收款截图演示 · 非真实银行单据'),h('table',[h('tr',['对方户名','交易日期','交易时间','收入金额'].map(v=>h('th',v))),h('tr',['演示客户','2026-12-17','14:30:00','+1,000.00'].map(v=>h('td',v)))])])}).mount('#app');""")
        expect(page.locator('.receipt-demo')).to_be_visible();page.locator('.receipt-demo').screenshot(path=str(original))
        # 各收款账户放一笔不同的模拟流水，验证三类汇总的范围和独立筛选。
        for i,key in enumerate(list(accounts)[1:],1):
            entries.append(dict(entries[0],account=key,receipt=f'demo-{i}',image=f'image-{i}',line=i+2,
                                fingerprint=f'flow-{i}',payer=f'演示客户{i:02}',amount=f'{i}.00',currency='CNY',
                                target=dict(target,clientName=f'演示客户{i:02}',label=f'演示订单{i:02}'),reason=''))
        entries[1]['target'].update(possible_deposit_refund=True,deposit_amount='0.50')
        entries.append(dict(entries[2],image='repeat',target=None,duplicate_payment=entries[2]['target'],
                            duplicate_of={k:entries[2][k] for k in ('receipt','image','line')}))
        open_demo('ledger',"""import Page from '/src/components/common/BusinessFinanceLedgerDialog.vue';createApp({render:()=>h(Page,{modelValue:true})}).use(router).mount('#app');""")
        expect(page.get_by_role('tab',name='进账核对',exact=True)).to_have_attribute('aria-selected','true');expect(page.get_by_text('（广州总公司）广发网银',exact=True).first).to_be_visible();shot('incoming-ledger-entry',page.locator('.business-finance-ledger:visible'))
        tabs=page.locator('.app-secondary-tabs:visible').filter(has=page.locator('.incoming-group-summary'))
        summary=tabs.locator('.incoming-group-summary:visible')
        for title,items in GROUPS.items():
            tabs.get_by_role('tab',name=title,exact=True).click()
            expect(summary).to_have_count(1)
            expect(summary).not_to_have_attribute('open','')
            summary.get_by_text('进账汇总',exact=True).click()
            expect(summary.locator('.el-table__body tbody tr')).to_have_count(len(items))
            expect(summary.locator('.incoming-result:not([open]) > summary > b')).to_have_count(len(items))
            for name in items.values():
                expect(summary.locator('.el-table__body')).to_contain_text(name)
            total=sum(Decimal(r['amount']) for r in entries if r['account'] in items and not r.get('duplicate_payment'))
            expect(summary).to_contain_text(f'进账 {len(items)} 笔 · CNY {total:.2f}')
            expect(summary.locator('.bank > p button')).to_have_count(0)
            popup=page.locator('.el-select__popper.incoming-state-dropdown:visible')
            options=popup.locator('.incoming-state-option')
            if title=='公司账户':
                summary.get_by_text('全部核对状态',exact=True).click()
                counts=options.locator('.state-count')
                expect(counts).to_have_text(['2','1','0','0','0','0','1','0','1','0','0'])
                options.nth(1).click()
                expect(summary.locator('.el-table__body tbody tr')).to_have_count(1)
                expect(counts.first).to_have_text('2')
                shot('review-state',popup,OUT.parent/'20261219')
                options.first.click()
                expect(summary.locator('.el-table__body tbody tr')).to_have_count(3)
                popup.get_by_role('button',name='确认').click()
                summary.get_by_role('button',name='重置',exact=True).click()
                refund=summary.locator('.incoming-result > summary').filter(has_text='可能需退定金')
                refund.click()
                expect(summary.locator('.incoming-result[open]')).to_have_count(1)
                expect(summary.get_by_text('可能需退定金',exact=True)).to_be_visible()
                refund.click()
                expect(summary.locator('.incoming-result[open]')).to_have_count(0)
            if title=='个人银行':
                summary.locator('.incoming-search input').fill('演示客户04')
                expect(summary.locator('.el-table__body tbody tr')).to_have_count(1)
                summary.get_by_text('全部核对状态',exact=True).click()
                expect(options.first.locator('.state-count')).to_have_text('1')
                popup.get_by_role('button',name='确认').click()
        tabs.get_by_role('tab',name='核对汇总',exact=True).click()
        expect(tabs.locator('.bank:visible')).to_contain_text('进账 13 笔')
        expect(tabs.locator('.bank:visible .incoming-result:not([open]) > summary > b')).to_have_count(13)
        tabs.get_by_role('tab',name='个人银行',exact=True).click()
        expect(summary.locator('.incoming-search input')).to_have_value('演示客户04')
        tabs.get_by_role('tab',name='公司账户',exact=True).click()
        summary.locator('.incoming-result > summary').filter(has_text='未匹配结算单元').click()
        expect(summary.get_by_role('button',name='查看近似匹配结果',exact=True)).to_be_visible()
        summary.get_by_text('进账汇总',exact=True).click()
        del entries[1:]
        gz=page.locator('details').filter(has=page.locator('summary').filter(has_text='（广州总公司）广发网银')).first
        gz.locator('summary').first.click()
        expect(gz.locator('details.receipt-panel:not([open])')).to_have_count(2)
        gz.get_by_text('进账核对',exact=True).click()
        gz.locator('.incoming-result > summary').click()
        expect(gz.get_by_role('button',name='查看近似匹配结果',exact=True)).to_be_visible()
        assert writes.count('options')==1, '进账汇总和银行应共用候选查询'
        gz.get_by_text('进账核对',exact=True).click()
        gz.get_by_text('进账截图',exact=True).click()
        expect(gz.get_by_role('button',name=re.compile('已读取完成')).first).to_be_visible();shot('receipt-account-actions',page.locator('.business-finance-ledger:visible'))
        gz.get_by_role('button',name=re.compile('已读取完成')).first.click()
        dialog=page.get_by_role('dialog',name='进账截图与原表还原',exact=True)
        expect(dialog.get_by_role('table',name='收款截图还原表格')).to_be_visible();shot('receipt-original-table',dialog)
        dialog.get_by_role('button',name='剔除此行',exact=True).click();expect(dialog.get_by_role('button',name='恢复行',exact=True)).to_be_visible();shot('receipt-excluded-row',dialog)
        dialog.get_by_role('button',name='恢复行',exact=True).click();dialog.get_by_role('button',name='关闭窗口',exact=True).click()

        pending_image=True
        open_demo('progress',"""import Page from '/src/components/common/PaymentScreenshotsButton.vue';createApp({render:()=>h('main',[h('h2','进账截图 → 历史截图重新还原'),h(Page)])}).use(router).mount('#app');""")
        gz=page.locator('details').filter(has=page.locator('summary').filter(has_text='（广州总公司）广发网银')).first
        gz.locator('summary').first.click()
        gz.get_by_text('进账截图',exact=True).click()
        gz.get_by_role('button',name='还原原表',exact=True).click()
        progress_dialog=page.get_by_role('dialog',name='进账截图与原表还原',exact=True)
        expect(progress_dialog.get_by_text(re.compile('正在还原表格'))).to_be_visible();shot('receipt-ocr-progress',progress_dialog)
        pending_image=False
        for route in pending_routes:route.fulfill(json={IMAGE:TABLE})
        expect(progress_dialog.get_by_role('table',name='收款截图还原表格')).to_be_visible()

        entries[0]['reason']='没有交易时间前的同金额结算单元'
        target.update(mid_options=[dict(mid_no=1),dict(mid_no=2)],amount='2000.00',remaining='2000.00',gap='1000.00',
                      references=[dict(label='项目计费金额',amount='2000.00',gap='1000.00')])
        examples=[entries[0],dict(entries[0],line=3,payer='演示客户乙',amount='280.00',fingerprint='demo-2')]
        open_demo('review',"""import Page from '/src/components/common/IncomingReview.vue';const rows=ref(ENTRIES);window.refreshDemo=()=>rows.value=JSON.parse(JSON.stringify(ENTRIES));createApp({render:()=>h('main',[h('h2','查账追账 → 进账核对'),h(Page,{entries:rows.value,accounts:ACCOUNTS,keys:['gz_gf'],admin:true,revision:0,onSaved:()=>window.refreshDemo()})])}).use(router).mount('#app');""".replace('ENTRIES',json.dumps(examples,ensure_ascii=False)).replace('ACCOUNTS',json.dumps(accounts,ensure_ascii=False)))
        results=page.get_by_role('button',name='查看近似匹配结果',exact=True)
        statuses=page.locator('.incoming-result > summary')
        expect(statuses).to_have_count(2)
        expect(results).to_have_count(0)
        page.get_by_role('button',name='人工匹配',exact=True).first.click()
        expect(results).to_have_count(1)
        page.locator('.batch-match .el-checkbox').click()
        shot('incoming-batch-match',page.locator('main'))
        page.get_by_role('button',name=re.compile('批量人工匹配')).click()
        expect(results).to_have_count(1)
        statuses.first.click()
        expect(results).to_have_count(0)
        page.get_by_role('button',name='编辑',exact=True).click()
        page.get_by_role('button',name='编辑此笔',exact=True).first.click()
        expect(page.locator('.entry-editor')).to_be_visible()
        shot('incoming-edit',page.locator('main'))
        page.get_by_role('button',name='结束编辑',exact=True).click()
        statuses.first.click()
        results.first.click()
        match_dialog=page.locator('.incoming-match-dialog:visible')
        expect(page.get_by_role('button',name='选择',exact=True)).to_be_visible();shot('incoming-match-options',match_dialog)
        page.get_by_role('button',name='选择',exact=True).click()
        match_dialog.locator('.match-form .el-select').click()
        expect(page.get_by_role('option',name='进度款2',exact=True)).to_be_visible()
        shot('incoming-stage-numbers',page.locator('.el-select__popper:visible'))
        page.get_by_role('option',name='进度款2',exact=True).click()
        page.get_by_placeholder('请说明这笔进账与所选结算单元的对应依据',exact=True).fill('演示核对，已确认付款方、账期和金额一致。')
        expect(page.get_by_role('button',name='确认登记',exact=True)).to_be_visible();shot('incoming-stage-confirm',match_dialog)
        page.get_by_role('button',name='确认登记',exact=True).click();expect(page.get_by_text('确认核对结果',exact=True)).to_be_visible();shot('incoming-confirm-prompt',page.locator('.el-message-box:visible'))
        page.locator('.el-message-box:visible .el-message-box__btns button').first.click()

        open_demo('summary',"""import Page from '/src/components/common/IncomingReview.vue';createApp({render:()=>h('main',[h('h2','进账核对 → 核对汇总'),h(Page,{entries:ENTRIES,accounts:ACCOUNTS,keys:['gz_gf'],admin:true,summary:true,revision:0})])}).use(router).mount('#app');""".replace('ENTRIES',json.dumps(entries,ensure_ascii=False)).replace('ACCOUNTS',json.dumps(accounts,ensure_ascii=False)))
        expect(page.get_by_text('未结清结算单元',exact=True)).to_be_visible();shot('incoming-reconciliation-summary',page.locator('main'))
        page.get_by_role('button',name=re.compile('高级筛选')).click();expect(page.get_by_text('进账条件',exact=True)).to_be_visible();shot('incoming-filters',page.locator('.el-popover:visible'))

        open_demo('special',"""import Page from '/src/components/common/SpecialSettlementSummary.vue';import {ElMessageBox} from 'element-plus';const data=ref({original:{CNY:6500},actual:{CNY:6000},difference:{CNY:-500},reason:'经确认的特殊结算优惠',pending:false});createApp({render:()=>h('main',[h('h2','四类项目 → 特殊结算'),h(Page,{summary:data.value,editable:true,onReason:()=>ElMessageBox.prompt('实际结算金额与原项目计费金额不一致，请填写原因。','结算差额原因',{inputValue:data.value.reason,inputValidator:v=>!!v?.trim()||'请填写差额原因'}).then(({value})=>data.value.reason=value).catch(()=>{})})])}).use(router).mount('#app');""")
        expect(page.locator('.special-summary')).to_contain_text('CNY -500');shot('special-settlement-amounts',page.locator('main'))
        page.get_by_role('button',name='修改差额原因',exact=True).click();expect(page.locator('.el-message-box:visible')).to_be_visible();shot('special-difference-reason',page.locator('.el-message-box:visible'));page.locator('.el-message-box:visible .el-message-box__btns button').first.click()
        open_demo('discount',"""import Page from '/src/components/common/CustomerFinanceAggregateSummary.vue';import Form from '/src/components/common/AppForm.vue';const d=ref(90),n=ref(880),ni=ref(880),di=ref(90);const order={currency:'CNY',pricingMode:'metric',priceAggregate:false,billingTaxMode:'incl_tax',calculatedTotalsExclTax:{CNY:1000},calculatedTotalsInclTax:{CNY:1000},totalsExclTax:{CNY:880},totalsInclTax:{CNY:880},billingTotals:{CNY:880}};createApp({render:()=>h('main',[h('h2','价格与付款 → 总价、折扣及手工调整'),h(Form,{model:order},()=>h(Page,{order,discountExcl:d.value,'onUpdate:discountExcl':v=>d.value=v,discountIncl:di.value,'onUpdate:discountIncl':v=>di.value=v,excl:n.value,'onUpdate:excl':v=>n.value=v,incl:ni.value,'onUpdate:incl':v=>ni.value=v}))])}).use(router).mount('#app');""")
        expect(page.get_by_text('折后金额 CNY 900.00',exact=True)).to_be_visible();shot('discount-adjusted-amount',page.locator('main'))
        open_demo('invoice',"""import Group from '/src/components/common/CustomerStatementClientGroup.vue';import Invoice from '/src/components/common/FinanceInvoiceWorkspace.vue';const scope=ref(null);createApp({render:()=>h('main',[h('h2','对账单 → 当前月份／账期 → 发票'),h(Group,{month:'2026-12',periodNumber:1,required:true,onInvoice:v=>scope.value=v}),scope.value?h(Invoice,{modelValue:true,module:'translation',statementFilter:scope.value,'onUpdate:modelValue':v=>{if(!v)scope.value=null}}):null])}).use(router).mount('#app');""")
        expect(page.get_by_role('button',name='发票',exact=True)).to_be_visible();shot('statement-client-invoice-entry',page.locator('main'))
        page.get_by_role('button',name='发票',exact=True).click();expect(page.locator('.settlement-invoice-workspace:visible')).to_be_visible();expect(page.locator('.settlement-invoice-workspace:visible .el-table__body tbody tr')).to_have_count(2);expect(page.locator('.settlement-invoice-workspace:visible .el-alert--error')).to_have_count(0);shot('statement-scoped-invoice',page.locator('.settlement-invoice-workspace:visible'))

        open_demo('cats',"""import Picker from '/src/components/chat/ChatEmojiPicker.vue';const field=ref(null);createApp({render:()=>h('main',{style:'width:800px'},[h('h2','聊天 → 常用小猫表情'),h('textarea',{ref:field,rows:3,style:'width:100%'}),h(Picker,{input:{textarea:field.value}})])}).use(router).mount('#app');""")
        page.get_by_role('button',name='表情',exact=True).click();expect(page.locator('.chat-emoji-grid button')).to_have_count(32);shot('chat-common-cats',page.locator('.chat-emoji-popover:visible'))
        open_demo('mixed',"""import Text from '/src/components/chat/ChatFormattedText.vue';import {commonEmoji,chatEmojiGroups} from '/src/utils/chatEmoji.js';const content='收到，马上核对。'+commonEmoji[0].text+' '+commonEmoji.find(v=>v.face==='bow').text+' '+chatEmojiGroups[1].items[0].text;createApp({render:()=>h('main',{style:'width:850px;padding:20px;border:1px solid #dbe3ed'},[h('h2','聊天正文：文字和多张贴图混排'),h(Text,{message:{id:'demo-message',content}})])}).use(router).mount('#app');""")
        expect(page.locator('.chat-sticker')).to_have_count(3);shot('chat-mixed-stickers',page.locator('main'))
        open_demo('unread',"""import Page from '/src/components/chat/ChatRecentGroups.vue';const sessions=[{key:'translation:demo',projectType:'translation',projectId:'demo',title:'演示资料翻译',subtitle:'TP-DEMO-001',memberCount:3,mentionUnread:1,mentionAllUnread:0,unread:1,lastMessage:{senderName:'演示同事',createdAt:'2026-12-17T15:00:00+08:00',preview:'最新消息已读，较早提及仍未读',mentionsMe:false}}];createApp({render:()=>h('main',{style:'width:650px;border:1px solid #dbe3ed;padding:14px'},[h('h2','近期群聊：仍有未读提及，名称持续标红'),h(Page,{sessions})])}).use(router).mount('#app');""")
        expect(page.get_by_text('演示资料翻译',exact=True)).to_be_visible();shot('chat-remaining-mention-red',page.locator('main'))
        open_demo('mention-input',"""import Page from '/src/components/chat/DiscussionMentionInput.vue';const text=ref('');createApp({render:()=>h('main',{style:'width:850px;padding:18px;border:1px solid #dbe3ed'},[h('h2','讨论输入框 → 全角＠选人及标点识别'),h(Page,{modelValue:text.value,'onUpdate:modelValue':v=>text.value=v,roomId:'demo-room',users:[{id:'demo-person',name:'演示同事'}]})])}).use(router).mount('#app');""")
        page.locator('.discussion-mention-input textarea').fill('＠');expect(page.get_by_role('listbox',name='选择讨论提及人员',exact=True)).to_be_visible();shot('chat-mention-select',page.locator('main'))
        page.get_by_role('option').filter(has_text='演示同事').click();expect(page.locator('textarea')).to_have_value('@演示同事 ');page.locator('textarea').fill('@演示同事，请核对。');shot('chat-mention-punctuation',page.locator('main'))
        open_demo('contact',"""import Page from '/src/components/common/ProjectClientContactFields.vue';import Form from '/src/components/common/AppForm.vue';const fields=reactive({contactName:'演示联系人',contactMethod:'',contactDescription:'',contactJobTitle:'',contactDepartment:'',contactCompany:'',contactsVisible:false,contactVersion:null,contactEdits:null});createApp({render:()=>h('main',[h('h2','笔译项目 → 客户联系人详细信息'),h(Form,{model:fields},()=>h(Page,{clientId:'demo-client',...fields,...Object.fromEntries(Object.keys(fields).map(k=>['onUpdate:'+k,v=>fields[k]=v]))}))])}).use(router).mount('#app');""")
        page.get_by_text('联系人详细信息（职位、部门、联系方式等）',exact=True).click();expect(page.get_by_placeholder('请输入职位（选填）')).to_have_value('项目联络员');shot('project-contact-current-details',page.locator('main'))
        test_rows=[{**entries[0],'line':i+2,'payer':'演示分页'+str(i)} for i in range(25)]
        open_demo('review-pages',"""import Page from '/src/components/common/IncomingReview.vue';createApp({render:()=>h('main',[h(Page,{entries:ENTRIES,accounts:ACCOUNTS,keys:['gz_gf'],admin:false})])}).use(router).mount('#app');""".replace('ENTRIES',json.dumps(test_rows,ensure_ascii=False)).replace('ACCOUNTS',json.dumps(accounts,ensure_ascii=False)))
        expect(page.locator('.el-table__body tbody tr')).to_have_count(20)
        page.locator('.el-pagination .el-select').click();page.get_by_role('option',name='10/page',exact=True).click()
        expect(page.locator('.el-table__body tbody tr')).to_have_count(10)
        page.locator('.el-pagination .el-pager li').filter(has_text=re.compile('^2$')).click()
        expect(page.locator('.el-table__body tbody tr').first).to_contain_text('演示分页10')
        assert not errors,errors
        assert 'exclude' in writes and 'restore' in writes and 'options' in writes
        assert 'manual' not in writes,'Help capture must stop before saving a payment.'
        browser.close()
    print('PASS: receipt preview, row restore, manual choices, special amounts, invoice scope, cats and unread state')


if __name__=='__main__':run()
