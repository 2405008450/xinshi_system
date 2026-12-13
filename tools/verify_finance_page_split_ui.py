"""在本机 Vite 上挂载真实笔译财务、付款匹配、对账和发票组件，业务接口全部模拟。"""
import json
import re
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

BASE = 'http://localhost:3000'
ROUTE = '/finance-split-test'
HTML = """<!doctype html><meta charset="utf-8">
<link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
<div id="app"></div>
<script type="module">
import {createApp,h,ref} from VUE
import {createRouter,createWebHistory} from ROUTER
import ElementPlus from '/node_modules/.vite/deps/element-plus.js'
import Finance from '/src/views/project/translation/CustomerFinance.vue'
import Statement from '/src/components/common/CustomerStatementWorkspace.vue'
import BackupStatement from '/src/components/common/statementBackup/BackupCustomerStatementWorkspace.vue'
import BackupFinance from '/src/components/common/statementBackup/BackupCustomerFinance.vue'
import Invoice from '/src/components/common/FinanceInvoiceWorkspace.vue'
import Match from '/src/components/common/PaymentOrderMatchDialog.vue'
import DraggableFormDialog from '/src/components/common/DraggableFormDialog.vue'
import {getCustomerFinanceProject} from '/src/api/translationCustomerFinance.js'
const {item}=await getCustomerFinanceProject('source')
const view=ref('finance'), finance=ref()
window.showView=key=>{view.value=key}
window.openPricing=()=>finance.value.openOrderPricing(item)
const app=createApp({render(){
  if(view.value==='finance')return h(Finance,{ref:finance})
  if(view.value==='preview')return h(Finance,{key:'preview',statementClientView:true,clientId:'client'})
  if(view.value==='statement')return h(Statement,{clientId:'client',focusBoardId:'board'})
  if(view.value==='backup')return h(BackupStatement,{clientId:'client',focusBoardId:'board'})
  if(view.value==='backup-preview')return h(BackupFinance,{statementClientView:true,clientId:'client'})
  if(view.value==='match')return h(Match,{title:'匹配原单及拆页子单金额',orders:[item],orderIds:[]})
  return h(Invoice,{module:'translation',modelValue:true,query:{only_mine:false}})
}})
app.use(createRouter({history:createWebHistory(),routes:[{path:'/finance-split-test',component:{render:()=>null}}]}))
app.use(ElementPlus).component('DraggableFormDialog',DraggableFormDialog).mount('#app')
</script>"""


def order(is_source):
    return dict(id='source' if is_source else 'child', root_id='source',
                order_no='DEMO-001' if is_source else 'DEMO-001.001', project_name='测试文档.pdf',
                payment_method='individual', client_id='client', client_short_name='模拟客户',
                pricing_mode='metric', billing_tax_mode='excl_tax', invoice_required=True,
                language_pair='简中→英语', billing_month='2026-12',
                page_split=dict(role='source' if is_source else 'child',
                                label='已拆页 · 原单剩余 3/5 页，单独计价' if is_source else
                                '拆页子单 · DEMO-001 第 4、5 页，单独计价'),
                word_count_matrix={'company': {'pages': 3 if is_source else 2}},
                prices=[dict(id='p', language_pair='简中→英语', currency='CNY', unit_size=1, metric='company_pages',
                             tax_prices={'unit_price_excl_tax': 10 if is_source else 20})],
                billing_totals={'CNY': '70' if is_source else '40'},
                totals_excl_tax={'CNY': '70' if is_source else '40'}, totals_incl_tax={},
                children=[order(False)] if is_source else [])


