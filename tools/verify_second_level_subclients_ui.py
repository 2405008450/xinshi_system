"""在客户管理实际表单验证两级子客户。仅加载本机 Vite 静态资源，业务数据、编号和保存均为模拟。"""
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


BASE = 'http://localhost:3000'
ROUTE = '/second-level-subclients-test'
OUT = Path(__file__).resolve().parents[1] / 'tmp/second-level-clients'
MOTHER = '00000000-0000-4000-8000-000000000001'
FIRST = '00000000-0000-4000-8000-000000000002'
OTHER = '00000000-0000-4000-8000-000000000003'
CODE = 'CL-261213-001'
API = '/api/clients/' + MOTHER
ADD = '添加二级子客户'


def client_html():
    with urlopen(BASE + '/src/views/project/ProjectWorkspace.vue', timeout=30) as source:
        vue = re.search(r'''from ["']([^"']*/vue\.js[^"']*)''', source.read().decode()).group(1)
    return '''<!doctype html><meta charset="utf-8">
    <link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <link rel="stylesheet" href="/src/styles/theme.css">
    <link rel="stylesheet" href="/src/styles/common.css">
    <style>html,body,#app{height:100%;margin:0}#app{display:flex;flex-direction:column}</style>
    <div id="app"></div><script type="module">
    import {createApp} from VUE;
    import Clients from '/src/views/client/Clients.vue';
    import AppForm from '/src/components/common/AppForm.vue';
    import Dialog from '/src/components/common/DraggableFormDialog.vue';
    createApp(Clients).component('AppForm',AppForm).component('DraggableFormDialog',Dialog).mount('#app');
    </script>'''.replace('from VUE', 'from ' + json.dumps(vue))


def sample_child(key, suffix, name):
    return dict(id=key, parent_client_id=MOTHER, parent_sub_client_id=None, sub_client_code=CODE + suffix,
                client_short_name=name, client_name='示例出版集团' + name, customer_type='企业客户',
                client_status='active', contact_names=['示例联系人'])


