"""Four financial modules, six entry types; all requests use mocked business data."""
import argparse,json,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'frontend/public/help/20261212'
LABELS = {'translation': '笔译', 'interpretation': '口译', 'annotation': '标注', 'recruitment': '招聘'}


def demo_unit(module):
    label = LABELS[module]
    project = {
        'id': 'demo-project', 'root_id': 'demo-project', 'module': module,
        'order_no': 'DEMO-001', 'project_name': label + '示例项目', 'payment_method': 'individual',
        'client_id': 'demo-client', 'client_short_name': label + '示例客户',
        'client_primary_manager_names': [label + '演示经理'], 'client_manager': '登记经理',
        'billing_month': '2026-12', 'first_billing_period': {'month': '2026-12', 'number': 1},
        'totals_excl_tax': {'CNY': '200'}, 'billing_totals': {'CNY': '200'},
        'payload': {'rates': [], 'settlement': {'payment_status': 'unrecorded'}},
    }
    return {
        **project, 'ledger_kind': 'statement', 'ledger_label': label + '演示对账单',
        'ledger_board_id': 'demo-board', 'ledger_root_ids': [project['id']], 'ledger_months': ['2026-12'],
        'ledger_orders': [project], 'audit_projects': [project], 'ledger_amounts': project['billing_totals'],
        'ledger_received_totals': {}, 'ledger_payment_difference': {'CNY': '-200'},
    }


def check_quotation_draft(page, control, picker, label):
    title = page.locator('.customer-quotation-dialog .el-form-item').filter(has_text='报价单标题').locator('input')
    default_title = ('翻译' if label == '笔译' else label) + '服务报价单'
    expect(title).to_have_value(default_title)
    title.fill(label + '临时报价')
    control.locator('.el-button').click()
    picker.get_by_text('仅项目登记经理', exact=True).click()
    apply = picker.get_by_role('button', name='确定', exact=True)
    apply.click()
    page.get_by_role('button', name='继续编辑', exact=True).click()
    expect(picker).to_be_visible()
    expect(title).to_have_value(label + '临时报价')
    expect(control).to_contain_text('客户主负责人或项目登记经理')
    apply.click()
    page.get_by_role('button', name='放弃修改', exact=True).click()
    expect(picker).not_to_be_visible()
    expect(title).to_have_value(default_title)
    expect(control).to_contain_text('仅项目登记经理')


