"""四类项目发票金额直接采用结算金额；全模拟接口，不读写真实业务。"""
import json,re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]


def run():
    source=urlopen(BASE+'/src/components/common/FinanceInvoiceWorkspace.vue',timeout=20).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
    units=[]
    for index,amount in enumerate(('400.50','486.00','0.00')):
        project={'id':f'project-{index}','client_id':f'client-{index}','client_short_name':f'演示客户{index+1}',
                 'order_no':f'DEMO-{index+1}','project_name':'演示项目','payment_method':'individual','pricing_mode':'metric'}
        units.append({'id':f'unit-{index}','client_id':project['client_id'],'client_short_name':project['client_short_name'],
            'ledger_kind':'statement' if index==0 else 'project','ledger_label':'演示对账单' if index==0 else '演示项目',
            'ledger_root_ids':[project['id']],'audit_projects':[project],'ledger_amounts':{'CNY':amount},
            'totals_excl_tax':{},'totals_incl_tax':{'CNY':'999.00'},'invoice_required':True,
            'unit_invoice':{'invoice_status':'issued'},'invoice_version':'a'*64})
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ('translation','interpretation','annotation','recruitment'):
            writes=[]
            html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div>
            <script type="module">import {createApp,h} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';
            import Workspace from '/src/components/common/FinanceInvoiceWorkspace.vue';
            createApp({render:()=>h(Workspace,{modelValue:true,module:MODULE})}).use(ElementPlus).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue)).replace('module:MODULE','module:'+json.dumps(module))
            ctx=browser.new_context(viewport={'width':2200,'height':1050})
            ctx.add_init_script("localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));localStorage.setItem('user_id','demo-user')")
            def api(route):
                if route.request.method=='PUT':
                    assert '/invoice-parties/settlement-units/' in route.request.url
                    payload=route.request.post_data_json;writes.append(payload)
                    unit=next(row for row in units if row['id']==payload['unit_id'])
                    unit['unit_invoice']={key:payload[key] for key in ('invoice_status','proofs','customer_sent')}
                    unit['invoice_version']=str(len(writes)).zfill(64)
                    route.fulfill(json=unit);return
                assert route.request.method=='GET'
                value={'items':units} if '/invoice-parties/settlement-units/' in urlsplit(route.request.url).path else {'items':[],'allowed':False}
                route.fulfill(json=value)
            ctx.route(BASE+'/api/**',api)
            ctx.route(BASE+'/invoice-amount-test',lambda route:route.fulfill(content_type='text/html',body=html))
            page=ctx.new_page();errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(BASE+'/invoice-amount-test')
            table=page.locator('.finance-audit-table')
            expect(table).to_be_visible()
            for index,amount in enumerate(('400.50','486.00','0.00')):
                expect(table.locator('input.el-input__inner').nth(index)).to_have_value('CNY '+amount)
            expect(table.get_by_role('combobox',name='总价展示口径')).to_have_count(0)
            expect(table).not_to_contain_text('待计算')
            expect(table).not_to_contain_text('999.00')
            expect(table).to_contain_text('对账单总价')
            table.get_by_role('button',name='已开票',exact=True).first.click()
            page.locator('.invoice-lifecycle-dialog').get_by_role('button',name='打开发票',exact=True).click()
            editor=page.locator('.invoice-editor')
            expect(editor.get_by_role('button',name='保存发票',exact=True)).to_have_count(0)
            expect(editor.get_by_role('button',name='开票需求',exact=True)).to_have_count(0)
            switch=editor.get_by_role('switch')
            old_customer_sent=bool(units[0]['unit_invoice'].get('customer_sent'))
            with page.expect_response(lambda response:response.request.method=='PUT') as response:
                editor.locator('.el-switch').click()
            assert response.value.status==200
            expect(editor.get_by_role('status')).to_have_text('修改后自动保存')
            expect(switch).to_have_attribute('aria-checked',str(not old_customer_sent).lower())
            with page.expect_response(lambda response:response.request.method=='PUT') as response:
                editor.locator('textarea').last.fill('演示发票备注 '+module)
            assert response.value.status==200
            expect(editor.get_by_role('status')).to_have_text('修改后自动保存')
            assert writes and writes[-1]['proofs']=='演示发票备注 '+module,writes
            assert writes[-1]['customer_sent'] is not old_customer_sent
            # Reopening through the status entry verifies persisted automatic saves.
            table.get_by_role('button',name='已开票',exact=True).first.click()
            page.locator('.invoice-lifecycle-dialog').get_by_role('button',name='打开发票',exact=True).click()
            expect(editor).to_have_count(0)
            table.get_by_role('button',name='已开票',exact=True).first.click()
            page.locator('.invoice-lifecycle-dialog').get_by_role('button',name='打开发票',exact=True).click()
            expect(editor.locator('textarea').last).to_have_value('演示发票备注 '+module)
            assert not errors,errors
            page.screenshot(path=str(ROOT/f'frontend/public/help/20261210/invoice-{module}-billing-amount.png'),animations='disabled')
            ctx.close()
        browser.close()
    print('四类项目发票表：实际结算金额、零值、取消税价下拉、移除底部按钮、自动保存与重新打开回显通过')


if __name__=='__main__':run()