def run():
    with urlopen(BASE+'/src/views/project/ProjectWorkspace.vue', timeout=30) as response:
        compiled = response.read().decode()

    def dep(name):
        return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)', compiled).group(1))

    html = HTML.replace('from VUE', 'from '+dep('vue')).replace('from ROUTER', 'from '+dep('vue-router'))
    source = order(True)
    source['page_split_own'] = dict(billing_totals={'CNY': '30'}, totals_excl_tax={'CNY': '30'})
    rows = [dict(order_no=item['order_no'], project_name=item['project_name'], page_split=item['page_split'],
                 root_id='source', currency='CNY', quantity=qty, unit_price=price, basis='pages',
                 subtotal=qty*price, task_ids=[], line_id=item['id'])
            for item, qty, price in [(source, 3, 10), (source['children'][0], 2, 20)]]
    statement = dict(client_name='模拟客户', title='测试对账单', month='2026-12', rows=rows,
                     pending=[], settings={}, totals={'CNY': '70'})
    board = dict(id='board', name='测试', status='active', statement=statement, x=0, y=0)
    unit = dict(**source, ledger_kind='project', ledger_label='测试', ledger_amounts={'CNY': '70'},
                ledger_root_ids=['source'], ledger_months=['2026-12'], audit_projects=[source],
                unit_invoice={'invoice_status': 'issued', 'proofs': '模拟发票记录'})
    errors, modes = [], []

    def handle(route):
        req = route.request
        url = urlsplit(req.url)
        if not req.url.startswith(BASE+'/'):
            return route.abort()
        if url.path.startswith('/api/'):
            data = dict(items=[], total=0, clients=[], sub_clients=[], periods=[], allowed=False)
            if url.path.endswith('/translation-customer-finance/project/source'):
                data = dict(item=source, version='v', payment={'payments': []})
            elif url.path.endswith('/translation-customer-finance/page'):
                data = dict(items=[source], total=1)
            elif url.path.endswith('/translation-statement-workspaces/client'):
                modes.append(parse_qs(url.query)['mode'][0])
                data = dict(client_id='client', revision=1, documents=[board], payload={'tasks': {}})
            elif '/invoice-parties/settlement-units/' in url.path:
                data = dict(items=[unit])
            return route.fulfill(json=data)
        if req.method == 'GET' and url.path == ROUTE:
            return route.fulfill(content_type='text/html', body=html)
        if req.method == 'GET' and url.path.startswith(('/src/', '/node_modules/', '/@', '/assets/')):
            return route.continue_()
        return route.abort()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        ctx = browser.new_context(viewport={'width': 1760, 'height': 1000}, service_workers='block')
        ctx.add_init_script("""localStorage.setItem('user_id','test')
            localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:write']))
            localStorage.setItem('customer-statement-order-display:test','parents')""")
        ctx.route('**/*', handle)
        page = ctx.new_page()
        page.on('pageerror', lambda e: errors.append(e.stack or str(e)))
        page.set_default_timeout(15000)
        try:
            page.goto(BASE+ROUTE)
            expect(page.locator('#app [data-split-role="source"]').first).to_be_visible(timeout=20000)
            expect(page.locator('#app [data-split-role="child"]').first).to_be_visible()
            row = page.locator('tr').filter(has_text='已拆页').first
            assert row.locator('select[aria-label="计价方式"] option').all_text_contents() == ['工作量', '固定收费']
            expect(row.locator('.finance-project-amount')).to_contain_text('30.00')
            page.evaluate('window.openPricing()')
            editor = page.locator('.customer-finance-dialog:visible').first
            expect(editor.locator('[data-split-role="source"]').first).to_be_visible()
            expect(editor.get_by_text('同步到本订单同语种同单位的各级子订单…')).to_have_count(0)
            page.evaluate("window.showView('match')")
            match = page.locator('.el-dialog:visible').filter(has_text='匹配原单及拆页子单金额')
            match.locator('.el-table__expand-icon').first.click()
            match.locator('.el-checkbox').first.click()
            expect(match.locator('p').filter(has_text='已选')).to_contain_text('CNY 30.00')
            match.locator('.el-checkbox').last.click()
            expect(match.locator('p').filter(has_text='已选')).to_contain_text('CNY 70.00')
            for preview, statement_view in [('preview', 'statement'), ('backup-preview', 'backup')]:
                page.evaluate("v=>window.showView(v)", preview)
                expect(page.locator('#app [data-split-role="child"]').first).to_be_visible()
                expect(page.locator('#app tr.finance-order-split-row .el-table__expand-icon').first).not_to_be_visible()
                page.evaluate("v=>window.showView(v)", statement_view)
                expect(page.get_by_text('含拆页项目。', exact=False).first).to_be_visible()
                for role in ('source', 'child'):
                    expect(page.locator('.statement-paper [data-split-role="'+role+'"]:visible').first).to_be_visible()
                    expect(page.locator('.statement-print-source [data-split-role="'+role+'"]')).to_have_count(1)
            assert modes == ['parents', 'parents'], modes
            page.evaluate("window.showView('invoice')")
            expect(page.locator('.finance-audit-table [data-split-role="source"]').first).to_be_visible()
            page.locator('.finance-audit-table').get_by_role('button', name='已开票', exact=True).first.click()
            expect(page.locator('.invoice-lifecycle-dialog [data-split-role="source"]')).to_be_visible()
            page.locator('.invoice-lifecycle-dialog').get_by_role('button', name='打开发票', exact=True).click()
            expect(page.locator('.invoice-editor [data-split-role="source"]')).to_be_visible()
            assert not errors, errors
            print('财务、计价、付款匹配、仅母单对账与打印、发票结算已验证。')
        except Exception:
            print(errors[:1], page.locator('body').inner_text()[:300])
            raise
        finally:
            browser.close()


if __name__ == '__main__':
    run()
