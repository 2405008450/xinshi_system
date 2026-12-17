"""本机 Vite 联动回归。挂载真实项目、子订单管理、笔译财务主表，所有业务接口均为内存模拟。"""
from urllib.parse import urlsplit
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

from verify_existing_project_batch_ui import BASE, MOCK_REQUESTS, project_page


ROUTE = '/test-order-certificate-sync'
CLIENT = '凯琛留学教育'
ORDER = 'TP-261215-999'
ROOT = '00000000-0000-4000-8000-000000000100'
FIRST = '00000000-0000-4000-8000-000000000101'
SECOND = '00000000-0000-4000-8000-000000000102'


def fixture():
    html = project_page().replace(
        'const app=createApp({render:()=>h(Projects)});',
        """
    import Prices from '/src/components/common/CustomerTranslationPriceEditor.vue'
    import Statement from '/src/components/common/CustomerStatementWorkspace.vue'
    import Manager from '/src/views/project/translation/SubOrderManagement.vue'
    import Finance from '/src/views/project/translation/CustomerFinance.vue'
    const panel=(id,component,props={})=>h('div',{id,style:'height:900px;display:flex;flex-direction:column'},[h(component,props)])
    const app=createApp({render:()=>location.search==='?manager'
      ?panel('manager',Manager,{projectId:'PROJECT_ID'})
      :location.search==='?finance' ? panel('finance',Finance)
      :h('main',{style:'overflow:auto'},[
      panel('project',Projects),panel('manager',Manager,{projectId:'PROJECT_ID'}),panel('finance',Finance),panel('statement',Statement,{clientId:'demo',billingMonth:'2026-12',focusBoardId:'board'}),
      panel('price',Prices,{certificateClient:true,modelValue:[{languagePair:'中-英',currency:'CNY',unitSize:1,taxPrices:{}}]})
    ])});
    """.replace('PROJECT_ID', ROOT))
    assert "panel('finance'" in html
    return html