def verify(browser):
    html = client_html()
    children = [sample_child(FIRST, '.001', '华东分社'), sample_child(OTHER, '.002', '华南分社')]
    client = dict(id=MOTHER, client_code=CODE, client_short_name='示例出版', client_name='示例出版集团',
                  operator_name='演示用户', operator_source='client_create', field_level1='文化传媒',
                  field_level2='图书出版', client_source='客户推荐', contact_names=['示例联系人'],
                  customer_type='企业客户', client_manager='示例联系人', client_status='active', sub_clients=children)
    reservations, creates, updates, errors = [], [], [], []

    def respond(route):
        request = route.request
        path = urlparse(request.url).path
        if not request.url.startswith(BASE + '/'):
            errors.append('已拦截非本机请求')
            return route.abort()
        if path == ROUTE:
            return route.fulfill(content_type='text/html', body=html)
        if not path.startswith('/api/'):
            return route.abort()
        data = {'items': [], 'total': 0, 'ready': True, 'version': '1'}
        if path == '/api/clients/page':
            data = {'items': [client], 'total': 1}
        elif path in ('/api/clients/project-manager-options', '/api/clients/options'):
            data = []
        elif path == API and request.method == 'GET':
            data = client
        elif path == '/api/business-numbers/reserve':
            args = request.post_data_json
            parent = args['parent_id']
            if args['kind'] != 'subclient':
                return route.fulfill(json={'token': str(uuid4()), 'number': CODE})
            reservations.append(args)
            prefix = CODE if parent == MOTHER else next((c['sub_client_code'] for c in children if c['id'] == parent), None)
            if not prefix:
                errors.append(('invalid parent', args))
                return route.fulfill(status=400, json={'detail': '无效的上级客户'})
            index = sum((c.get('parent_sub_client_id') or MOTHER) == parent for c in children) + 1
            data = {'token': str(uuid4()), 'number': f'{prefix}.{index:03}'}
        elif path == API + '/sub_clients' and request.method == 'POST':
            payload = request.post_data_json
            creates.append(payload)
            data = {**payload, 'id': str(uuid4())}
            # 模拟服务器按创建先后返回，验证展示时会把二级排在对应一级下面。
            children.append(data)
        elif path.startswith('/api/clients/sub_clients/') and request.method == 'PUT':
            key = path.rsplit('/', 1)[1]
            payload = request.post_data_json
            updates.append((key, payload))
            data = next(c for c in children if c['id'] == key)
            data.update(payload)
        elif path.startswith('/api/clients/') and request.method != 'GET':
            errors.append((request.method, path))
        elif 'translation-customer-finance/page' in path:
            data['client_subtotals'] = []
        elif '/drafts/' in path:
            data = {}
        return route.fulfill(json=data)

    context = browser.new_context(viewport={'width': 1700, 'height': 1150}, service_workers='block')
    context.route(re.compile(r'^(?!' + re.escape(BASE) + r'/(?:src/|node_modules/|@|assets/))'), respond)
    context.add_init_script("""
        localStorage.setItem('user_id','demo-clients');
        localStorage.setItem('user_roles','["超级管理员"]');
        localStorage.setItem('user_permissions','["clients:read","clients:write","projects:read"]');
    """)
    page = context.new_page()
    page.set_default_timeout(12000)
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(BASE + ROUTE, timeout=45000)
    mother = page.locator('.client-form-dialog:visible')
    pane = mother.get_by_role('tabpanel', name='子客户管理', exact=True)
    rows = pane.locator('.el-table__body tbody tr.el-table__row')
    dialog = page.locator('.sub-client-editor-dialog:visible')

    def field(label):
        return dialog.locator('.el-form-item').filter(
            has=page.locator('.el-form-item__label', has_text=re.compile('^' + label + '$'))
        ).locator('input').first

    def row(suffix):
        return rows.filter(has_text=re.compile(re.escape(CODE + suffix) + r'(?!\.\d)'))

    def open_mother(*, screenshot=False):
        page.get_by_role('button', name='编辑', exact=True).first.click()
        if screenshot:
            expect(mother.get_by_role('tab', name='基本信息', exact=True)).to_have_attribute('aria-selected', 'true')
            expect(mother.get_by_role('button', name='确定', exact=True)).to_be_in_viewport()
            expect(mother.locator('.el-loading-mask:visible')).to_have_count(0)
            capture(mother, 'client-edit-basic.png')
        mother.get_by_role('tab', name='子客户管理', exact=True).click()
        expect(row('.001')).to_contain_text('华东分社')
        expect(row('.002')).to_contain_text('华南分社')

    def open_child(parent, suffix):
        previous = len(reservations)
        if parent:
            row('.001' if parent == FIRST else '.002').get_by_role('button', name=ADD, exact=True).click()
            expect(dialog).to_contain_text('新增二级子客户')
            name, code = ('华东分社', '.001') if parent == FIRST else ('华南分社', '.002')
            expect(field('上级子客户')).to_have_value(name + ' · ' + CODE + code)
            expect(field('上级子客户')).not_to_be_editable()
        else:
            pane.get_by_role('button', name='添加子客户', exact=True).click()
            expect(dialog).not_to_contain_text('上级子客户')
        expect(field('子客户编号')).to_have_value(CODE + suffix)
        expect(field('子客户简称')).to_have_value('')
        assert len(reservations) == previous + 1 and reservations[-1]['kind'] == 'subclient', reservations
        assert reservations[-1]['parent_id'] == (parent or MOTHER), reservations

    def capture(locator, name):
        page.mouse.move(0, 0)
        expect(page.locator('.el-message:visible')).to_have_count(0)
        locator.screenshot(path=OUT / name, animations='disabled')

    def save_new(parent, suffix, name, *, picture=False):
        field('子客户简称').fill(name)
        expect(field('子客户全称')).to_have_value('')
        if picture:
            field('子客户全称').fill('示例出版集团华东分社' + name)
        contacts = dialog.locator('.contact-names-editor')
        if contacts.get_attribute('open') is None:
            contacts.locator('summary').click()
        contacts.get_by_placeholder('请输入联系人姓名').first.fill('演示联系人')
        dialog.get_by_role('tab', name='基本信息', exact=True).click()
        if picture:
            dialog.locator('.el-dialog__body').evaluate('el=>{el.scrollTop=0}')
            capture(dialog, 'second-level-form.png')
        previous = len(creates)
        dialog.get_by_role('button', name='确定', exact=True).click()
        try:
            expect(dialog).not_to_be_visible()
        except AssertionError:
            raise AssertionError((errors, reservations, page.locator('.el-message,.el-form-item__error,.el-alert').all_inner_texts()))
        expect(row(suffix)).to_contain_text(name)
        assert len(creates) == previous + 1, creates
        payload = creates[-1]
        assert payload['parent_client_id'] == MOTHER and payload.get('parent_sub_client_id') == parent, payload
        assert payload['sub_client_code'] == CODE + suffix and payload['client_short_name'] == name, payload
        if parent:
            expect(row(suffix)).to_contain_text('二级')
            expect(row(suffix).get_by_role('button', name=ADD, exact=True)).to_have_count(0)
        else:
            expect(row(suffix).get_by_role('button', name=ADD, exact=True)).to_be_visible()

    open_mother(screenshot=True)
    expect(pane.get_by_role('button', name=ADD, exact=True)).to_have_count(2)
    open_child(FIRST, '.001.001')
    expect(dialog.get_by_role('button', name='确定', exact=True)).to_be_in_viewport()
    initial = dialog.bounding_box()
    header = dialog.locator('.el-dialog__header').bounding_box()
    page.mouse.move(header['x'] + 15, header['y'] + 18)
    page.mouse.down()
    page.mouse.move(header['x'] + 135, header['y'] + 50, steps=8)
    assert dialog.bounding_box()['x'] > initial['x'] + 40
    page.mouse.move(1850, 1250, steps=8)
    page.mouse.up()
    edge = dialog.bounding_box()
    assert edge['x'] + edge['width'] <= 1701 and edge['y'] + edge['height'] <= 1151, edge
    dialog.get_by_role('button', name='关闭窗口', exact=True).click()
    expect(dialog).not_to_be_visible()
    assert not creates
    open_child(FIRST, '.001.001')
    page.wait_for_function("""start=>{
        const box=document.querySelector('.sub-client-editor-dialog').getBoundingClientRect()
        return Math.abs(box.x-start.x)<2 && Math.abs(box.y-start.y)<2
    }""", arg=initial)
    save_new(FIRST, '.001.001', '少儿编辑部', picture=True)
    open_child(FIRST, '.001.002')
    save_new(FIRST, '.001.002', '教育编辑部')
    open_child(OTHER, '.002.001')
    save_new(OTHER, '.002.001', '科技编辑部')
    expect(rows).to_have_count(5)
    for index, suffix in enumerate(['.001', '.001.001', '.001.002', '.002', '.002.001']):
        expect(rows.nth(index)).to_contain_text(CODE + suffix)
    mother.get_by_role('button', name='最大化窗口', exact=True).click()
    expect(page.locator('.el-message:visible')).to_have_count(0)
    tabs = mother.locator('.el-tabs').filter(has=page.get_by_role('tab', name='子客户管理', exact=True)).first
    page.mouse.move(0, 0)
    tabs.screenshot(path=OUT / 'second-level-list.png', animations='disabled')

    mother.get_by_role('button', name='关闭窗口', exact=True).click()
    expect(mother).not_to_be_visible()
    open_mother()
    previous = len(reservations)
    row('.001.002').get_by_role('button', name='编辑', exact=True).click()
    expect(field('子客户编号')).to_have_value(CODE + '.001.002')
    expect(field('子客户简称')).to_have_value('教育编辑部')
    expect(dialog).to_contain_text('上级子客户')
    field('子客户简称').fill('教育出版部')
    dialog.get_by_role('button', name='确定', exact=True).click()
    expect(dialog).not_to_be_visible()
    expect(row('.001.002')).to_contain_text('教育出版部')
    assert len(reservations) == previous, reservations
    assert len(updates) == 1 and updates[0][0] == children[3]['id'], updates
    assert children[3]['parent_sub_client_id'] == FIRST and children[3]['parent_client_id'] == MOTHER
    open_child(None, '.003')
    save_new(None, '.003', '西部分社')
    expect(pane.get_by_role('button', name=ADD, exact=True)).to_have_count(3)
    assert not errors, errors
    context.close()


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        verify(browser)
        browser.close()
    print('PASS: second-level numbering, repeated creation, independent parents, edit, first level and dialog bounds')
