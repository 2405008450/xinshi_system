"""在本机 Vite 挂载客户及子客户的结算设置，仅使用模拟接口。"""
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
ENTRY = BASE + '/test-customer-settlement-choices'
API = '/api/interpretation-customer-finance/settlement-settings/'
SCREENSHOT = Path('frontend/public/help/20261216/settlement-choices.png')
HISTORY_SCREENSHOT = SCREENSHOT.with_name('subject-history.png')
FIELDS = {
    '结算模式': 'payment_method', '对账单主体': 'statement_subject_key',
    '发票主体': 'invoice_subject_key',
    '是否需报价单': 'quotation_required', '是否需对账单': 'statement_required',
    '是否需发票': 'invoice_required', '计费口径': 'tax_mode',
}


def harness():
    compiled = urlopen(BASE + '/src/components/common/InterpretationCustomerPreferences.vue').read().decode()
    vue = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', compiled).group(1)
    return '''<!doctype html><meta charset="UTF-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <div id="app" style="margin:24px"></div><script type="module">
    import {createApp,h} from VUE;
    import '/src/styles/theme.css'; import '/src/styles/common.css'; import '/src/styles/controlSizing.css';
    import Client from '/src/components/common/InterpretationCustomerPreferences.vue';
    import SubClient from '/src/components/common/SubClientFinancePreferences.vue';
    const query = new URLSearchParams(location.search)
    const child = query.get('kind') === 'sub-client'
    const props = {module:query.get('module'),canWrite:!query.has('readonly'),
                   [child?'subClientId':'clientId']:'demo'}
    createApp({render:()=>h(child?SubClient:Client,props)}).mount('#app')
    </script>'''.replace('from VUE', 'from ' + json.dumps(vue))


def example(module):
    data = dict(
        revision=1, client_id='demo', sub_client_name='示例分公司', sub_client_code='CL-DEMO.001',
        payment_method='monthly', statement_subject_key='guangzhou', tax_mode='excl_tax',
        quotation_required=True, statement_required=True, invoice_required=True,
        document_notes=dict(quotation='', statement='每月出具对账单', invoice=''),
        preference_notes=dict(payment_method='', statement_subject_key='', tax_mode=''),
        choice_sources=dict(
            tax_mode=dict(kind='project', count=2, total=3, order_no='RP-DEMO', tie=False),
            statement_required=dict(kind='project', count=2, total=3, order_no='RP-DEMO', tie=False),
            payment_method=dict(kind='manual', actor_name='演示人员'),
        ),
    )
    if module == 'all':
        data['invoice_subject_key'] = 'guangzhou'
        data['preference_notes']['invoice_subject_key'] = ''
        data['choice_sources']['statement_subject_key'] = dict(kind='manual', actor_name='演示人员')
        data['choice_sources']['invoice_subject_key'] = dict(kind='linked')
        data['subject_history'] = [
            dict(at=at, actor_name='演示人员', field=key, before=None, after='guangzhou', automatic=automatic)
            for at, key, automatic in [
                ('2026-10-09T17:18:43+08:00', 'invoice_subject_key', True),
                ('2026-10-09T09:18:43Z', 'statement_subject_key', False),
            ]
        ]
    return data


def mock_subject_change(row, key, value):
    other = 'invoice_subject_key' if key == 'statement_subject_key' else 'statement_subject_key'
    changes = [(key, False)]
    if value and (not row[other] or row['choice_sources'][other]['kind'] == 'linked'):
        changes.append((other, True))
        row['choice_sources'][other] = dict(kind='linked')
    for field, automatic in changes:
        row['subject_history'].insert(0, dict(
            at='2026-12-16T09:15:24+08:00', actor_name='演示人员', field=field,
            before=row[field], after=value, automatic=automatic,
        ))
        row[field] = value


