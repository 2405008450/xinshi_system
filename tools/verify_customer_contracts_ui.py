"""使用本地 Vite 及模拟接口，验证客户合同和四类项目通用输入区。"""
from urllib.parse import urlsplit, quote
from uuid import uuid4
import re
from playwright.sync_api import sync_playwright, expect
from verify_client_finance_tabs_ui import harness, ENTRY, LABELS, ALL


def run():
    html = harness().replace('createApp,h}', 'createApp,h,ref}').replace('    const props=', """
    import Fields from '/src/components/common/ProjectContractFields.vue'
    const Panel={setup(){
      const path=ref(''),files=ref([]),id=ref('demo'),project=ref('')
      return ()=>h('main',{},[
        h('button',{onClick(){id.value='other'}},'切换客户'),
        h('button',{onClick(){project.value='existing';path.value='旧合同';files.value=[]}},'编辑订单'),
        h(AppForm,{model:{}},()=>h(Fields,{clientId:id.value,projectId:project.value,module:new URLSearchParams(location.search).get('module'),
          path:path.value,files:files.value,'onUpdate:path':value=>path.value=value,'onUpdate:files':value=>files.value=value}))])
    }}
    const props=""").replace('props.history?', 'props.module?h(Panel):props.history?')
    client = dict(id='demo', client_name='演示公司',client_short_name='演示公司',client_code='CL-DEMO',
                  operator_name='演示用户',customer_type='企业客户',client_status='active',sub_clients=[],
                  contact_names=['演示联系人'],contact_people=[dict(name='演示联系人')],cohort_info=dict(project_modules=[]))
    contracts, errors = {}, []
    uploaded = []
    def mock(route):
        path = urlsplit(route.request.url).path
        data = []
        if path=='/api/clients/page':
            data=dict(items=[client],total=1)
        elif path=='/api/clients/demo':
            data=client
        elif path=='/api/editor-screenshots/contract-file':
            name=['框架协议.pdf','补充约定.docx'][len(uploaded)%2]
            ref='screenshot://'+str(uuid4())+'#'+'a'*64+'&name='+quote(name)
            uploaded.append(ref)
            data=dict(reference=ref)
        elif path.startswith('/api/customer-contracts/'):
            if path.endswith('/projects'):
                data=dict(total=1,items=[dict(id='one',order_no='TP-001',project_name='项目示例',path='单独路径',files=[])])
            else:
                if route.request.method=='PUT':
                    payload=route.request.post_data_json
                    contracts[path]=dict(payload,revision=payload['revision']+1)
                data=contracts.get(path,dict(path='',files=[],revision=0))
        elif '/draft' in path:
            return route.fulfill(body='null',content_type='application/json')
        route.fulfill(json=data)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        context=browser.new_context(viewport=dict(width=1450,height=950),reduced_motion='reduce')
        context.add_init_script("localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('user_id','demo')")
        context.route(ENTRY+'*',lambda r:r.fulfill(body=html,content_type='text/html'))
        context.route(re.compile(r'^https?://[^/]+/api/'),mock)
        page=context.new_page()
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.set_default_timeout(15000)
        page.goto(ENTRY)
        dialog=page.locator('.client-form-dialog:visible')
        panel=dialog.locator('.customer-contracts')
        edit=page.get_by_role('button',name='编辑',exact=True).first
        def open_contracts():
            edit.click()
            dialog.get_by_role('tab',name='财务信息',exact=True).click()
            dialog.get_by_role('tab',name='客户合同',exact=True).click()
            expect(panel.get_by_text('笔译通用合同',exact=True)).to_be_visible()
        open_contracts()
        picker=panel.locator('input[type=file]')
        path_box=panel.get_by_placeholder('请输入客户合同文件或文件夹路径')
        expect(panel.locator('.el-radio-button')).to_have_text(LABELS)
        expect(panel.get_by_text('TP-001',exact=True)).to_be_visible()
        for index,name in enumerate(LABELS):
            if index:panel.get_by_text(name,exact=True).click()
            expect(panel.get_by_text(name+'通用合同',exact=True)).to_be_visible()
            expect(path_box).to_be_enabled()
            path_box.fill(name+'示例合同')
            picker.set_input_files([dict(name=n,mimeType='application/pdf',buffer=b'%PDF-1.4') for n in ('one.pdf','two.pdf')])
            expect(panel.locator('.contract-files__name')).to_have_count(2)
            save=panel.get_by_role('button',name='保存合同')
            save.click()
            expect(save).to_be_disabled()
            key='/api/customer-contracts/demo/'+ALL[index]
            expect(page.get_by_text(name+'通用合同已保存',exact=True)).to_be_visible()
            assert contracts[key]['files']==uploaded[-2:] and contracts[key]['path']==name+'示例合同'
        dialog.get_by_role('button',name='关闭窗口',exact=True).click()
        expect(dialog).to_have_count(0)
        open_contracts()
        expect(path_box).to_have_value('笔译示例合同')
        expect(panel.locator('.contract-files__name')).to_have_text(['框架协议.pdf','补充约定.docx'])
        panel.screenshot(path='tmp/contract-panel.png',animations='disabled')
        panel.get_by_text('移除',exact=True).first.click()
        expect(panel.locator('.contract-files__name')).to_have_count(1)
        for button in ['取消', '关闭窗口']:
            dialog.get_by_role('button',name=button,exact=True).last.click()
            page.get_by_text('继续编辑',exact=True).click()
            expect(panel.locator('.contract-files__name')).to_have_count(1)
        panel.get_by_text('口译',exact=True).click()
        page.get_by_text('继续编辑',exact=True).click()
        expect(panel.locator('.contract-files__name')).to_have_count(1)
        panel.get_by_text('用作通用合同',exact=True).click()
        page.get_by_role('button',name='放弃修改',exact=True).click()
        expect(path_box).to_have_value('单独路径')
        page.set_viewport_size(dict(width=490,height=760))
        expect(panel.get_by_text('上传合同文件',exact=True)).to_be_visible()
        page.set_viewport_size(dict(width=1450,height=950))
        for module,label in zip(ALL,LABELS):
            page.goto(ENTRY+'?module='+module)
            box=page.get_by_placeholder('请输入客户合同文件或文件夹路径')
            expect(page.locator('.contract-files__name')).to_have_count(2)
            if module=='interpretation':
                expect(box).to_have_value('')
                page.get_by_text('带入客户合同路径',exact=True).click()
            expect(box).to_have_value(label+'示例合同')
            page.get_by_text('切换客户',exact=True).click()
            expect(box).to_have_value('')
            expect(page.locator('.contract-files__name')).to_have_count(0)
            page.get_by_text('编辑订单',exact=True).click()
            expect(box).to_have_value('旧合同')
        assert not errors,errors
        print('PASS contract editor, four modules, multi-file save and reload, dirty guard, project defaults, client switch, edits')
        browser.close()


if __name__=='__main__':
    run()
