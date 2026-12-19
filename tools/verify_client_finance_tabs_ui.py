"""在本地 Vite 挂载客户管理，业务请求一律使用模拟数据。"""
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
ENTRY = BASE + '/test-client-finance-tabs'
SCREENSHOT = Path('frontend/public/help/20261216/client-finance-tabs.png')
STATEMENT_SHOT = SCREENSHOT.with_name('client-statements.png')
PRECISION_SHOT = SCREENSHOT.with_name('client-amount-settings.png')
ALL = ['translation', 'interpretation', 'annotation', 'recruitment']
LABELS = ['笔译', '口译', '标注', '招聘']
FIXED = ['报价单', '对账单', '客户合同', '发票', '客户财务设置']
PROJECT_PAGES = {
    'translation': '/api/translation-customer-finance/page',
    'interpretation': '/api/interpretation-customer-finance/page',
    'annotation': '/api/project-customer-finance/annotation/page',
    'recruitment': '/api/project-customer-finance/recruitment/page',
}


def harness():
    compiled = urlopen(BASE + '/src/views/project/ProjectWorkspace.vue').read().decode()

    def dep(name):
        return json.dumps(re.search(r'from ["\']([^"\']*/' + name + r'\.js[^"\']*)', compiled).group(1))

    return '''<!doctype html><meta charset="UTF-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <div id="app"></div><script type="module">
    import {createApp,h} from VUE; import {createRouter,createMemoryHistory} from ROUTER;
    import '/src/styles/theme.css'; import '/src/styles/common.css'; import '/src/styles/controlSizing.css';
    import Clients from '/src/views/client/Clients.vue';
    import HistoryDialog from '/src/components/common/CustomerStatementHistoryDialog.vue';
    import AppForm from '/src/components/common/AppForm.vue';
    import DraggableFormDialog from '/src/components/common/DraggableFormDialog.vue';
    const router=createRouter({history:createMemoryHistory(),routes:[{path:'/clients',component:{render:()=>null}}]});
    router.push('/clients');
    const props=Object.fromEntries(new URLSearchParams(location.search));
    createApp({render:()=>props.history?h(HistoryDialog,{modelValue:true,client:{id:'demo',name:'演示公司'}}):h(Clients,props)})
      .component('AppForm',AppForm)
      .component('DraggableFormDialog',DraggableFormDialog).use(router).mount('#app')
    </script>'''.replace('from VUE', 'from ' + dep('vue')).replace('from ROUTER', 'from ' + dep('vue-router'))