def run():
    html = harness()
    errors, writes, records = [], [], {}

    def mock(route):
        req = route.request
        url = urlsplit(req.url)
        if not url.path.startswith(API):
            return route.fulfill(json=[])
        kind = url.path[len(API):].split('/')[0]
        module = parse_qs(url.query).get('module', [''])[0]
        row = records.setdefault((kind, module), example(module))
        if req.method == 'PUT':
            body = req.post_data_json
            writes.append((kind, module, body))
            if body.get('revision') != row['revision']:
                return route.fulfill(status=409, json={'detail': '版本冲突'})
            for key, value in body.items():
                if key in ('document_notes', 'preference_notes'):
                    row[key].update(value)
                elif module == 'all' and key.endswith('_subject_key'):
                    mock_subject_change(row, key, value)
                else:
                    row[key] = value
            row['revision'] += 1
            for key in FIELDS.values():
                if key in body:
                    row['choice_sources'][key] = dict(kind='manual', actor_name='演示人员')
        route.fulfill(json=row)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge')
        def new_page(zone):
            current = browser.new_page(viewport=dict(width=1580, height=860), device_scale_factor=1.25,
                                       reduced_motion='reduce', timezone_id=zone)
            current.set_default_timeout(7000)
            current.on('pageerror', lambda e: errors.append(str(e)))
            current.route(ENTRY + '*', lambda r: r.fulfill(body=html, content_type='text/html'))
            current.route(re.compile(r'^https?://[^/]+/api/'), mock)
            return current

        page = new_page('America/Los_Angeles')
        form = page.locator('#app')
        options = page.locator('.el-select-dropdown__item:visible')

        def choice(label):
            heading = page.locator('.el-form-item__label', has_text=re.compile('^' + label + '$'))
            return form.locator('.settlement-choice').filter(has=heading)

        def select(label):
            return choice(label).locator('.el-select')

        def open_options(label):
            select(label).click()
            expect(options.first).to_have_text('未填写')
            if label == '计费口径':
                expect(options).to_have_text(['未填写', '不含税', '含税'])
            elif label in ('对账单主体', '发票主体'):
                expect(options).to_have_text(['未填写', '广州总公司', '深圳分公司', '上海分公司'])

        def change(label, display, value):
            open_options(label)
            with page.expect_response(is_saved):
                options.filter(has_text=re.compile('^' + display + '$')).click()
            expect(options).to_have_count(0)
            expect(select(label)).to_contain_text(display)
            assert writes[-1][:2] == (kind, module)
            assert writes[-1][2][FIELDS[label]] == value, writes[-1]
            assert set(writes[-1][2]).intersection(FIELDS.values()) == {FIELDS[label]}

        def is_saved(response):
            return response.request.method == 'PUT' and API in response.url and response.ok

        def note(label):
            prefix = '子客户' if kind == 'sub-client' else ''
            return form.get_by_role('textbox', name=prefix + label + '说明', exact=True)

        def open_history(current):
            history = current.locator('.subject-history')
            expect(history.locator('.el-table')).to_have_count(0)
            history.get_by_text('主体修改记录', exact=True).click()
            rows = history.locator('.el-table__body tr')
            expect(rows.last).to_contain_text('2026/10/09 17:18:43演示人员对账单主体未填写广州总公司人工调整')
            expect(rows.nth(-2)).to_contain_text('2026/10/09 17:18:43演示人员发票主体未填写广州总公司自动同步')
            return rows

        for kind, module in [('client', 'all'), ('sub-client', 'recruitment')]:
            entry = f'{ENTRY}?kind={kind}&module={module}'
            page.goto(entry)
            expect(form).to_contain_text('人工调整 · 演示人员')
            expect(choice('计费口径')).to_contain_text('项目同步 · 2/3 个项目 · RP-DEMO')
            expect(form).not_to_contain_text('默认计费口径')
            fields = {label: key for label, key in FIELDS.items() if module == 'all' or label != '发票主体'}
            expect(form.locator('.settlement-choice .el-form-item__label')).to_have_text(list(fields))
            expect(form.locator('.el-select')).to_have_count(len(fields))
            if kind == 'client':
                expect(form).not_to_contain_text('客户付款账期')
                expect(choice('发票主体')).to_contain_text('自动带入对账单主体')
                statement = select('对账单主体').bounding_box()
                invoice = select('发票主体').bounding_box()
                assert statement['x'] < invoice['x'] and abs(statement['y'] - invoice['y']) < 1
                open_options('计费口径')
                SCREENSHOT.parent.mkdir(parents=True, exist_ok=True)
                page.wait_for_function("() => document.getAnimations().every(a=>a.playState!=='running')")
                bottom = max(box['y'] + box['height'] for box in (form.bounding_box(), options.last.bounding_box()))
                page.screenshot(path=SCREENSHOT, clip=dict(x=0, y=0, width=page.viewport_size['width'], height=bottom+28))
                page.keyboard.press('Escape')
                expect(options).to_have_count(0)
                history = open_history(page)
                change('发票主体', '深圳分公司', 'shenzhen')
                expect(select('对账单主体')).to_contain_text('广州总公司')
                expect(history.first).to_contain_text('发票主体广州总公司深圳分公司人工调整')
                area = form.bounding_box()
                page.screenshot(path=HISTORY_SCREENSHOT, animations='disabled', clip=dict(
                    x=0, y=0, width=page.viewport_size['width'], height=area['y']+area['height']+28))
                change('对账单主体', '未填写', None)
                change('发票主体', '上海分公司', 'shanghai')
                expect(choice('对账单主体')).to_contain_text('自动带入发票主体')
                expect(select('对账单主体')).to_contain_text('上海分公司')
                expect(history.first).to_contain_text('对账单主体未填写上海分公司自动同步')
                change('发票主体', '未填写', None)
                change('对账单主体', '广州总公司', 'guangzhou')
                expect(select('发票主体')).to_contain_text('广州总公司')
                expect(history.first).to_contain_text('发票主体未填写广州总公司自动同步')
                change('发票主体', '深圳分公司', 'shenzhen')
            else:
                expect(form.locator('.subject-history')).to_have_count(0)
                expect(choice('发票主体')).to_have_count(0)

            for label, key in fields.items():
                if key.endswith('_required'):
                    change(label, '无需', False)
                change(label, '未填写', None)
                field = note(label)
                field.fill('演示' + label)
                expect(field).to_have_value('演示' + label)
                with page.expect_response(is_saved):
                    field.blur()
                expect(field).to_be_enabled()
                group = 'document_notes' if key.endswith('_required') else 'preference_notes'
                assert writes[-1][2][group] == {key.removesuffix('_required'): '演示' + label}, writes[-1]

            change('计费口径', '含税', 'incl_tax')
            count = len(writes)
            page.goto(entry + '&readonly')
            for label in fields:
                expect(select(label).get_by_role('combobox')).to_be_disabled()
                expect(select(label)).to_contain_text('含税' if label == '计费口径' else '未填写')
                expect(note(label)).to_have_value('演示' + label)
                expect(note(label)).to_be_disabled()
            if module == 'all':
                expect(open_history(page).first).to_contain_text('发票主体深圳分公司未填写人工调整')
                page.set_viewport_size(dict(width=480, height=820))
                statement = select('对账单主体').bounding_box()
                invoice = select('发票主体').bounding_box()
                assert statement['x'] < invoice['x'] and abs(statement['y'] - invoice['y']) < 1
                assert invoice['x'] + invoice['width'] <= 480
                page.set_viewport_size(dict(width=1580, height=860))
                for zone in ('UTC', 'Asia/Hong_Kong'):
                    other_page = new_page(zone)
                    other_page.goto(entry + '&readonly')
                    open_history(other_page)
                    other_page.close()
            assert len(writes) == count
        assert not errors, errors
        browser.close()
        print(f'PASS: client and sub-client settlement choices, {len(writes)} mocked saves, {SCREENSHOT}')


if __name__ == '__main__':
    run()
