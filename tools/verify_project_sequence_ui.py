"""四类项目流水号新增/编辑回归；所有业务接口模拟，不访问业务数据库。"""
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

BASE = 'http://127.0.0.1:3000'
compiled = urlopen(BASE + '/src/main.js', timeout=20).read().decode()
vue = re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', compiled).group(1)
# 与日期调整共用真实 AppForm 和四类项目的新增/编辑测试宿主。
source = Path('tools/verify_project_date_adjustment_ui.py').read_text(encoding='utf-8')
scope = dict(vue=vue, json=json)
exec(source[source.index("html='''"):source.index('codes=dict')], scope)
html = scope['html']
codes = dict(translation='TP', interpretation='IP', annotation='AP', recruitment='HP')
names = dict(translation='笔译', interpretation='口译', annotation='标注', recruitment='招聘')
leases, history, created, errors = {}, {}, [], []


def api(route):
    request = route.request
    path = urlparse(request.url).path.removeprefix('/api')
    data = request.post_data_json if request.method == 'POST' and request.post_data else {}
    result = {'ok': True, 'items': [], 'total': 0}
    if path == '/business-numbers/reserve':
        result = dict(token=str(uuid4()), number=codes[data['kind']] + '-261203-001')
        leases[result['token']] = (data['kind'], result['number'])
    elif path.endswith('/sequence'):
        kind, before = leases[path.split('/')[2]]
        if data['sequence'] == 13:
            route.fulfill(status=409, json={'detail': '目标订单号已被占用'})
            return
        number = before.rsplit('-', 1)[0] + '-' + str(data['sequence']).zfill(3)
        result = dict(token=str(uuid4()), number=number)
        leases[result['token']] = (kind, number)
    elif path.endswith('/history'):
        result = dict(items=history.get(path.split('/')[3], []))
    elif path.startswith('/business-numbers/project-sequence/'):
        kind = path.split('/')[3]
        if data['sequence'] == 13:
            route.fulfill(status=409, json={'detail': '目标订单号已被占用'})
            return
        number = data['expected_order_no'].rsplit('-', 1)[0] + '-' + str(data['sequence']).zfill(3)
        history[kind] = [dict(previous_order_no=data['expected_order_no'], order_no=number,
                              reason=data['reason'], actor_name='服务器操作人', occurred_at='2026-12-05T12:00:00+08:00')]
        result = dict(order_no=number, updated_at='2026-12-05T12:00:00+08:00')
    elif path.startswith('/projects/') and request.method == 'POST':
        kind = path.split('/')[2]
        changes = json.loads(unquote(request.headers.get('x-project-date-adjustments', '[]')))
        created.append((kind, changes))
        history[kind] = [{**row, 'actor_name': '服务器操作人', 'occurred_at': '2026-12-05T12:00:00+08:00'} for row in changes]
        result = dict(id=str(uuid4()), updated_at='2026-12-05T12:00:00+08:00')
    route.fulfill(json=result)


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel='msedge', headless=True)
    page = browser.new_page(viewport=dict(width=1440, height=1080), timezone_id='America/New_York')
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.route(BASE + '/api/**', api)
    page.route(BASE + '/project-sequence-check', lambda route: route.fulfill(content_type='text/html', body=html))
    page.goto(BASE + '/project-sequence-check', wait_until='domcontentloaded')
    for kind, label in names.items():
        for mode in ['create', 'edit']:
            history[kind] = []
            if kind != 'translation' or mode != 'create':
                page.get_by_role('button', name=label + ('新增' if mode == 'create' else '编辑'), exact=True).click()
            entry = page.get_by_role('button', name='修改订单号', exact=True)
            expect(entry).to_be_visible()
            if mode == 'create':
                page.wait_for_function('window.qa.form.orderNo.endsWith("-001")')
            entry.click()
            dialog = page.get_by_role('dialog', name='修改订单号', exact=True)
            serial = dialog.get_by_role('spinbutton', name='订单号新流水号', exact=True)
            serial.fill('17')
            dialog.get_by_role('button', name='确认修改', exact=True).click()
            expect(dialog.get_by_text('请填写调整原因', exact=True)).to_be_visible()
            dialog.get_by_placeholder('请说明为什么修改订单号流水号').fill('核对实际订单流水号')
            serial.fill('13')
            dialog.get_by_role('button', name='确认修改', exact=True).click()
            expect(dialog.get_by_text('目标订单号已被占用', exact=True)).to_be_visible()
            expect(dialog.get_by_role('textbox').first).to_have_value(codes[kind] + '-261203-001')
            serial.fill('17')
            dialog.get_by_role('button', name='确认修改', exact=True).click()
            expect(dialog.get_by_role('textbox').first).to_have_value(codes[kind] + '-261203-017')
            expect(dialog.locator('.el-table')).to_contain_text('核对实际订单流水号')
            expect(dialog.locator('.el-table')).to_contain_text('待项目保存' if mode == 'create' else '服务器操作人')
            if kind == 'translation' and mode == 'create':
                panel = dialog.locator('.el-dialog')
                before = panel.bounding_box()
                header = dialog.locator('.el-dialog__header').bounding_box()
                page.mouse.move(header['x'] + 300, header['y'] + 12)
                page.mouse.down(); page.mouse.move(header['x'] + 380, header['y'] + 52, steps=8); page.mouse.up()
                moved = panel.bounding_box()
                assert moved['x'] > before['x'] + 20 and moved['x'] >= 0
                dialog.get_by_role('button', name='关闭', exact=True).last.click()
                entry.click()
                assert abs(panel.bounding_box()['x'] - before['x']) < 3
                dialog.locator('.app-window-controls button').last.click()
                expect(dialog).not_to_be_visible()
                entry.click()
            if kind == 'recruitment' and mode == 'edit':
                page.set_viewport_size(dict(width=760, height=720))
                expect(dialog.get_by_role('button', name='确认修改', exact=True)).to_be_visible()
                dialog.locator('.el-dialog__body').evaluate('(element)=>{element.scrollTop=element.scrollHeight}')
                expect(dialog.get_by_role('button', name='关闭', exact=True).last).to_be_visible()
            dialog.get_by_role('button', name='关闭', exact=True).last.click()
            if mode == 'create':
                page.get_by_role('button', name='保存新增项目', exact=True).click()
                page.wait_for_function('window.qa.form.id!==""')
                entry.click()
                expect(dialog.locator('.el-table')).to_contain_text('服务器操作人')
                dialog.get_by_role('button', name='关闭', exact=True).last.click()
            page.get_by_role('button', name='关闭项目窗口', exact=True).click()
            expect(page.locator('.el-dialog:visible')).to_have_count(0)
            print(kind, mode, 'PASS', flush=True)
    assert len(created) == 4
    for kind, changes in created:
        assert changes[-1]['adjustment_type'] == 'sequence'
        assert changes[-1]['order_no'] == codes[kind] + '-261203-017'
        assert changes[-1]['from_date'] == changes[-1]['to_date'] == '2026-12-03'
    assert not errors, errors
    browser.close()
    print('PASS: 四类新增/编辑、重号拦截、保留日期、调整原因、正式审计、嵌套拖拽与复位、小屏固定底栏；所有业务接口隔离')
