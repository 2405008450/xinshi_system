"""使用真实组件和现有隔离验收场景生成帮助截图；所有业务接口均模拟。"""
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'frontend/public/help/20261201'
BASE='http://localhost:3000'


def run_fixture(name,cases,replacements):
    path=ROOT/'tools'/name
    source=path.read_text(encoding='utf-8')
    for before,after in replacements:
        if before not in source:raise RuntimeError('截图检查点已变化：'+before[:90])
        source=source.replace(before,after)
    arguments=sys.argv
    try:
        sys.argv=[str(path),*cases]
        exec(compile(source,str(path),'exec'),{'__name__':'__main__','__file__':str(path)})
    finally:sys.argv=arguments


def capture_consultation():
    shot=lambda name:f"str(__import__('pathlib').Path('frontend/public/help/20261201/{name}.png'))"
    run_fixture('verify_consultation_translation_orders_ui.py',['single-convert','folder-save','converted'],[
        ("draft.get_by_role('textbox',name='项目名称（文件名）',exact=True).fill('原文修订.pdf')", "draft.get_by_role('textbox',name='项目名称（文件名）',exact=True).fill('原文修订.pdf')\n   draft.screenshot(path="+shot('consultation-single-draft')+",animations='disabled')"),
        ("quote.get_by_role('textbox',name='说明/报价条件',exact=True).fill('报价备注')", "quote.get_by_role('textbox',name='说明/报价条件',exact=True).fill('报价备注')\n   quote.screenshot(path="+shot('consultation-quotation')+",animations='disabled')"),
        ("confirm.get_by_role('textbox',name='客户特殊要求',exact=True).fill('特殊要求')", "confirm.get_by_role('textbox',name='客户特殊要求',exact=True).fill('特殊要求')\n   confirm.screenshot(path="+shot('consultation-confirmation')+",animations='disabled')"),
        ("expect(draft).to_contain_text('EQ/TP-261201-001.002.001')", "expect(draft).to_contain_text('EQ/TP-261201-001.002.001')\n   draft.screenshot(path="+shot('consultation-folder-draft')+",animations='disabled')"),
        ("expect(editor.get_by_role('textbox',name='临时订单号',exact=True)).to_have_value('EQ/TP-261201-001')", "expect(editor.get_by_role('textbox',name='临时订单号',exact=True)).to_have_value('EQ/TP-261201-001')\n   editor.locator('.consultation-translation-orders').screenshot(path="+shot('consultation-converted')+",animations='disabled')"),
    ])


def capture_mother():
    run_fixture('verify_translation_mother_entry_ui.py',['single'],[
        ("dialog.get_by_role('button',name='保存',exact=True).click()", "dialog.screenshot(path='frontend/public/help/20261201/translation-mother-entry.png',animations='disabled')\n  dialog.get_by_role('button',name='保存',exact=True).click()"),
    ])


def capture_finance(capture_pending=False):
    compiled=urlopen(BASE+'/src/main.js').read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
    html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><div id="app" style="padding:20px;max-width:1250px"></div><script type="module">
    import {createApp,h} from VUE;import Workspace from '/src/components/common/CustomerStatementWorkspace.vue';import Tax from '/src/components/common/InvoiceTaxGuidance.vue';import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
    const tax=location.search.includes('tax');createApp({render:()=>h('main',[h('h2',tax?'财务管理 · 发票':'财务管理 · 对账单'),h('p','帮助演示，非真实客户及账户资料'),tax?h(Tax):h(Workspace,{clientId:'demo-client',billingMonth:'2026-12',lockMonth:true})])}).component('AppForm',AppForm).component('DraggableFormDialog',Dialog).mount('#app')</script>'''.replace('VUE',json.dumps(vue))
    statement=dict(company='演示公司',subject_key='guangzhou',title='对账单',client_name='演示客户',month='2026-12',months=['2026-12'],rows=[],totals={},pending=[],settings={'bank_name':'演示银行（非真实账户）','account_name':'演示公司','account_number':'0000（演示）'},tax_included=False)
    if capture_pending:
        statement['rows']=[dict(order_no='TP-261201-001',line_id='demo-1',task_ids=[],project_name='演示翻译项目',received_date='2026-12-01',language_pair='中文→英语',quantity=None,unit_price='0.25',unit_size=1,currency='CNY',subtotal=None,basis='客户统计·字符数',remarks=''),dict(order_no='TP-261201-002',line_id='demo-2',task_ids=[],project_name='已补录项目（旧单据示例）',received_date='2026-12-01',language_pair='中文→英语',quantity='1000',unit_price='0.25',unit_size=1,currency='CNY',subtotal=None,basis='我司统计·字数',remarks='')]
        statement['pending']=['TP-261201-001：金额待补录','TP-261201-002：金额待补录']
    board=dict(id='demo-board',name='12月演示对账单',month='2026-12',months=['2026-12'],status='draft',period_number=1,statement=statement,position={'x':0,'y':0,'width':1100,'height':650})
    state=dict(client_id='demo-client',revision=1,documents=[board],payload={'tasks':{},'boards':[board]},pending_tasks=[],capabilities={'edit_content':True},private_settings_available=True)
    def api(route):
        path=route.request.url.split('?')[0]
        value=state if '/translation-statement-workspaces/' in path and not path.endswith('/periods') else {'items':[]}
        route.fulfill(content_type='application/json',body=json.dumps(value,ensure_ascii=False))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1360,'height':950},device_scale_factor=1)
        page.add_init_script("localStorage.setItem('user_id','help-demo');localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_permissions','[\"projects:read\",\"projects:write\"]')")
        page.route(re.compile(r'^http://localhost:3000/api/'),api)
        page.route(BASE+'/dec01-finance-help*',lambda r:r.fulfill(content_type='text/html',body=html))
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(BASE+'/dec01-finance-help')
        button=page.get_by_role('button',name='更新账户/印章',exact=True);expect(button).to_be_visible()
        if capture_pending:
            notice=page.get_by_label('对账单待补原因');expect(notice).to_contain_text('2 行金额待补')
            expect(notice).to_contain_text('所选计价口径的工作量未登记')
            expect(notice).to_contain_text('可能尚未更新单据快照')
            notice.locator('summary').click();expect(notice).to_contain_text('母子结构变化')
            page.screenshot(path=str(OUT/'statement-pending-reasons.png'),animations='disabled')
            assert page.locator('.statement-print-source .statement-pending-notice').count()==0
            page.get_by_role('button',name='最大化查看对账单：12月演示对账单').click()
            expect(page.locator('.statement-maximized-view').get_by_label('对账单待补原因')).to_be_visible()
            assert not errors,errors
            browser.close()
            return
        page.locator('#app').screenshot(path=str(OUT/'statement-materials-entry.png'),animations='disabled')
        page.get_by_role('button',name=re.compile('对账单主体')).click()
        expect(page.get_by_role('menuitem',name='上海分公司',exact=True)).to_be_visible()
        page.screenshot(path=str(OUT/'statement-subject-choice.png'),animations='disabled')
        page.goto(BASE+'/dec01-finance-help?tax')
        guidance=page.locator('.invoice-tax-guidance');expect(guidance).to_be_visible()
        page.locator('#app').screenshot(path=str(OUT/'invoice-tax-entry.png'),animations='disabled')
        guidance.locator('summary').click();guidance.screenshot(path=str(OUT/'invoice-tax-guidance.png'),animations='disabled')
        assert not errors,errors
        browser.close()


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    capture_consultation();capture_mother();capture_finance()
    print('PASS: consultation, conversion, quotation, mother project, statement materials and invoice guidance screenshots')
