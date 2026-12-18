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


def verify(browser, check_folder=False):
    html = project_page().replace('h(Projects)', 'h(Projects,{ref:vm=>window.vm=vm})')
    html = html.replace('<link rel="stylesheet" href="/src/styles/common.css">',
                        '<link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css">')
    project, stored = {}, {}
    requests, errors = [], []
    counted = dict(name='申请材料.docx', file_index=0, status='counted', words=120, pages=2,
                   certificate=dict(category='银行流水',documents=2,review=True))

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
        elif path == '/api/sub-orders/project/p1':
            data = project.get('sub_orders', [])
        elif path in ('/api/project-files/', '/api/project-files/f1') and request.method in ('POST', 'PUT'):
            payload = request.post_data_json
            requests.append((request.method, payload['file_type'], payload['file_type_secondary']))
            stored.update({**payload, 'id': 'f1'})
            data = stored
        elif path == '/api/clients/':
            data = [dict(id='c1',client_short_name=CLIENT,client_name='演示客户',client_code='C1',customer_type='企业客户')]
        elif path.endswith('/sub-orders/shared-folder/tree'):
            data = dict(storage_path=r'\\demo.invalid\share\资料',folder_entries=[dict(relative_path='资料',files=['甲.pdf','乙.pdf'])])
        elif path.endswith('/document-word-count/discover'):
            data = dict(files=[dict(relative_path=name,size=10) for name in ('甲.pdf','乙.pdf')])
        elif path.endswith('/document-word-count/paths'):
            assert request.post_data_json['certificate']
            data={'job_id':'folder'}
        elif path.endswith('/jobs/folder'):
            data=dict(status='completed',files=[dict(name='甲.pdf',status='counted',words=11,pages=1,
                certificate=dict(category='其余各类证明文件',documents=1,review=True)),dict(name='乙.pdf',status='failed')])
        elif path == '/api/document-word-count/upload':
            assert b'name="certificate"' in request.post_data_buffer
            data={'job_id':'test'}
        elif path == '/api/document-word-count/jobs/test':
            data={'status':'completed','files':[counted]}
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
    variant = editor.locator('[data-field-key="bankVariant"]:visible')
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
        try:
            expect(page.locator('.project-list-row-actions')).to_be_visible(timeout=20000)
        except AssertionError:
            raise AssertionError((errors, page.locator('body').inner_text()[-500:]))
        page.get_by_role('button', name='编辑', exact=True).first.click()
        expect(first.locator('input')).to_be_enabled()

    page.goto(BASE + ROUTE, timeout=45000)
    page.get_by_role('button', name='新增项目', exact=True).click()
    expect(editor).to_be_visible()
    if check_folder:
        alert=page.locator('.el-message-box:visible')
        editor.locator('[data-field-key="originalStoragePath"] input:visible').click()
        expect(alert).to_contain_text('请先填写客户简称')
        alert.get_by_text('去填写',exact=True).click()
        expect(client.locator('input')).to_be_focused()
        editor.get_by_role('tab', name='新增母子订单',exact=True).click()
        editor.get_by_role('button',name='读取路径',exact=True).click()
        expect(alert).to_contain_text('请先填写客户简称')
        alert.get_by_text('去填写',exact=True).click()
        expect(client.locator('input')).to_be_focused()
        client.locator('input').fill('凯琛')
        page.locator('.client-suggestion:visible').filter(has_text=CLIENT).first.click()
        editor.get_by_role('button',name='读取路径',exact=True).click()
        batch=page.locator('.suborder-batch-create-dialog:visible')
        expect(batch).to_be_visible()
        page.wait_for_timeout(400)
        origin=batch.bounding_box()
        header=batch.locator('.el-dialog__header').first.bounding_box()
        page.mouse.move(header['x']+12,header['y']+12)
        page.mouse.down()
        page.mouse.move(1900,1300,steps=12)
        page.mouse.up()
        moved=batch.bounding_box()
        assert moved['x']>origin['x'] and moved['x']+moved['width']<=1841 and moved['y']+moved['height']<=1241
        batch.get_by_role('button',name='关闭窗口',exact=True).click()
        expect(batch).not_to_be_visible()
        editor.get_by_role('button',name='读取路径',exact=True).click()
        expect(batch).to_be_visible()
        page.wait_for_timeout(400)
        assert abs(batch.bounding_box()['x']-origin['x'])<2
        batch.get_by_placeholder('请输入企业 UNC 共享文件夹路径').fill(r'\\demo.invalid\share\资料')
        batch.get_by_role('button',name='读取共享文件夹',exact=True).click()
        table=batch.locator('.pending-file-counts:visible')
        expect(table).to_contain_text('需人工核实')
        page.set_viewport_size({'width':480,'height':760})
        table.scroll_into_view_if_needed()
        expect(batch.locator('.el-dialog__footer')).to_be_in_viewport()
        page.set_viewport_size({'width':1840,'height':1240})
        table.locator('.certificate-field .el-select').first.click()
        page.get_by_role('option',name='成绩单',exact=True).click()
        expect(table).not_to_contain_text('需人工核实')
        expect(options).to_have_count(0)
        table.locator('.certificate-field .el-select').nth(1).click()
        page.get_by_role('option',name='银行流水',exact=True).click()
        table.locator('.el-select:has([aria-label="银行流水版本"])').click()
        page.get_by_role('option',name='柜台打印版',exact=True).click()
        for name,metric,value in [('甲.pdf','字数',123),('甲.pdf','份数',2),('乙.pdf','页数／工作表数',5)]:
            table.get_by_title(name+' · 修改'+metric,exact=True).click()
            field=table.locator('input.count-cell')
            field.fill(str(value))
            field.press('Enter')
        batch.get_by_role('button',name='应用到新增表单',exact=True).click()
        expect(batch).not_to_be_visible()
        rows=page.evaluate('window.vm.$.setupState.form.pendingSubOrderDetails')
        expect(second).to_have_count(0)
        assert rows['001']['certificate']=={'category':'成绩单','review':False},rows
        assert rows['001']['wordCountMatrix']['company']['documents']==2
        assert rows['001']['wordCountMatrix']['company']['words']==123
        assert rows['002']['wordCountMatrix']['company']['pages']==5
        assert rows['002']['certificate']=={'category':'银行流水','review':False,'variant':'柜台打印版'},rows
        page.evaluate("""Object.assign(window.vm.$.setupState.form, {
            contactName:'演示联系人',serviceContent:'翻译',languagePair:'中文（简体）→英语（美国）',
            customerRequirementProfessional:'无',customerRequirementSpecial:'无',projectStatus:'confirmed',
            customerReceptionTime:'2026-12-13T10:00:00+08:00',customerDeadlineTime:'2026-12-14T10:00:00+08:00'
        })""")
        editor.get_by_role('button', name='保存', exact=True).click()
        expect(editor).not_to_be_visible()
        for suffix in ('001','002'):
            assert project['initial_sub_order_details'][suffix]['certificate'] == rows[suffix]['certificate']
        counts = project['initial_sub_order_details']
        assert counts['001']['word_count_matrix']['company']['documents'] == 2
        assert counts['001']['word_count_matrix']['company']['pages'] == 1
        assert counts['001']['word_count_matrix']['company']['words'] == 123
        assert counts['002']['word_count_matrix']['company']['pages'] == 5
        project.update(sub_order_count=2, sub_orders=[
            dict(id='s1',parent_project_id='p1',sub_order_no=ORDER+'.001',sub_project_name='汇总',
                 certificate=dict(category='银行流水'),word_count_matrix={}),
            dict(id='s2',parent_project_id='p1',sub_order_no=ORDER+'.001.001',sub_project_name='甲.pdf',
                 **counts['001']),
        ])
        reopen()
        expect(second).to_have_count(0)
        page.evaluate('window.vm.$.setupState.goToSubOrderManagement(window.vm.$.setupState.form)')
        manager = page.locator('.project-suborder-manager-dialog:visible')
        for region in ('.suborder-statistics-grid', '.suborder-management-table'):
            fields = manager.locator(region+' .certificate-field')
            expect(fields).to_have_count(1)
            expect(fields).to_contain_text('成绩单')
        print('PASS 客户简称优先、弹窗定位、证件下拉、工作量修改和补填',flush=True)
        assert not errors,errors
        context.close()
        return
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
    page.evaluate("window.vm.$.setupState.form.clientId=''")
    page.evaluate("window.xinshiDesktop={inspectSingleTranslationSource:async()=>({name:'申请材料.docx',bytes:new Uint8Array([1])})}")
    editor.get_by_role('button',name='提取文件名与工作量',exact=True).click()
    expect(second).to_contain_text('银行流水')
    expect(second).to_contain_text('需人工核实')
    # 用户输入简称后统计完成，随后选择同名客户补齐 ID，不能清掉刚识别的分类。
    page.evaluate("window.vm.$.setupState.form.clientId='c1'")
    expect(second).to_contain_text('银行流水')
    page.wait_for_function("()=>window.vm.$.setupState.form.clientContactVersion==='new'")
    contact.locator('input').fill('演示联系人')
    contact.locator('input').press('Tab')
    source_variant = editor.locator('.single-source-extraction .el-select:has([aria-label="银行流水版本"])')
    source_variant.click()
    expect(options).to_have_text(['柜台打印版','下载版'])
    options.get_by_text('下载版',exact=True).click()
    expect(variant).to_contain_text('下载版')
    editor.get_by_role('button',name='提取文件名与工作量',exact=True).click()
    expect(source_variant).to_contain_text('下载版')
    assert page.evaluate('window.vm.$.setupState.form.wordCountMatrix.company.documents') == 2
    recount = editor.get_by_role('button', name='重新提取工作量', exact=True)
    recount.click()
    expect(editor.locator('.single-source-extraction')).to_contain_text('已重新统计')
    expect(source_variant).to_contain_text('下载版')
    counted.update(status='needs_ocr', certificate=dict(category='获奖证书', review=False))
    editor.get_by_role('button',name='提取文件名与工作量',exact=True).click()
    expect(second).to_contain_text('获奖证书')
    expect(second).to_contain_text('需人工核实')
    assert page.evaluate('window.vm.$.setupState.form.wordCountMatrix.company.documents') == 2
    counted.update(status='counted', certificate=dict(category='银行流水', documents=2, review=True,
                                                       review_reasons=['银行流水共 2 页，按页计为 2 份']))
    recount.click()
    expect(second).to_contain_text('银行流水')
    source_variant.click()
    options.get_by_text('下载版',exact=True).click()
    expect(variant).to_contain_text('下载版')
    first.evaluate('el => el.scrollIntoView({block:"center"})')
    assert contact.bounding_box()['x'] < first.bounding_box()['x'] < second.bounding_box()['x']
    second.locator('.el-select').click()
    expect(options).to_have_text(TYPES)
    screenshot('translation-client-file-types.png')
    page.keyboard.press('Escape')
    editor.get_by_role('tab', name='新增母子订单', exact=True).click()
    expect(second).to_contain_text('银行流水')
    expect(variant).to_contain_text('下载版')
    editor.get_by_role('tab', name='项目文件', exact=True).click()
    expect(editor.get_by_placeholder('请输入一级类型', exact=True)).to_have_count(0)
    editor.get_by_role('tab', name='新增母订单', exact=True).click()
    save(('POST', '证件类', '银行流水'))
    assert stored['bank_variant']=='下载版'
    assert stored['certificate']['review_reasons'] == ['银行流水共 2 页，按页计为 2 份']
    reopen()
    expect(variant).to_contain_text('下载版')
    expect(second).to_contain_text('银行流水共 2 页')
    second.get_by_role('button', name='已核实', exact=True).click()
    expect(second).to_contain_text('保存项目后生成核实记录')
    variant.locator('.el-select').click()
    options.get_by_text('柜台打印版',exact=True).click()
    save(('PUT','证件类','银行流水'))
    assert stored['bank_variant']=='柜台打印版'
    assert stored['certificate']['review_confirmed'] and stored['certificate']['review_confirmation_id']
    assert stored['certificate']['review_reasons'] == ['银行流水共 2 页，按页计为 2 份']
    stored['certificate'] = None
    reopen()
    expect(variant).to_contain_text('柜台打印版')
    second.locator('.el-select').click()
    options.get_by_text('成绩单', exact=True).click()
    expect(variant).to_have_count(0)
    save(('PUT', '证件类', '成绩单'))
    assert stored['bank_variant'] is None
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
            verify(browser,check_folder=True)
            verify(browser)
