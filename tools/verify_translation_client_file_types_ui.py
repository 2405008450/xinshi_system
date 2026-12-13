"""笔译指定客户的文件分类录入验证。仅加载本机 Vite 静态模块，全部接口使用演示数据。"""
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

from verify_existing_project_batch_ui import BASE, MOCK_REQUESTS, project_page


ROUTE = '/test-translation-client-file-types'
CLIENT = '凯琛留学教育'
ORDER = 'TP-261213-999'
FOLDER = Path(__file__).resolve().parents[1] / 'tmp' / 'second-level-clients'
TYPES = [
    '发票', '成绩单', '身份证', '户口簿', '获奖证书', '营业执照', '出生证', '银行流水',
    '毕业证/学位证', '结婚证/离婚证', '其余各类证明文件',
]


def verify(browser):
    html = project_page().replace('h(Projects)', 'h(Projects,{ref:vm=>window.vm=vm})')
    html = html.replace('<link rel="stylesheet" href="/src/styles/common.css">',
                        '<link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css">')
    project, stored = {}, {}
    requests, errors = [], []

    def respond(route):
        request = route.request
        path = urlparse(request.url).path
        if not request.url.startswith(BASE + '/'):
            return route.abort()
        if path == ROUTE:
            return route.fulfill(content_type='text/html', body=html)
        if not path.startswith('/api/'):
            return route.abort()
        data = []
        if path in ('/api/projects/translation/list-page', '/api/projects/translation/page'):
            data = {'items': [{**project, 'list_projection': True}] if project else [], 'total': int(bool(project))}
        elif path in ('/api/projects/translation/', '/api/projects/translation/p1'):
            if request.method in ('POST', 'PUT'):
                project.update({**request.post_data_json, 'id': 'p1', 'order_no': ORDER, 'sub_orders': []})
            data = project
        elif path == '/api/project-files/project/p1':
            data = [stored] if stored else []
        elif path in ('/api/project-files/', '/api/project-files/f1') and request.method in ('POST', 'PUT'):
            payload = request.post_data_json
            requests.append((request.method, payload['file_type'], payload['file_type_secondary']))
            stored.update({**payload, 'id': 'f1'})
            data = stored
        elif path == '/api/document-word-count/upload':
            assert b'name="certificate"' in request.post_data_buffer
            data={'job_id':'test'}
        elif path == '/api/document-word-count/jobs/test':
            data={'status':'completed','files':[{'name':'申请材料.docx','status':'counted','words':120,'pages':2,
                  'certificate':{'category':'发票','documents':2,'review':True}}]}
        elif path == '/api/projects/languages':
            data = [
                {'id': 'zh', 'code': 'zh-CN', 'label': '中文（简体）', 'aliases': ['中文']},
                {'id': 'en', 'code': 'en-US', 'label': '英语（美国）', 'aliases': ['英语']},
            ]
        elif path.startswith('/api/client-contact-people'):
            data = {'contact_people': [{'name': '演示联系人'}], 'can_view_contacts': True}
        elif path.endswith('/editor-drafts'):
            data = {'payload': None, 'revision': 0}
        elif path.endswith('/business-numbers/reserve'):
            data = {'token': '00000000-0000-4000-8000-000000000099', 'number': ORDER}
        elif path.endswith('/page'):
            data = {'items': [], 'total': 0}
        return route.fulfill(json=data)

    context = browser.new_context(viewport={'width': 1840, 'height': 1240}, service_workers='block')
    context.route(MOCK_REQUESTS, respond)
    page = context.new_page()
    page.set_default_timeout(12000)
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.add_init_script("""
        localStorage.setItem('user_id','file-demo');
        localStorage.setItem('token','mock-token');
        localStorage.setItem('user_roles','["admin"]');
        localStorage.setItem('user_permissions','["projects:read","projects:write","project_files:read","project_files:write"]');
    """)
    editor = page.locator('.project-editor-dialog:visible')
    first = editor.locator('[data-field-key="projectFileTypeLevel1"]:visible')
    second = editor.locator('[data-field-key="projectFileTypeLevel2"]:visible')
    contact = editor.locator('.project-contact-fields:visible .el-autocomplete').first
    options = page.locator('.el-select-dropdown:visible [role=option]')
    client = editor.locator('[data-field-key="clientShortName"]:visible')

    def set_client(name):
        page.evaluate('name=>window.vm.$.setupState.form.clientShortName=name', name)

    def screenshot(name):
        top, bottom = client.bounding_box(), second.bounding_box()
        page.mouse.move(0, 0)
        page.screenshot(path=FOLDER / name, animations='disabled', clip={
            'x': top['x'] - 20, 'y': top['y'] - 16, 'width': bottom['x'] + bottom['width'] - top['x'] + 40,
            'height': bottom['y'] - top['y'] + 384,
        })

    def save(expected):
        editor.get_by_role('button', name='保存', exact=True).click()
        try:
            expect(editor).not_to_be_visible(timeout=3500)
        except AssertionError:
            raise AssertionError((requests, errors, page.locator('.el-message,.el-form-item__error').all_inner_texts()))
        assert requests[-1] == expected, requests
        assert stored['storage_path'] == r'D:\演示资料\申请材料.docx'

    def reopen():
        page.goto(BASE + ROUTE, timeout=45000)
        page.get_by_role('button', name='编辑', exact=True).first.click()
        expect(first.locator('input')).to_be_enabled()

    page.goto(BASE + ROUTE, timeout=45000)
    page.get_by_role('button', name='新增项目', exact=True).click()
    expect(editor).to_be_visible()
    page.evaluate(r"""(name)=>Object.assign(window.vm.$.setupState.form,{
        clientId:'c1',clientName:'演示客户',clientShortName:name,
        customerType:'企业客户',sourceFileName:'申请材料.docx', originalStoragePath:'D:\\演示资料\\申请材料.docx',
        serviceContent:'翻译',languagePair:'中文（简体）→英语（美国）',wordCountMatrix:{company:{words:120}},
        customerRequirementProfessional:'无',customerRequirementSpecial:'无',projectStatus:'confirmed',
        customerReceptionTime:'2026-12-13T10:00:00+08:00',customerDeadlineTime:'2026-12-14T10:00:00+08:00'
    })""", CLIENT)
    expect(first.locator('.el-select')).to_contain_text('证件类')
    set_client(CLIENT + '分部')
    expect(first).to_have_count(0)
    editor.get_by_role('tab', name='项目文件', exact=True).click()
    expect(editor.get_by_placeholder('请输入一级类型', exact=True)).to_have_value('')
    editor.get_by_role('tab', name='新增母订单', exact=True).click()
    set_client(CLIENT)
    page.wait_for_function("()=>window.vm.$.setupState.form.clientContactVersion==='new'")
    contact.locator('input').fill('演示联系人')
    contact.locator('input').press('Tab')
    expect(editor.locator('.project-contact-fields:visible .el-form-item__error')).to_have_count(0)
    expect(first.locator('.el-select')).to_contain_text('证件类')
    page.evaluate("window.xinshiDesktop={inspectSingleTranslationSource:async()=>({name:'申请材料.docx',bytes:new Uint8Array([1])})}")
    editor.get_by_role('button',name='提取文件名与工作量',exact=True).click()
    expect(second).to_contain_text('发票')
    expect(second).to_contain_text('需人工核实')
    assert page.evaluate('window.vm.$.setupState.form.wordCountMatrix.company.documents') == 2
    first.evaluate('el => el.scrollIntoView({block:"center"})')
    assert contact.bounding_box()['x'] < first.bounding_box()['x'] < second.bounding_box()['x']
    second.locator('.el-select').click()
    expect(options).to_have_text(TYPES)
    screenshot('translation-client-file-types.png')
    options.get_by_text('成绩单', exact=True).click()
    editor.get_by_role('tab', name='新增母子订单', exact=True).click()
    expect(second).to_contain_text('成绩单')
    editor.get_by_role('tab', name='项目文件', exact=True).click()
    expect(editor.get_by_placeholder('请输入一级类型', exact=True)).to_have_count(0)
    editor.get_by_role('tab', name='新增母订单', exact=True).click()
    save(('POST', '证件类', '成绩单'))
    reopen()
    expect(second).to_contain_text('成绩单')
    first.locator('input').fill('其他留学材料')
    expect(options.filter(has_text='其他留学材料')).to_be_visible()
    first.locator('input').press('Enter')
    manual = second.get_by_placeholder('请输入二级类型')
    expect(manual).to_have_value('')
    manual.fill('申请书')
    save(('PUT', '其他留学材料', '申请书'))
    reopen()
    expect(first).to_contain_text('其他留学材料')
    expect(manual).to_have_value('申请书')
    set_client('其他客户')
    editor.get_by_role('tab', name='项目文件', exact=True).click()
    expect(editor.get_by_placeholder('请输入一级类型', exact=True)).to_have_value('其他留学材料')
    expect(editor.get_by_placeholder('请输入二级类型', exact=True)).to_have_value('申请书')
    assert not errors, errors
    context.close()
    print('PASS 指定客户分类、11 项证件、切换客户和页签、项目新增及编辑保存、重开保留自定义值', requests)


if __name__ == '__main__':
    FOLDER.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        with playwright.chromium.launch(channel='msedge') as browser:
            verify(browser)
