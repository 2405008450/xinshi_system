"""项目选择两级子客户。挂载实际笔译新增及编辑窗口，仅加载本机 Vite 静态模块，所有业务请求均拦截。"""
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright

from verify_existing_project_batch_ui import BASE, MOCK_REQUESTS, project_page


ROUTE = '/project-sub-client-picker-test'
OUT = Path(__file__).resolve().parents[1] / 'tmp' / 'second-level-clients'
ORDER = 'TP-261213-999'
VIEWPORT = {'width': 1680, 'height': 1200}


def family(key, number, name, rows):
    code = f'CL-261213-{number:03}'
    children = []
    for suffix, title in rows:
        parent = suffix.rsplit('.', 1)[0]
        children.append({
            'id': key + suffix, 'parent_client_id': key, 'parent_sub_client_id': key + parent if parent else None,
            'sub_client_code': code + suffix, 'client_short_name': title, 'client_name': name + '集团' + title,
        })
    return {'id': key, 'client_code': code, 'client_short_name': name, 'client_name': name + '集团',
            'customer_type': '企业客户', 'sub_clients': children}


def verify(browser):
    html = project_page().replace('h(Projects)', 'h(Projects,{ref:vm=>window.vm=vm})')
    html = html.replace('<link rel="stylesheet" href="/src/styles/common.css">',
                        '<link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css">')
    clients = {
        'a': family('a', 1, '演示科技', [('.001', '研发中心'), ('.001.001', '测试组')]),
        'b': family('b', 2, '示例出版', [
            ('.001', '华东分社'), ('.002', '华南分社'),
            ('.001.001', '少儿编辑部'), ('.001.002', '教育编辑部'), ('.002.001', '科技编辑部'),
        ]),
        'c': family('c', 3, '演示传媒', []),
        'd': family('d', 4, '演示贸易', [('.001', '德氛'), ('.001.001', '资料组')]),
        'e': family('e', 5, '示例商贸', [('.001', '德氛分部'), ('.002', '德氛')]),
    }
    project = {
        'id': 'p1', 'order_no': ORDER, 'project_name': '教材.docx', 'source_file_name': '教材.docx',
        'client_id': 'b', 'client_short_name': '教育编辑部', 'client_name': '示例出版集团教育编辑部',
        'sub_client_id': 'b.001.002', 'contact_name': '演示联系人', 'customer_type': '企业客户',
        'service_content': '翻译', 'project_status': 'confirmed', 'word_count_matrix': {'company': {'words': 120}},
        'sub_orders': [], 'sub_order_count': 0,
    }
    errors, lookups, created = [], [], []

    def respond(route):
        request = route.request
        url = urlparse(request.url)
        path = url.path
        if not request.url.startswith(BASE + '/'):
            errors.append('拦截了非本机请求')
            return route.abort()
        if path == ROUTE:
            return route.fulfill(content_type='text/html', body=html)
        if not path.startswith('/api/'):
            return route.abort()
        if path == '/api/projects/translation/p1/entry-deadlines':
            return route.fulfill(json={})
        if request.method == 'POST' and path == '/api/clients/c/sub_clients':
            data = request.post_data_json
            created.append(data)
            row = dict(data, id='c.001', sub_client_code='CL-261213-003.001', parent_sub_client_id=None)
            clients['c']['sub_clients'].append(row)
            return route.fulfill(status=201, json=row)
        if request.method != 'GET' and path.startswith(('/api/clients/', '/api/projects/', '/api/project-files/')):
            errors.append((request.method, path))
            return route.fulfill(status=400, json={'detail': '选择期间不应写入业务数据'})
        data = []
        if path in ('/api/projects/translation/list-page', '/api/projects/translation/page'):
            data = {'items': [{**project, 'list_projection': True}], 'total': 1}
        elif path == '/api/projects/translation/p1':
            data = project
        elif path in ('/api/clients/', '/api/clients/options'):
            query = parse_qs(url.query).get('client_short_name', [''])[0]
            data = [row for row in clients.values() if query in row['client_short_name']]
        elif path.startswith('/api/clients/') and path.split('/')[-1] in clients:
            key = path.split('/')[-1]
            lookups.append(key)
            data = clients[key]
        elif path.startswith('/api/client-contact-people'):
            data = {'contact_people': [{'name': '演示联系人'}], 'can_view_contacts': True}
        elif path.endswith('/editor-drafts'):
            data = {'payload': None, 'revision': 0}
        elif path.endswith('/business-numbers/reserve'):
            data = {'token': '00000000-0000-4000-8000-000000000099', 'number': ORDER}
        elif path.endswith('/page'):
            data = {'items': [], 'total': 0}
        return route.fulfill(json=data)

    context = browser.new_context(viewport=VIEWPORT, service_workers='block')
    context.route(MOCK_REQUESTS, respond)
    context.add_init_script("""
        localStorage.setItem('user_id','demo-form');
        localStorage.setItem('token','mock-token');
        localStorage.setItem('user_roles','["admin"]');
        localStorage.setItem('user_permissions','["projects:read","projects:write","project_files:read","project_files:write","clients:read"]');
    """)
    page = context.new_page()
    page.set_default_timeout(12000)
    page.on('pageerror', lambda error: errors.append(str(error)))
    editor = page.locator('.project-editor-dialog:visible')
    client = editor.locator('[data-field-key="clientShortName"]:visible')
    mother = client.locator('input').first
    short = editor.get_by_placeholder('选择或输入子客户简称')
    full = editor.get_by_placeholder('输入子客户全称（选填）')
    prompt = editor.locator('.project-sub-client-hint:visible')
    badge = prompt.locator('.el-tag')
    second_button = editor.get_by_role('button', name='二级子客户', exact=True)
    picker = page.locator('.project-child-picker:visible')
    nickname = picker.get_by_placeholder('选择已有或输入新简称')
    choices = page.locator('.el-autocomplete-suggestion:visible li')

    def choose_mother(key):
        name = clients[key]['client_short_name']
        mother.fill(name)
        choices.get_by_text(name, exact=True).first.click()
        expect(mother).to_have_value(name)
        expect(prompt).not_to_contain_text('正在读取')

    def assert_values(first, second='', name=''):
        page.wait_for_function("""([a,b,n])=>{
          const f=window.vm.$.setupState.form;
          return (f.subClientId||'')===a && (f.secondSubClientId||'')===b && (f.secondSubClientShortName||'')===n
        }""", arg=[first, second, name], timeout=4000)
        payload = page.evaluate("""()=>{
          const {cleanPayload,form}=window.vm.$.setupState;
          const data=cleanPayload({...form});
          return [data.subClientId,data.secondSubClientShortName,'secondSubClientId' in data]
        }""")
        assert payload == [second or first or None, name or None, False], payload
        if name:
            expect(badge).to_contain_text(name)
        else:
            expect(badge).to_have_count(0)

    def drag_and_reopen(button):
        start = picker.bounding_box()
        header = picker.locator('.el-dialog__header').bounding_box()
        page.mouse.move(header['x'] + 15, header['y'] + 18)
        page.mouse.down()
        page.mouse.move(header['x'] + 125, header['y'] + 54, steps=8)
        assert picker.bounding_box()['x'] > start['x'] + 50
        page.mouse.move(1900, 1340, steps=8)
        page.mouse.up()
        edge = picker.bounding_box()
        assert edge['x'] + edge['width'] <= VIEWPORT['width'] + 1
        assert edge['y'] + edge['height'] <= VIEWPORT['height'] + 1
        picker.get_by_role('button', name='关闭窗口', exact=True).click()
        expect(picker).to_have_count(0)
        button.click()
        expect(picker).to_be_visible()
        page.wait_for_function("""start=>{
            const box=document.querySelector('.project-child-picker').getBoundingClientRect()
            return Math.abs(box.x-start.x)<2 && Math.abs(box.y-start.y)<2
        }""", arg=start)

    def confirm():
        picker.get_by_role('button', name='确定', exact=True).click()
        expect(picker).to_have_count(0)

    page.goto(BASE + ROUTE, timeout=45000)
    page.get_by_role('button', name='新增项目', exact=True).click()
    expect(second_button).to_be_disabled()
    choose_mother('a')
    expect(short).to_have_value('研发中心')
    expect(full).to_have_value('演示科技集团研发中心')
    expect(picker).to_have_count(0)
    assert_values('a.001')
    choose_mother('b')
    expect(picker).to_contain_text('请选择一家一级子客户')
    expect(picker.locator('tr.el-table__row')).to_have_count(2)
    expect(picker).not_to_contain_text('编辑部')
    drag_and_reopen(prompt.get_by_role('button', name=re.compile('选择子客户')))
    page.mouse.move(0, 0)
    picker.screenshot(path=OUT / 'project-single-picker.png', animations='disabled')
    picker.locator('tr.el-table__row').filter(has_text='华东分社').get_by_role('button', name='选择', exact=True).click()
    expect(short).to_have_value('华东分社')
    assert_values('b.001')
    second_button.click()
    expect(nickname).to_have_value('')
    expect(picker.locator('input:visible')).to_have_count(1)
    drag_and_reopen(second_button)
    nickname.click()
    expect(choices).to_have_count(2)
    expect(choices.first).to_contain_text('少儿编辑部')
    expect(choices.last).to_contain_text('教育编辑部')
    choices.filter(has_text='教育编辑部').click()
    expect(nickname).to_have_value('教育编辑部')
    expect(choices).to_have_count(0)
    page.mouse.move(0, 0)
    picker.screenshot(path=OUT / 'project-second-name.png', animations='disabled')
    confirm()
    assert_values('b.001', 'b.001.002', '教育编辑部')
    short.evaluate('el=>el.scrollIntoView({block:"center"})')
    page.mouse.move(0, 0)
    top = client.bounding_box()
    bottom = prompt.bounding_box()
    page.screenshot(path=OUT / 'project-second-selected.png', animations='disabled', clip={
        'x': top['x'] - 15, 'y': top['y'] - 15, 'width': bottom['width'] + 30,
        'height': bottom['y'] + bottom['height'] - top['y'] + 30,
    })
    second_button.click()
    nickname.fill('临时编辑部')
    picker.get_by_role('button', name='取消', exact=True).click()
    assert_values('b.001', 'b.001.002', '教育编辑部')
    second_button.click()
    expect(nickname).to_have_value('教育编辑部')
    nickname.fill('')
    confirm()
    assert_values('b.001')
    second_button.click()
    nickname.fill('  新媒体编辑部  ')
    confirm()
    assert_values('b.001', '', '新媒体编辑部')
    badge.locator('.el-tag__close').click()
    assert_values('b.001')
    second_button.click()
    nickname.fill('少儿编辑部')
    confirm()
    assert_values('b.001', 'b.001.001', '少儿编辑部')
    prompt.get_by_role('button', name=re.compile('选择子客户')).click()
    picker.locator('tr.el-table__row').filter(has_text='华南分社').click()
    assert_values('b.002')
    second_button.click()
    nickname.click()
    expect(choices).to_have_count(1)
    choices.filter(has_text='科技编辑部').click()
    confirm()
    assert_values('b.002', 'b.002.001', '科技编辑部')
    choose_mother('c')
    expect(short).to_have_value('')
    expect(full).to_have_value('')
    expect(second_button).to_be_disabled()
    assert_values('')
    open_picker = prompt.get_by_role('button', name=re.compile('选择子客户'))
    open_picker.click()
    add = picker.get_by_role('button', name='新增并选择')
    expect(add).to_be_in_viewport()
    add.click()
    expect(picker).to_contain_text('请输入子客户简称')
    new_short = picker.get_by_placeholder('输入新子客户简称')
    new_short.fill('  新分社  ')
    picker.get_by_placeholder('选填，留空使用简称').fill('  演示传媒新分社  ')
    add.click()
    expect(picker).to_have_count(0)
    assert_values('c.001')
    expect(short).to_have_value('新分社')
    expect(full).to_have_value('演示传媒新分社')
    open_picker.click()
    expect(new_short).to_have_value('')
    expect(picker.locator('tr.el-table__row')).to_have_count(1)
    new_short.fill('新分社')
    add.click()
    expect(page.get_by_text('该母客户下已有相同简称，请在列表中选择')).to_be_visible()
    picker.get_by_role('button', name='取消', exact=True).click()
    assert created == [dict(parent_client_id='c', client_short_name='新分社', client_name='演示传媒新分社')]
    choose_mother('d')
    expect(nickname).to_be_visible()
    expect(picker).to_contain_text('已选择德氛')
    nickname.click()
    choices.filter(has_text='资料组').click()
    confirm()
    assert_values('d.001', 'd.001.001', '资料组')
    choose_mother('e')
    picker.locator('tr.el-table__row').filter(has_text='德氛分部').click()
    assert_values('e.001')
    expect(picker).to_have_count(0)
    prompt.get_by_role('button', name=re.compile('选择子客户')).click()
    picker.get_by_text('德氛', exact=True).click()
    expect(nickname).to_be_visible()
    expect(picker).to_contain_text('已选择德氛')
    picker.get_by_role('button', name='取消', exact=True).click()
    expect(picker).to_have_count(0)
    assert_values('e.002')
    second_button.click()
    nickname.fill('新部门')
    confirm()
    assert_values('e.002', '', '新部门')
    choose_mother('c')
    short.fill('德氛')
    short.press('Tab')
    expect(nickname).to_be_visible()
    picker.get_by_role('button', name='取消', exact=True).click()
    expect(picker).to_have_count(0)
    page.goto(BASE + ROUTE, timeout=45000)
    page.get_by_role('button', name='编辑', exact=True).first.click()
    expect(mother).to_have_value('示例出版')
    expect(short).to_have_value('华东分社')
    expect(full).to_have_value('示例出版集团华东分社')
    assert_values('b.001', 'b.001.002', '教育编辑部')
    expect(picker).to_have_count(0)
    page.set_viewport_size({'width': 740, 'height': 840})
    editor.get_by_role('tab', name='项目文件', exact=True).click()
    editor.locator('.dialog-field-search-header__search input').first.fill('子客户简')
    page.locator('.project-field-search-option:visible').filter(has_text='子客户简称').first.click()
    expect(short).to_be_in_viewport()
    expect(editor.get_by_role('button', name='保存', exact=True)).to_be_in_viewport()
    second_button.click()
    expect(nickname).to_have_value('教育编辑部')
    expect(picker.get_by_role('button', name='确定', exact=True)).to_be_in_viewport()
    assert picker.bounding_box()['width'] <= 708
    confirm()
    project.update(client_id='d', sub_client_id='d.001.001', client_short_name='资料组')
    page.goto(BASE + ROUTE, timeout=45000)
    page.get_by_role('button', name='编辑', exact=True).first.click()
    expect(short).to_have_value('德氛')
    assert_values('d.001', 'd.001.001', '资料组')
    expect(picker).to_have_count(0)
    project.update(sub_client_id='d.001', client_short_name='德氛')
    page.goto(BASE + ROUTE, timeout=45000)
    page.get_by_role('button', name='编辑', exact=True).first.click()
    expect(nickname).to_be_visible()
    expect(picker).to_contain_text('已选择德氛')
    assert not errors, errors
    print('PASS 一级自动带入与单选、二级新增与选择、清空与切换、末级编辑回显、弹窗复位。客户读取顺序', lookups)
    context.close()


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        with playwright.chromium.launch(channel='msedge') as browser:
            verify(browser)