def verify(browser, *, failure_only=False):
    html = fixture()
    children = [
        dict(id=uid, parent_project_id=ROOT, sub_order_no=ORDER + suffix, sub_project_name=name,
             language_pair='中-英', status='confirmed',
             word_count_matrix={'company': {'pages': 1, 'words': 99}},
             certificate=dict(category=category, review=False))
        for uid, suffix, name, category in [
            (FIRST, '.001', '身份证.pdf', '身份证'), (SECOND, '.002', '毕业证书.pdf', '毕业证/学位证')]
    ]
    project = dict(id=ROOT, order_no=ORDER, project_name='证件测试', client_id='demo',
                   client_short_name=CLIENT, project_status='confirmed', sub_order_count=2,
                   sub_order_status_counts=[{'status': 'confirmed', 'count': 2}])
    legacy, writes, errors, reads = True, [], [], []
    failure_case, finance_reads = True, []

    rates = dict(directions=['中文（简体）→英语（美国）'], items=[
        dict(category='银行流水', project_subtype='翻译', variant=variant, key=variant,
             metric='company_pages', amount=amount, currency='CNY', unit_size=1)
        for variant, amount in [('柜台打印版', '35'), ('下载版', '25')]])

    def finance_order(child, index):
        cert = {'category':'成绩单','review':False} if failure_case and child['id']==FIRST else child['certificate']
        prices = []
        if not legacy and cert and cert['category'] == '银行流水':
            amount = next((r['amount'] for r in rates['items'] if r['variant'] == cert.get('variant')), None)
            prices = [dict(certificate_auto=True, language_pair='中-英', project_subtype='翻译',
                           metric='company_pages', unit_size=1, amount=amount, currency='CNY',
                           tax_prices={'unit_price_incl_tax':amount})]
        return dict(id=child['id'], root_id=ROOT, page_index=index, order_no=child['sub_order_no'],
                    project_name=child['sub_project_name'], client_short_name=CLIENT, client_id='demo',
                    language_pair=child['language_pair'], word_count_matrix=child['word_count_matrix'],
                    pricing_mode='metric', billing_tax_mode='incl_tax', payment_method='individual',
                    certificate=cert, certificate_category=cert and cert['category'], project_subtypes=["翻译"], prices=prices, children=[])

    def respond(route):
        req = route.request
        path = urlsplit(req.url).path
        if not req.url.startswith(BASE + '/'):
            return route.abort()
        if path == ROUTE:
            return route.fulfill(content_type='text/html', body=html)
        if not path.startswith('/api/'):
            return route.abort()
        data = []
        if path == '/api/projects/translation/list-page':
            data = dict(items=[dict(project, list_projection=True)], total=1)
        elif path == '/api/projects/languages':
            data = [dict(id=i, code=code, label=label) for i,(code,label) in enumerate([
                ('zh-CN','中文（简体）'),('en-US','英语（美国）'),('en-GB','英语（英国）'),('ja-JP','日语')],1)]
        elif path == '/api/projects/translation/' + ROOT:
            data = dict(project, sub_orders=children)
        elif path == '/api/projects/translation/list-children/' + ROOT:
            reads.append('preview')
            data = [dict(child, list_projection=True) for child in children]
            if legacy:
                for child in data:
                    del child['certificate']
        elif path == '/api/sub-orders/project/' + ROOT:
            reads.append('full')
            data = children
        elif path == '/api/translation-customer-finance/page':
            nodes = [finance_order(child, i) for i, child in enumerate(children, 1)]
            parent = dict(project, root_id=ROOT, children=nodes)
            if legacy:
                for node in nodes:
                    del node['certificate'], node['certificate_category']
            else:
                parent.update(project_file_id=None, certificate_category=None)
            data = dict(items=[parent], pagination_unit='child_orders', total=1,
                        certificate_rates_by_client={} if legacy else {'demo': rates})
            if failure_case:
                finance_reads.append('page')
                parent.update(page_index=0, pricing_mode='metric', prices=[], price_aggregate=True)
                healthy = dict(parent, id='other', root_id='other', page_index=3, order_no='TP-DEMO-02',
                               children=[], sub_order_count=0, price_aggregate=False, project_name='发票.pdf',
                               certificate_category='发票', project_file_id='demo-file')
                nodes[0].update(word_count_matrix={'company':{'documents':1}}, prices=[dict(
                    certificate_auto=True, language_pair='中-英', project_subtype='翻译',
                    metric='company_pages', unit_size=1, amount='65', currency='CNY',
                    tax_prices={'unit_price_incl_tax':'65'})])
                data.update(items=[parent, healthy], total=2)
        elif path == '/api/translation-customer-finance/project/' + ROOT:
            assert legacy
            if failure_case:
                finance_reads.append('detail')
                if finance_reads.count('detail') == 1:
                    return route.fulfill(status=500, json={'detail':'服务暂时异常，请稍后重试'})
            data = dict(item=dict(project, root_id=ROOT, certificate_category='成绩单', children=[
                finance_order(child, i) for i, child in enumerate(children, 1)]))
        elif path == '/api/translation-statement-workspaces/demo':
            lines = [dict(order_no=child['sub_order_no'], project_name=child['sub_project_name'],
                          task_id=child['id'], task_ids=[child['id']], root_id=ROOT, line_id=child['id'],
                          file_type_secondary=(child['certificate'] or {}).get('category',''),
                          language_pair='中文（简体）→英语（美国）', student_name='学生', currency='CNY',
                          quantity=1, unit_price=18, basis='documents', subtotal=18) for child in children]
            statement = dict(client_name=CLIENT, title='测试对账单', month='2026-12', rows=lines,
                             student_statement=True, pending=[], settings={}, totals={'CNY':'36'})
            board = dict(id='board', name='测试', status='active', statement=statement, x=0, y=0)
            data = dict(client_id='demo', revision=1, documents=[board], payload={'tasks':{}})
        elif path.startswith('/api/word-count-matrices/') and req.method == 'PATCH':
            patch = req.post_data_json
            writes.append((path, patch))
            if path != '/api/word-count-matrices/suborder/' + FIRST:
                return route.fulfill(status=409, json={'detail': '订单不匹配'})
            previous = children[0]['certificate']
            if patch.get('expected_category') != (previous and previous['category']):
                return route.fulfill(status=409, json={'detail': '原分类不匹配'})
            children[0]['certificate'] = patch['certificate']
            data = dict(entity_type='suborder', entity_id=FIRST, company={'pages': 1, 'words': 99})
        elif path.endswith('/editor-drafts'):
            data = {'payload': None, 'revision': 0}
        elif path.endswith('/page'):
            data = {'items': [], 'total': 0}
        elif req.method in ('PUT', 'PATCH', 'DELETE'):
            errors.append((req.method, path))
        return route.fulfill(json=data)

    context = browser.new_context(viewport={'width': 2480, 'height': 1200}, service_workers='block')
    context.route(MOCK_REQUESTS, respond)
    context.add_init_script("""
        localStorage.setItem('user_id','cert-sync-demo')
        localStorage.setItem('user_roles','["admin"]')
        localStorage.setItem('user_permissions','["projects:read","projects:write","project_files:read","project_files:write"]')
    """)
    page = context.new_page()
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_default_timeout(10000)
    preview = page.locator('#project .sub-order-table .certificate-field')
    upper = page.locator('#manager .suborder-statistics-grid .certificate-field')
    lower = page.locator('#manager .suborder-management-table .certificate-field')
    finance = page.locator('#finance .finance-project-table .price-certificate .certificate-field')
    other = context.new_page()
    other.on('pageerror', lambda error: errors.append(str(error)))
    other.set_default_timeout(10000)
    across_tabs = other.locator('#manager .suborder-statistics-grid .certificate-field')

    statement_cells = page.locator('#statement .statement-board-content tbody tr:has(.statement-order-link) .statement-order-link').locator('xpath=../following-sibling::td[1]')

    def check(expected):
        expect(statement_cells).to_have_count(2)
        expect(statement_cells.first).to_have_text(expected or '')
        expect(statement_cells.last).to_have_text('毕业证/学位证')
        for fields in (preview, upper, lower, finance, across_tabs):
            expect(fields).to_have_count(2)
            expect(fields.first).to_contain_text(expected or '请选择证件类型')
            expect(fields.last).to_contain_text('毕业证/学位证')
        assert not errors, errors

    def select(fields, value):
        previous = children[0]['certificate']
        before = len(writes)
        select_box = fields.first.locator('.el-select').first
        if fields is finance:
            select_box.evaluate("(node) => node.scrollIntoView({block:'center',inline:'center'})")
        if value:
            select_box.click()
            fields.page.get_by_role('option', name=value, exact=True).click()
            expect(fields.page.locator('.el-select-dropdown:visible')).to_have_count(0)
        else:
            select_box.hover()
            select_box.locator('.el-select__clear').click()
        check(value)
        change = dict(category=value, review=False) if value else None
        if value == '银行流水':
            change['variant'] = None
        expected = dict(changes=[], certificate=change, expected_category=previous and previous['category'])
        if previous and previous['category'] == '银行流水':
            expected['expected_variant'] = previous.get('variant')
        assert writes[before:] == [('/api/word-count-matrices/suborder/' + FIRST, expected)], writes

    def expand():
        expect(upper).to_have_count(2)
        page.get_by_title('展开或收起当前页子订单；进入模块时默认收起').click()

    try:
        page.goto(BASE + ROUTE + '?finance', timeout=60000)
        failed = page.locator('#finance .price-certificate .certificate-read-state')
        expect(failed).to_have_count(2)
        expect(failed.first).to_contain_text('分类读取失败')
        expect(finance).to_have_count(1)
        expect(finance.first).to_contain_text('发票')
        expect(page.locator('#finance')).not_to_contain_text('服务暂时异常')
        failed.last.get_by_role('button',name='重试').click()
        expect(failed).to_have_count(0)
        expect(finance).to_have_count(3)
        expect(page.locator('#finance')).to_contain_text('自动匹配 · 含税 65 元/页')
        expect(page.locator('#finance')).to_contain_text('请补录我司页数，暂不计算总价')
        for index, expected in enumerate(['成绩单','毕业证/学位证','发票']):
            expect(finance.nth(index)).to_contain_text(expected)
        assert finance_reads==['page','detail','detail'] and not writes, (finance_reads,writes)
        if failure_only:
            return
        failure_case = False
        other.goto(BASE + ROUTE + '?manager', timeout=60000)
        expect(across_tabs.first).to_contain_text('身份证', timeout=15000)
        reads.clear()
        page.goto(BASE + ROUTE, timeout=60000)
        expand()
        expect(page.locator('#manager td.statistics-language-pair').first).to_have_text('中文（简体）→英语（美国）')
        pair = page.locator('#price .language-pair-select').first
        expect(pair).to_contain_text('中文（简体）→英语（美国）')
        pair.locator('.el-select__wrapper').click()
        expect(page.get_by_role('option', name='中文（简体）→英语（美国）',exact=True)).to_have_count(1)
        page.keyboard.press('Escape')
        check('身份证')
        if '--help-shots' in sys.argv:
            out=Path('frontend/public/help/20261215');out.mkdir(parents=True,exist_ok=True)
            page.locator('#project .sub-order-table').screenshot(path=out/'certificate-project-sync.png',animations='disabled')
        assert reads[-2:] == ['preview', 'full'], reads
        select(upper, '成绩单')
        select(preview, '营业执照')
        select(lower, '银行流水')
        select(finance, '发票')
        select(finance, None)
        select(across_tabs, '结婚证/离婚证')
        select(preview, '出生证')
        legacy = False
        reads.clear()
        page.reload(timeout=60000)
        expand()
        check('出生证')
        assert reads == ['full', 'preview'], reads
        select(finance, '银行流水')
        expect(page.locator('#finance')).to_contain_text('请选择流水版本')
        for field, previous, variant, amount in [(finance, None, '下载版', '25'), (upper, '下载版', '柜台打印版', '35')]:
            before = len(writes)
            field.first.locator('.bank-variant .el-select__wrapper').click()
            page.get_by_role('option', name=variant, exact=True).click()
            for target in (preview, upper, lower, finance, across_tabs):
                expect(target.first).to_contain_text(variant)
            expect(page.locator('#finance')).to_contain_text('自动匹配 · 含税 ' + amount + ' 元/页')
            expect(page.locator('#finance input[aria-label="含税单价 1"]').first).to_have_value(amount)
            assert writes[before:] == [('/api/word-count-matrices/suborder/' + FIRST, dict(
                changes=[], certificate=dict(category='银行流水', review=False, variant=variant),
                expected_category='银行流水', expected_variant=previous))], writes
        if '--help-shots' in sys.argv:
            page.locator('#manager .suborder-statistics-grid').screenshot(path=out/'certificate-manager-sync.png',animations='disabled')
            page.locator('#finance .finance-project-table').screenshot(path=out/'certificate-finance-sync.png',animations='disabled')
        assert not errors, errors
    except Exception:
        print('Browser errors:', errors, 'Reads:', reads, 'Writes:', writes)
        for field in (preview, upper, lower, finance, across_tabs):
            print(field, field.all_inner_texts())
        raise
    finally:
        context.close()


if __name__ == '__main__':
    with sync_playwright() as playwright:
        edge = playwright.chromium.launch(channel='msedge', headless=True)
        try:
            import sys
            verify(edge, failure_only='--failure-only' in sys.argv)
            print('Order certificate synchronization passed')
        finally:
            edge.close()