def run(shots=False, quotation_only=False):
    kinds = ('quotation',) if quotation_only else ('main','quotation','statement','invoice','special','audit')
    source=urlopen(BASE+'/src/components/common/FinanceManagerFilterButton.vue',timeout=30).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
    router_source=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    router=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',router_source).group(1)
    components={'translationMain':'/src/views/project/translation/CustomerFinance.vue','interpretationMain':'/src/views/project/interpretation/CustomerFinance.vue','businessMain':'/src/views/project/BusinessFinance.vue','quotation':'/src/components/common/CustomerQuotationDialog.vue','translationStatement':'/src/components/common/CustomerStatementDialog.vue','statement':'/src/components/common/InterpretationStatementDialog.vue','special':'/src/components/common/BusinessSpecialSettlementDialog.vue','invoice':'/src/components/common/FinanceInvoiceWorkspace.vue','translationAudit':'/src/components/common/ProjectPaymentDialog.vue','audit':'/src/components/common/BusinessFinanceLedgerDialog.vue'}
    html='''<meta charset="utf-8"><script type="module" src="/@vite/client"></script><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,shallowRef} from VUE;import {createRouter,createWebHistory} from ROUTER;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';const paths=PATHS;const component=shallowRef(null),props=shallowRef({});window.openScenario=async(key,data)=>{component.value=null;props.value=data;component.value=(await import(paths[key])).default};createApp({render:()=>component.value?h(component.value,props.value):null}).use(ElementPlus).use(createRouter({history:createWebHistory(),routes:[{path:'/finance-either-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue)).replace('from ROUTER','from '+json.dumps(router)).replace('PATHS',json.dumps(components))
    html = html.replace('<meta charset="utf-8">', '''<!doctype html><meta charset="utf-8">
        <link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css">
        <style>body{font:14px Inter,"Microsoft YaHei",sans-serif;color:#334155}</style>''')
    html = html.replace('import ElementPlus', "import zhCn from '/node_modules/element-plus/es/locale/lang/zh-cn.mjs';import ElementPlus").replace('.use(ElementPlus)', '.use(ElementPlus,{locale:zhCn})')
    if shots:
        OUT.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge', headless=True)
        for module, label in LABELS.items():
            ctx=browser.new_context(viewport={'width':1700,'height':1000},service_workers='block')
            manager = label + '演示经理'
            ctx.add_init_script(f"localStorage.setItem('user_id','11111111-1111-4111-8111-111111111111');localStorage.setItem('user_full_name',{json.dumps(manager)});localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:read','finance:write']))")
            queries=[];errors=[]
            unit = demo_unit(module)
            def api(route):
                url=urlsplit(route.request.url)
                if not route.request.url.startswith(BASE+'/') or route.request.method!='GET':
                    errors.append(f'Unexpected request: {route.request.method} {url.path}')
                    return route.abort()
                if url.path=='/finance-either-check':
                    return route.fulfill(content_type='text/html',body=html)
                if not url.path.startswith('/api/'):
                    return route.continue_() if url.path.startswith(('/src/','/node_modules/','/@','/assets/')) else route.abort()
                params=parse_qs(url.query);queries.append((url.path,params))
                result={'items':[],'total':0,'units':[],'audit_units':[],'documents':[],'covered_project_ids':[],'allowed':False,'ready':True,'clientSubtotals':[],'subtotals':[],'settings':{},'options':[],'languages':[],'ledger_summary':None}
                if url.path.endswith('/exclusion-options'):
                    result=[dict(value='c:11111111-1111-4111-8111-111111111111',label='示例母公司',code='C01',name='示例母公司'),
                            dict(value='s:22222222-2222-4222-8222-222222222222',label='演示集团 / 示例分部',code='S02',name='示例分部')]
                elif '/catalog' in url.path or url.path.endswith('/languages/'):result=[]
                elif kind=='audit' and url.path.endswith('/ledger'):
                    result.update(items=unit['audit_projects'],audit_units=[unit],covered_project_ids=unit['ledger_root_ids'])
                elif kind=='audit' and url.path.endswith('/page'):
                    total = {'client_count': 1, 'project_count': 1, 'unit_count': 1}
                    counts = {key: total if key in ('total','unpaid') else {} for key in ('total','paid','partial','full_difference','unpaid')}
                    result.update(items=[unit],total=1,
                                  ledger_summary={'collection_counts':counts,'invoice_totals':unit['ledger_amounts'],'unissued_totals':unit['ledger_amounts']},
                                  settlement_summary={'billing_totals':unit['ledger_amounts'],'received_totals':{},'payment_difference_totals':unit['ledger_payment_difference']})
                elif url.path.endswith('/settlement-units/'+module):
                    result.update(items=[unit],total=1)
                route.fulfill(json=result)
            ctx.route('**/*',api)
            page=ctx.new_page();page.on('pageerror',lambda error:errors.append(str(error)));page.goto(BASE+'/finance-either-check')
            page.wait_for_function("()=>typeof window.openScenario==='function'")
            for kind in kinds:
                key=('translationMain' if module=='translation' else 'interpretationMain' if module=='interpretation' else 'businessMain') if kind=='main' else ('translationStatement' if module=='translation' else 'statement') if kind=='statement' else ('translationStatement' if module=='translation' else 'special') if kind=='special' else ('translationAudit' if module=='translation' else 'audit') if kind=='audit' else kind
                props={'modelValue':True,'module':module,'query':{'only_mine':False},'managerQuery':{'only_mine':False},'ledgerOnly':kind=='audit','settlementScope':'special' if kind=='special' else 'standard','title':'特殊结算' if kind=='special' else '对账单'}
                if key == 'businessMain':
                    props['moduleOverride'] = module
                errors.clear();page.evaluate('([key,props])=>window.openScenario(key,props)',[key,props])
                control=page.locator('.finance-manager-control').first;expect(control).to_be_visible(timeout=30000)
                if key == 'businessMain':
                    expect(page.locator('.business-finance-heading strong').first).to_have_text(label)
                if kind == 'quotation':
                    expect(page.get_by_text('报价单', exact=True).first).to_be_visible()
                if kind in ('invoice', 'audit'):
                    expect(page.get_by_role('cell',name=label+'示例客户').first).to_be_visible()
                expect(control.locator('small')).to_have_text('客户经理默认为客户主负责人')
                expect(page.locator('.finance-window-managers').filter(has_text='客户主负责人：')).to_have_count(0)
                control.locator('.el-button').click()
                picker=page.locator('.el-dialog:visible').filter(has=page.locator('.finance-manager-basis')).last
                expect(picker.get_by_role('radio',name='仅客户主负责人',exact=True)).to_be_visible()
                expect(picker.get_by_role('radio',name='仅项目登记经理',exact=True)).to_be_visible()
                expect(picker.get_by_role('radio',name='客户主负责人或项目登记经理',exact=True)).to_be_visible()
                expect(picker.get_by_role('radio',name='仅客户主负责人',exact=True)).to_be_checked()
                scope_options=picker.locator('.statement-manager-choices .el-radio')
                expect(scope_options).to_have_count(3)
                positions=scope_options.evaluate_all('items=>items.map(el=>[el.offsetLeft,el.offsetTop,el.offsetHeight])')
                assert len({item[0] for item in positions})==1 and all(
                    previous[1]+previous[2]<=current[1] for previous,current in zip(positions,positions[1:])
                ), (module,kind,positions)
                confirm=picker.get_by_role('button',name='确定',exact=True)
                for choice in ('指定客户经理','不指定人（全部订单）',f'本人（{manager}）'):
                    picker.get_by_text(choice,exact=True).click()
                    expect(picker.locator('.el-radio-group input:checked')).to_have_count(2)
                    expect(picker.get_by_role('radio',name='仅客户主负责人',exact=True)).to_be_checked()
                    if choice=='指定客户经理':
                        expect(confirm).to_be_disabled()
                    else:
                        expect(confirm).to_be_enabled()
                picker.get_by_text('客户主负责人或项目登记经理',exact=True).click()
                picker.get_by_role('button',name='取消',exact=True).click()
                control.locator('.el-button').click()
                expect(picker.get_by_role('radio',name='仅客户主负责人',exact=True)).to_be_checked()
                picker.get_by_text(f'本人（{manager}）',exact=True).click()
                picker.get_by_text('客户主负责人或项目登记经理',exact=True).click()
                if shots:
                    page.mouse.move(0, 0)
                    page.screenshot(path=OUT/f'finance-manager-{module}-{kind}-either.png', animations='disabled',
                                    clip={'x':0,'y':0,'width':1700,'height':720})
                first=len(queries);picker.get_by_role('button',name='确定',exact=True).click();expect(picker).not_to_be_visible()
                page.wait_for_timeout(650)
                assert any(params.get('manager_basis')==['either'] and params.get('only_mine')==['true'] for _,params in queries[first:]),(module,kind,queries[first:])
                if kind=='audit':
                    expect(control).to_contain_text('客户主负责人或项目登记经理')
                    expect(page.locator('.ledger-compact-dialog')).to_contain_text(label+'示例客户')
                    expect(page.locator('.ledger-audit-summary > summary')).to_contain_text('查询统计')
                    if shots:
                        page.mouse.move(0,0)
                        page.locator('.ledger-compact-dialog').screenshot(path=OUT/f'ledger-bottom-compact-{module}.png',animations='disabled')
                        if module=='translation':
                            control.screenshot(path=OUT/'ledger-manager-basis.png',animations='disabled')
                control.locator('.el-button').click();expect(picker.get_by_role('radio',name='客户主负责人或项目登记经理',exact=True)).to_be_checked()
                picker.get_by_role('button',name='取消',exact=True).click()
                if kind == 'quotation':
                    check_quotation_draft(page, control, picker, label)
                exclusion=page.locator('.exclude-customers:visible button').first
                exclusion.click()
                popup=page.locator('.finance-exclusion-popup:visible').last
                popup.get_by_text('母客户 · 示例母公司',exact=False).click()
                popup.get_by_text('子客户 · 演示集团',exact=False).click()
                expect(popup.locator('.exclude-tags .el-tag')).to_have_count(2)
                if shots and module=='translation' and kind=='main':
                    out=ROOT/'frontend/public/help/20261213'
                    out.mkdir(exist_ok=True,parents=True)
                    popup.screenshot(path=out/'finance-exclusion.png',animations='disabled')
                first=len(queries)
                popup.get_by_role('button',name='确定',exact=True).click()
                expect(exclusion).to_contain_text('（2）')
                page.wait_for_timeout(700)
                assert any(params.get('excluded_customers')==['c:11111111-1111-4111-8111-111111111111,s:22222222-2222-4222-8222-222222222222'] for _,params in queries[first:]),(module,kind,queries[first:])
                exclusion.click()
                popup.get_by_text('清空已选').click()
                popup.get_by_role('button',name='确定',exact=True).click()
                expect(exclusion).to_have_text('排除客户')
                assert not errors,(module,kind,errors)
                print(module,kind,'PASS',flush=True)
            ctx.close()
        browser.close()
    print(f'PASS {len(kinds) * len(LABELS)} financial entry views: caption, three bases, cancel, applied either query, reopen; mock APIs only')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--help-shots', action='store_true', help='用演示数据更新四类财务帮助图')
    parser.add_argument('--quotation-shots', action='store_true', help='只更新四类报价单帮助图')
    args = parser.parse_args()
    run(shots=args.help_shots or args.quotation_shots, quotation_only=args.quotation_shots)