def run():
    html = harness()
    modules = ['translation']
    errors, paths, settings_modules = [], [], []
    children = []
    special = False
    project_reads = []
    client = dict(id='demo', client_name='演示公司', client_short_name='演示公司', client_code='CL-DEMO',
                  operator_name='演示用户', customer_type='企业客户', client_status='active', sub_clients=[],
                  contact_names=['演示联系人'], contact_people=[dict(name='演示联系人')])

    def mock(route):
        path = urlsplit(route.request.url).path
        paths.append(path)
        current = dict(client, cohort_info=dict(project_modules=modules))
        legacy = dict(current, id='legacy', client_code='CL-OLD', client_short_name=None)
        if path == '/api/clients/page':
            data = dict(items=[current, legacy], total=2)
        elif path.startswith('/api/customer-contracts/'):
            data = dict(items=[], total=0) if path.endswith('/projects') else dict(path='', files=[], revision=0)
        elif path == '/api/clients/legacy':
            data = legacy
        elif path == '/api/clients/demo':
            data = current
        elif path == '/api/translation-statement-workspaces/demo':
            query = parse_qs(urlsplit(route.request.url).query)
            summary = query.get('summary_only') == ['true']
            boards = [
                dict(id='ordinary', status='active', name='演示公司 · 11 月对账单', settlement_scope='standard',
                     period_number=1, statement=dict(months=['2026-11'], rows=[], pending=[], row_count=8, totals={'CNY': '1250.00'})),
                dict(id='void', status='void', name='已废除的对账单', settlement_scope='standard',
                     statement=dict(months=['2026-10'], rows=[], pending=[], row_count=3, totals={'CNY': '135.00'})),
            ]
            if special:
                boards.append(dict(id='special', status='active', name='演示公司 · 特殊结算单',
                                   settlement_scope='special', statement=dict(months=['2026-10'], rows=[], pending=[], row_count=2)))
            if query.get('settlement_scope') == ['special']:
                boards = [board for board in boards if board['settlement_scope'] == 'special']
            data = dict(client_id='demo', client_name='演示公司', revision=3, documents=boards,
                        payload=dict(tasks={}), pending_tasks=[])
            if summary:
                data.update(has_special_settlement=special, _summary=True)
        elif path.endswith('/project-coverage'):
            data = dict(items=[], pending=[])
        elif '/period-options/' in path:
            data = [1, 2]
        elif path.endswith('/generation-status'):
            data = dict(exists=False)
        elif path.endswith(('/historical-versions', '/generation-versions')):
            data = dict(items=[dict(id='current:void', revision=2, actor_name='演示人员',
                                    created_at='2026-11-28T18:26:41+08:00', months=['2026-10'],
                                    status='void', action='已废除', orders=['TP-DEMO-001'])], total=1)
        elif '/historical-versions/' in path:
            data = dict(revision=2, created_at='2026-11-28T18:26:41+08:00',
                        documents=[dict(id='void', status='void', name='已废除的对账单',
                                        statement=dict(client_name='演示公司', months=['2026-10'], rows=[], pending=[],
                                                       totals={'CNY': '135.00'}))])
        elif path.endswith('/buyers'):
            data = dict(client=dict(name='演示公司', code='CL-DEMO'), sub_clients=children)
        elif path in PROJECT_PAGES.values():
            query = parse_qs(urlsplit(route.request.url).query)
            project_reads.append((path, query.get('client_id')))
            totals = dict(totals_excl_tax={'CNY': '120.50', 'USD': '0'}, totals_incl_tax={'CNY': '132.55'})
            if path in (PROJECT_PAGES['translation'], PROJECT_PAGES['interpretation']):
                totals['billing_totals'] = {'CNY': '132.55'}
            data = dict(items=[], total=11, **totals)
            if path == PROJECT_PAGES['translation']:
                data['client_subtotals'] = [dict(client_id='demo', project_count=11, **totals)]
        elif path.endswith('/sub-client/sub-demo/rates'):
            data = [dict(order_no='DEMO-123', project_name='演示项目', currency='CNY', amount='120.50')]
        elif path.endswith('/statement-preference'):
            data = dict(revision=1, statement_default='unknown', tax_included=False)
        elif path.endswith('/row-filter-options'):
            data = dict(clients=[], directions=[])
        elif '/settlement-settings/' in path:
            settings_modules.extend(parse_qs(urlsplit(route.request.url).query).get('module', []))
            data = dict(tax_mode=None, revision=1)
        elif path.endswith('/reference-prices'):
            data = dict(version=1, items=[])
        elif path.endswith('/invoice-parties/clients/demo'):
            data = dict(party={}, parties=[])
        elif path.endswith(('/page', '/records', '/history', '/differences', '-rates', '/rate-differences')):
            data = dict(items=[], total=0, ready=True, summary={})
        elif path.endswith('/cohort'):
            data = current['cohort_info']
        elif '/draft' in path:
            return route.fulfill(body='null', content_type='application/json')
        elif '/customer-finance' in path:
            data = dict(items=[], total=0)
        else:
            data = []
        route.fulfill(json=data)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge')
        context = browser.new_context(viewport=dict(width=1500, height=950), reduced_motion='reduce')
        page = context.new_page()
        page.set_default_timeout(10000)
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.context.add_init_script("localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_id','demo')")
        page.context.route(ENTRY + '*', lambda r: r.fulfill(body=html, content_type='text/html'))
        page.context.route(re.compile(r'^https?://[^/]+/api/'), mock)
        page.goto(ENTRY)
        edit = page.get_by_role('button', name='编辑', exact=True).first
        dialog = page.locator('.client-form-dialog:visible')
        finance = dialog.get_by_role('tab', name='财务信息', exact=True)
        header = dialog.locator('.customer-finance-tabs > .el-tabs__header')
        add = header.get_by_text('临时添加选项卡', exact=True)
        menu = page.locator('.el-dropdown-menu:visible')

        def check(projects, selected):
            expect(header.locator('.el-tabs__item')).to_have_text([*projects, *FIXED])
            expect(header.locator('.is-active.el-tabs__item')).to_have_text(selected)
            expect(add).to_have_count(int(len(projects) < 4))
            choices = dialog.locator('.oral-customer-preferences .settlement-choice:visible')
            expect(choices).to_have_count(7 if selected == '客户财务设置' else 0)
            if selected in LABELS:
                expect(dialog.get_by_text('对账单设置', exact=True)).not_to_be_visible()
                expect(dialog.get_by_text('客户结算设置', exact=True)).not_to_be_visible()

        def close():
            dialog.get_by_role('button', name='关闭窗口', exact=True).click()
            expect(dialog).to_have_count(0)

        def check_statement_canvas(compact, target=page):
            target.get_by_text('查看全部对账单画布及修改记录', exact=True).click()
            canvas = target.locator('.all-statements .statement-workspace:visible')
            for text in ('账单月份', '选择账期', '查看历史版本', '记录 / 恢复', '导出 / 打印'):
                expect(canvas.get_by_text(text).first).to_be_visible()
            mode = canvas.get_by_role('combobox', name='对账单订单显示方式')
            expect(mode).to_have_count(0 if compact else 1)
            for text in ('客户结算设置', '查看客户自身设置', '仅导入需对账单项目', '生成对账单',
                         '显示设置', '更多操作', '未勾选时使用全部筛选项目'):
                if compact:
                    expect(canvas).not_to_contain_text(text)
                else:
                    expect(canvas).to_contain_text(text)
            if compact:
                expect(canvas).to_contain_text('所选月份和账期暂无对账单')
                canvas.locator('.el-select').filter(has=page.get_by_role('combobox', name='账期', exact=True)).click()
                page.get_by_role('option', name='第1期', exact=True).click()
                canvas.locator('.el-select').filter(has=page.get_by_role('combobox', name='对账单画布缩放')).click()
                page.get_by_role('option', name='50%', exact=True).click()
                for title, selector in [('查看历史版本', '.statement-generation-versions'), ('记录 / 恢复', '.statement-edit-dialog')]:
                    canvas.get_by_text(title, exact=True).click()
                    popup = page.locator(selector + ':visible')
                    expect(popup).to_be_visible()
                    popup.get_by_role('button', name='关闭窗口', exact=True).click()
                    expect(popup).to_have_count(0)
                assert not any(path.endswith(('/generation-status', '/import')) for path in paths), paths
            return canvas

        def check_statements():
            labels = ['对账单设置', '历史有效对账单查看', '对账单历史/无效版本查看']
            if special:
                labels.append('特殊结算对账单')
            areas = dialog.locator('.client-statement-sections > details')
            headings = areas.locator(':scope > summary')
            expect(headings).to_have_text(labels)
            assert headings.evaluate_all('hs=>hs.map(h=>h.parentElement.open)') == [True, True] + [False]*(len(labels)-2)
            rows = areas.nth(1).locator('.statement-history .el-table__body:visible tr')
            expect(rows).to_have_count(1)
            expect(rows).to_contain_text('演示公司 · 11 月对账单')
            inline = areas.first.locator('.statement-display-settings:visible')

            def setting(tab, root, label):
                return root.locator('.el-select').filter(has=tab.get_by_role('combobox', name=label, exact=True))

            if special:
                expect(setting(page, inline, '客户名称显示')).to_contain_text('简称')
                expect(inline.get_by_role('checkbox', name='备注', exact=True)).not_to_be_checked()
                page.set_viewport_size(dict(width=1500, height=1200))
                page.mouse.move(1, 1)
                expect(dialog.locator('.el-loading-mask:visible')).to_have_count(0)
                dialog.get_by_role('button', name='最大化窗口', exact=True).click()
                headings.last.scroll_into_view_if_needed()
                expect(headings.last).to_be_in_viewport()
                dialog.screenshot(path=STATEMENT_SHOT, animations='disabled')
                dialog.get_by_role('button', name='还原窗口', exact=True).click()
                page.set_viewport_size(dict(width=1500, height=950))
                headings.last.click()
                expect(areas.last.get_by_role('button', name='打开特殊结算对账单')).to_be_visible()
                special_rows = areas.last.locator('.statement-history .el-table__body:visible tr')
                expect(special_rows).to_have_count(1)
                expect(special_rows).to_contain_text('演示公司 · 特殊结算单')
                return
            headings.nth(2).click()
            expect(dialog.get_by_text('TP-DEMO-001', exact=True).first).to_be_visible()
            areas.nth(2).get_by_role('button', name='查看', exact=True).click()
            expect(areas.nth(2).locator('.generation-version-paper > h4')).to_contain_text('已废除的对账单')
            areas.nth(2).get_by_role('button', name='返回版本列表').click()
            expect(areas.nth(2).get_by_text('TP-DEMO-001', exact=True).first).to_be_visible()
            headings.nth(2).click()
            check_statement_canvas(compact=True)

            # 同一浏览器、同一账号、同一客户，两个页面的显示设置须即时双向更新。
            other = context.new_page()
            other.on('pageerror', lambda e: errors.append(str(e)))
            other.set_default_timeout(10000)
            other.goto(ENTRY + '?history=standalone')
            standalone = check_statement_canvas(compact=False, target=other)
            standalone.get_by_role('button', name='显示设置', exact=True).click()
            popover = other.locator('.statement-display-settings:visible')

            def choose(tab, root, label, value):
                setting(tab, root, label).click()
                tab.get_by_role('option', name=value, exact=True).click()

            expect(inline.get_by_text('单价小数位数', exact=True)).to_have_count(0)
            expect(setting(other, popover, '单价小数位数')).to_have_count(0)
            choose(page, inline, '客户名称显示', '简称')
            expect(setting(other, popover, '客户名称显示')).to_contain_text('简称')
            popover.get_by_text('备注', exact=True).click()
            expect(inline.get_by_role('checkbox', name='备注', exact=True)).not_to_be_checked()
            expect(setting(other, popover, '小计小数位数')).to_have_count(0)
            expect(setting(page, inline, '小计小数位数')).to_have_count(0)
            other.close()

        def check_amount_settings():
            section = dialog.locator('.client-amount-settings:visible')
            section.locator('summary').click()
            options = section.locator('.el-select')
            expect(options).to_have_count(3)
            expect(options.first).to_contain_text('跟随财务通用设置')
            # 另一个已打开的窗口要即时显示调整后的客户小计，不依赖刷新页面。
            other = context.new_page()
            other.on('pageerror', lambda e: errors.append(str(e)))
            other.set_default_timeout(10000)
            other.goto(ENTRY + '?editorClientId=demo&editorFinanceModule=translation&editorFinanceSection=projects')
            first_tab = other.locator('.customer-finance-tabs > .el-tabs__header').get_by_text('笔译', exact=True)
            first_tab.click()
            projects = other.locator('.client-finance-projects:visible')
            projects.locator('.section-toggle-title').filter(has_text='笔译项目').click()
            projects.locator('.section-toggle-title').filter(has_text='客户金额小计').click()
            totals = projects.locator('.amount-summary .el-table__body tr').first
            expect(totals).to_contain_text('CNY120.50132.55')
            for index, value in enumerate(['0位', '6位', '3位']):
                options.nth(index).click()
                page.get_by_role('option', name=value, exact=True).click()
                expect(options.nth(index)).to_contain_text(value)
            expect(totals).to_contain_text('CNY120.500000132.550000')
            other.close()
            expect(section).to_contain_text('123.457')
            page.mouse.move(1, 1)
            expect(dialog.locator('.el-loading-mask:visible')).to_have_count(0)
            dialog.get_by_role('button', name='最大化窗口', exact=True).click()
            dialog.locator('.el-dialog__body').first.evaluate('el => el.scrollTop = 0')
            section.scroll_into_view_if_needed()
            dialog.screenshot(path=PRECISION_SHOT, animations='disabled')
            dialog.get_by_role('button', name='还原窗口', exact=True).click()
            assert page.evaluate("JSON.parse(localStorage.getItem('finance-amount-decimals:demo:client:demo'))") == dict(unit_price=0,subtotal=6,total=3)
            page.set_viewport_size(dict(width=500, height=800))
            assert section.evaluate('el => el.scrollWidth <= el.clientWidth + 2')
            page.set_viewport_size(dict(width=1500, height=950))

        def check_project_sections(module, label):
            header.get_by_text(label, exact=True).click()
            check(LABELS, label)
            rates = dialog.locator('.client-finance-rates:visible')
            projects = dialog.locator('.client-finance-projects:visible')

            def toggle(section, title):
                return section.locator('.section-toggle-title').filter(has_text=title)

            rate_toggle = toggle(rates, '客户单价').first
            outer = toggle(projects, label + '项目')
            expect(rate_toggle).to_have_attribute('aria-expanded', 'false')
            expect(outer).to_have_attribute('aria-expanded', 'false')
            rate_toggle.click()
            sub = toggle(rates, '子客户单价')
            expect(sub).to_have_attribute('aria-expanded', 'false')
            sub.click()
            expect(rates.get_by_role('combobox', name='子客户单价对应子客户')).to_be_visible()
            if module == 'translation':
                expect(rates.get_by_text('子客户语种单价', exact=True)).to_be_visible()
            else:
                expect(rates.get_by_text('DEMO-123', exact=True)).to_be_visible()
            rate_toggle.click()
            outer.click()
            listing = toggle(projects, '客户项目')
            subtotal = toggle(projects, '客户金额小计')
            expect(listing).to_have_attribute('aria-expanded', 'false')
            expect(subtotal).to_have_attribute('aria-expanded', 'false')
            expected = (PROJECT_PAGES[module], ['demo'])
            assert expected not in project_reads, project_reads
            if module in ('interpretation', 'recruitment'):
                listing.click()
                expect(projects.locator('.project-list .el-table:visible').first).to_be_visible()
            subtotal.click()
            rows = projects.locator('.amount-summary .el-table__body tr')
            expect(rows).to_have_count(2)
            expect(rows.first).to_contain_text('CNY120.50132.55')
            expect(rows.last).to_contain_text('USD0.00-')
            expect(projects.locator('.amount-summary')).to_contain_text('共 11 个')
            if module in ('translation', 'annotation'):
                listing.click()
            expect(projects.locator('.project-list .el-table:visible').first).to_be_visible()
            expect(projects.locator('.project-list')).not_to_contain_text('当前筛选金额小计')
            expect(projects.locator('.project-list')).not_to_contain_text('客户金额小计')
            listing.click()
            expect(listing).to_have_attribute('aria-expanded', 'false')
            outer.click()
            expect(outer).to_have_attribute('aria-expanded', 'false')
            assert project_reads.count(expected) == 1, project_reads

        def check_fixed_footer():
            footer = dialog.locator(':scope > .el-dialog__footer')
            save = footer.get_by_role('button', name='确定', exact=True)
            expect(save).to_be_in_viewport()
            before = footer.bounding_box()
            body = dialog.locator(':scope > .el-dialog__body')
            for ratio in [0.5, 1, 0]:
                body.evaluate('(el,f)=>el.scrollTop=(el.scrollHeight-el.clientHeight)*f', ratio)
                expect(save).to_be_in_viewport()
                assert abs(footer.bounding_box()['y'] - before['y']) < 2

        edit.click()
        finance.click()
        check(['笔译'], '笔译')
        expect(header.locator('.is-icon-close')).to_have_count(0)
        expect(dialog.locator('.el-loading-mask:visible')).to_have_count(0)
        add.click()
        expect(menu.get_by_role('menuitem')).to_have_text(['口译', '标注', '招聘'])
        expect(page.locator('.el-message:visible')).to_have_count(0)
        SCREENSHOT.parent.mkdir(parents=True, exist_ok=True)
        dialog.screenshot(path=str(SCREENSHOT), animations='disabled')
        menu.get_by_text('标注', exact=True).click()
        check(['笔译', '标注'], '标注')
        dialog.get_by_role('tab', name='基本信息', exact=True).click()
        finance.click()
        check(['笔译', '标注'], '笔译')
        header.get_by_text('标注', exact=True).click()
        header.locator('.is-icon-close').click()
        check(['笔译'], '笔译')
        check_fixed_footer()
        add.click()
        menu.get_by_text('招聘', exact=True).click()
        check(['笔译', '招聘'], '招聘')
        rates_panel = dialog.locator('.client-finance-rates:visible')
        rates_panel.locator('.section-toggle-title').first.click()
        expect(rates_panel.locator('.rate-body:visible').first).to_be_visible()
        expect(rates_panel.get_by_text('子客户单价', exact=True)).to_have_count(0)
        before = dialog.bounding_box()
        drag = dialog.locator(':scope > .el-dialog__header .app-window-drag-strip').bounding_box()
        page.mouse.move(drag['x'] + 50, drag['y'] + 11)
        page.mouse.down()
        page.mouse.move(1, 1, steps=5)
        page.mouse.up()
        expect(dialog).to_have_class(re.compile('has-window-geometry'))
        moved = dialog.bounding_box()
        assert 0 <= moved['x'] < before['x'] and moved['y'] >= 0, moved
        close()
        edit.click()
        finance.click()
        check(['笔译'], '笔译')
        assert abs(dialog.bounding_box()['x'] - before['x']) < 2
        close()

        detail = page.locator('.detail-popover:visible .customer-finance-tabs > .el-tabs__header')
        # 历史档案缺少简称时走客户详情弹层，常规简称由统一链接组件接管。
        page.locator('.client-short-name-link').first.click()
        expect(detail.locator('.el-tabs__item')).to_have_text(['笔译', *FIXED])
        detail.get_by_text('临时添加选项卡', exact=True).click()
        menu.get_by_text('标注', exact=True).click()
        expect(detail.locator('.el-tabs__item.is-active')).to_have_text('标注')
        page.locator('.clients-page .card-header > div').first.click()
        expect(detail).to_have_count(0)
        page.locator('.client-short-name-link').first.click()
        expect(detail.locator('.el-tabs__item')).to_have_text(['笔译', *FIXED])
        page.locator('.clients-page .card-header > div').first.click()
        expect(detail).to_have_count(0)

        modules[:] = []
        edit.click()
        finance.click()
        check([], '发票')
        for tab in ('报价单', '客户合同'):
            header.get_by_text(tab, exact=True).click()
            check([], tab)
            if tab == '报价单':
                expect(dialog.get_by_text('待开发', exact=True).first).to_be_visible()
            else:
                expect(dialog.locator('.customer-contracts .el-radio-button')).to_have_text(LABELS)
                expect(dialog.get_by_text('上传合同文件', exact=True)).to_be_visible()
        header.get_by_text('发票', exact=True).click()
        page.set_viewport_size(dict(width=480, height=790))
        expect(add).to_be_in_viewport()
        add.click()
        expect(menu.get_by_role('menuitem')).to_have_text(LABELS)
        menu.get_by_text('笔译', exact=True).click()
        check(['笔译'], '笔译')
        header.locator('.is-icon-close').click()
        check([], '发票')
        close()
        page.set_viewport_size(dict(width=1500, height=950))
        modules[:] = ['recruitment', 'annotation']
        edit.click()
        finance.click()
        check(['标注', '招聘'], '标注')
        add.click()
        menu.get_by_text('笔译', exact=True).click()
        check(['笔译', '标注', '招聘'], '笔译')
        add.click()
        expect(menu.get_by_role('menuitem')).to_have_text(['口译'])
        menu.get_by_text('口译', exact=True).click()
        check(LABELS, '口译')
        header.locator('.is-active .is-icon-close').click()
        check(['笔译', '标注', '招聘'], '笔译')
        close()
        modules[:] = ALL
        children.append(dict(id='sub-demo', name='子公司', code='CL-DEMO.001'))
        edit.click()
        finance.click()
        check(LABELS, '笔译')
        assert not project_reads, project_reads
        for module, label in zip(ALL, LABELS):
            check_project_sections(module, label)
        header.get_by_text('客户财务设置', exact=True).click()
        check(LABELS, '客户财务设置')
        check_amount_settings()
        header.get_by_text('对账单', exact=True).click()
        check(LABELS, '对账单')
        check_statements()
        special = True
        header.get_by_text('报价单', exact=True).click()
        header.get_by_text('对账单', exact=True).click()
        check_statements()
        close()
        page.get_by_role('button', name='新增客户', exact=True).click()
        expect(dialog.locator('details.client-basic-region')).to_be_visible()
        check_fixed_footer()
        finance.click()
        expect(dialog.get_by_text('请先保存客户，再维护各类项目的财务信息', exact=True)).to_be_visible()
        expect(header).to_have_count(0)
        close()
        modules[:] = []
        page.goto(ENTRY + '?editorClientId=demo&editorFinanceSection=settings&editorFinanceModule=interpretation')
        check([], '客户财务设置')
        page.goto(ENTRY + '?editorClientId=demo&editorFinanceSection=settings')
        check([], '客户财务设置')
        section = dialog.locator('.client-amount-settings:visible')
        section.locator('summary').click()
        expect(section.locator('.el-select').first).to_contain_text('0位')
        section.get_by_text('全部跟随财务通用设置', exact=True).click()
        expect(section.locator('.el-select').first).to_contain_text('跟随财务通用设置')
        assert settings_modules.count('all') == 3, settings_modules
        page.goto(ENTRY + '?editorClientId=demo&editorFinanceSection=invoice')
        check([], '发票')
        assert '/api/clients/demo/projects' not in paths
        assert not errors, errors
        print('PASS finance tabs, temporary tabs, rates, lazy projects, currency subtotals, deep links, narrow layout, '
              'drag, footer, new client, statement sections, archive preview, standalone canvas and settings sync')
        browser.close()


if __name__ == '__main__':
    run()
