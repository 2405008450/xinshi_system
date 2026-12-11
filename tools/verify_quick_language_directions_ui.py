"""快捷方向录入回归；全部业务接口模拟，不修改共用目录或项目数据。"""
import json
import re
from urllib.parse import urlparse
from urllib.request import urlopen
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

BASE = 'http://localhost:3000'
SHOTS=Path(__file__).resolve().parents[1]/'frontend/public/help/20261212'


def run():
    source = urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    def dep(name):
        return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1))
    html = '''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;
import Select from '/src/components/LanguagePairSelect.vue';import Projects from '/src/views/project/translation/ProjectDetails.vue';
import Batch from '/src/views/project/translation/components/SubOrderBatchCreateDialog.vue';import Consultations from '/src/views/client/Consultations.vue';
import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
const app=createApp({setup(){const value=ref(''),reset=ref(0);return ()=>location.pathname.endsWith('/consultation')?h(Consultations):location.pathname.includes('/batch/')?h(Batch,{modelValue:true,initialMode:location.pathname.split('/').pop(),project:{orderNo:'TP-261211-001'}}):location.pathname.endsWith('/project')?h(Projects):h('main',{style:'max-width:900px;padding:16px'},[h(Select,{modelValue:value.value,'onUpdate:modelValue':v=>value.value=v,allowQuickInput:true,single:location.pathname.endsWith('/single'),hintResetKey:reset.value}),h('output',value.value),h('button',{id:'reset',onClick:()=>{reset.value++;value.value=''}},'reset')])}});
app.component('AppForm',AppForm);app.component('DraggableFormDialog',Dialog);app.use(createRouter({history:createWebHistory(),routes:[{path:location.pathname,component:{render:()=>null}}]}));app.mount('#app');</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    languages=[dict(id=str(i),code=code,label=label,aliases=aliases) for i,(code,label,aliases) in enumerate([
        ('zh-CN','中文（简体）',['中文']),('en-US','英语（美国）',['English']),('de-DE','德语',[]),('fr-FR','法语',[]),('pt-PT','葡萄牙语',[])])]
    row=dict(id='quick-qa',order_no='TP-261211-001',project_name='测试项目',source_file_name='测试.docx',project_status='confirmed',list_projection=True,sub_order_count=0,sub_order_status_counts=[],sub_orders=[],assigned_translators=[])
    writes=[]; deletes=[]
    def api(route):
        path=urlparse(route.request.url).path
        result=[]
        if path.startswith('/api/projects/languages/') and route.request.method=='DELETE':
            deletes.append(path.rsplit('/',1)[-1])
            if deletes==['4']:
                route.fulfill(status=409,json=dict(detail='测试删除失败'));return
            languages[:]=[language for language in languages if language['id']!=deletes[-1]]
            route.fulfill(status=204);return
        if path=='/api/projects/languages':
            if route.request.method=='POST':
                writes.append(route.request.post_data_json)
                result=dict(id='new-qa',label=route.request.post_data_json['label'],is_custom=True)
                languages.append(result)
            else:result=languages
        elif path.endswith('/list-page') or path.endswith('/page'):result=dict(items=[row],total=1)
        elif path=='/api/projects/translation/quick-qa':result={**row,'list_projection':False}
        elif '/editor-drafts' in path:result=dict(payload=None,revision=0)
        route.fulfill(json=result)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport=dict(width=1440,height=960));page.set_default_timeout(15000)
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.add_init_script("localStorage.setItem('user_id','quick-directions-qa');localStorage.setItem('user_roles','[\"admin\"]')")
        page.route(BASE+'/api/**',api)
        page.route(BASE+'/quick-directions-check/**',lambda route:route.fulfill(content_type='text/html',body=html))
        page.goto(BASE+'/quick-directions-check/component')
        page.wait_for_timeout(2500)
        assert not errors,errors
        assert page.locator('button').count(),page.locator('body').inner_text()
        page.get_by_role('button',name='多方向快捷输入',exact=True).click()
        popup=page.locator('.quick-language-directions-popper:visible')
        expect(popup.locator('.app-screenshot-tools')).to_have_count(0)
        expect(popup.locator('input[type=file]')).to_have_count(0)
        popup.get_by_text('使用说明',exact=True).click()
        expect(popup).to_contain_text('系统自动去除表格、字体、颜色等格式')
        SHOTS.mkdir(parents=True,exist_ok=True)
        popup.screenshot(path=str(SHOTS/'translation-quick-direction-instructions.png'))
        popup.get_by_text('使用说明',exact=True).click()
        popup.get_by_role('combobox').click()
        for label in ['中文（简体）','德语']:
            page.get_by_role('option',name=label,exact=True).click()
        popup.get_by_role('combobox').press('Escape')
        textarea=popup.get_by_role('textbox')
        textarea.evaluate(r'''node=>{const data=new DataTransfer();data.setData('text/plain','法语\t葡萄牙\r\n法语\t测试外语');data.setData('text/html','<table><tr><td>法语</td></tr></table>');node.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData:data}))}''')
        expect(textarea).to_have_value('法语\n葡萄牙\n法语\n测试外语')
        popup.get_by_role('button',name='去除格式',exact=True).click()
        popup.get_by_role('button',name='解析并匹配',exact=True).click()
        expect(popup.locator('.quick-language-directions__result')).to_have_count(3)
        popup.screenshot(path=str(SHOTS/'translation-quick-direction-candidates.png'))
        expect(page.locator('output')).to_be_empty();assert writes==[]
        popup.get_by_role('button',name='确认添加：中文（简体）→法语',exact=True).click()
        expect(page.locator('output')).to_have_text('中文（简体）→法语')
        expect(popup.get_by_role('button',name='已添加：中文（简体）→法语',exact=True)).to_be_disabled()
        popup.get_by_role('button',name='确认添加：德语→葡萄牙语',exact=True).click()
        expect(page.locator('output')).to_have_text('中文（简体）→法语；德语→葡萄牙语')
        assert writes==[]
        popup.get_by_role('button',name='直接添加：中文（简体）→测试外语',exact=True).click()
        expect(page.locator('output')).to_have_text('中文（简体）→法语；德语→葡萄牙语；中文（简体）→测试外语')
        assert writes==[dict(label='测试外语')]
        # 取消不请求；失败保留原目录与表单；重试成功再移除。
        popup.get_by_role('button',name='删除添加：葡萄牙语',exact=True).click()
        popup.screenshot(path=str(SHOTS/'translation-quick-direction-delete.png'))
        popup.get_by_role('button',name='取消删除',exact=True).click()
        assert deletes==[]
        popup.get_by_role('button',name='删除添加：葡萄牙语',exact=True).click()
        popup.get_by_role('button',name='确认删除',exact=True).click()
        expect(popup).to_contain_text('测试删除失败')
        expect(page.locator('output')).to_contain_text('德语→葡萄牙语')
        popup.get_by_role('button',name='确认删除',exact=True).click()
        expect(page.locator('output')).to_have_text('中文（简体）→法语；中文（简体）→测试外语')
        expect(popup.get_by_role('button',name='已删除：德语→葡萄牙语',exact=True)).to_be_disabled()
        popup.get_by_role('button',name='删除添加：测试外语',exact=True).click()
        popup.get_by_role('button',name='确认删除',exact=True).click()
        expect(page.locator('output')).to_have_text('中文（简体）→法语')
        # 没有选进表单的目录语种也有删除入口。
        assert deletes==['4','4','new-qa']
        textarea.fill('')
        textarea.evaluate(r'''node=>{const data=new DataTransfer();data.setData('text/html','<html><style>td{color:red}</style><table><tr><td style="font-weight:bold">法语</td><td><span style="color:red">德语</span></td></tr></table></html>');node.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData:data}))}''')
        expect(textarea).to_have_value('法语\n德语')
        assert writes==[dict(label='测试外语')]
        textarea.fill('<table><tr><td>法语</td><td>德语</td></tr></table>')
        popup.get_by_role('button',name='去除格式',exact=True).click()
        expect(textarea).to_have_value('法语\n德语')
        page.set_viewport_size(dict(width=420,height=820))
        box=popup.bounding_box();assert box['x']>=0 and box['x']+box['width']<=421,box
        popup.get_by_role('button',name='关闭',exact=True).click()
        page.locator('#reset').click()
        page.get_by_role('button',name='多方向快捷输入',exact=True).click()
        expect(textarea).to_be_empty()
        popup.get_by_role('button',name='关闭',exact=True).click()
        page.set_viewport_size(dict(width=1440,height=960))
        page.goto(BASE+'/quick-directions-check/single')
        page.get_by_role('button',name='多方向快捷输入',exact=True).click()
        expect(popup).to_contain_text('此字段只保留一个翻译方向')
        popup.get_by_role('combobox').click()
        page.get_by_role('option',name='中文（简体）',exact=True).click()
        popup.get_by_role('combobox').press('Escape')
        textarea.fill('法语\n英语（美国）')
        popup.get_by_role('button',name='解析并匹配',exact=True).click()
        popup.get_by_role('button',name='确认添加：中文（简体）→法语',exact=True).click()
        expect(page.locator('output')).to_have_text('中文（简体）→法语')
        popup.get_by_role('button',name='确认添加：中文（简体）→英语（美国）',exact=True).click()
        expect(page.locator('output')).to_have_text('中文（简体）→英语（美国）')
        page.goto(BASE+'/quick-directions-check/project')
        page.get_by_role('button',name='新增项目',exact=True).click()
        dialog=page.locator('.project-editor-dialog:visible')
        expect(dialog.get_by_role('button',name='多方向快捷输入',exact=True)).to_be_visible()
        assert 'is-maximized' not in dialog.get_attribute('class')
        assert dialog.bounding_box()['width']<=1161
        page.screenshot(path=str(SHOTS/'translation-create-normal-window.png'))
        dialog.get_by_role('button',name='最大化窗口',exact=True).click()
        expect(dialog).to_have_class(re.compile('is-maximized'))
        dialog.get_by_role('button',name='取消',exact=True).click();expect(dialog).to_have_count(0)
        page.get_by_role('button',name='新增项目',exact=True).click()
        expect(dialog).to_be_visible()
        assert 'is-maximized' not in dialog.get_attribute('class')
        dialog.get_by_role('button',name='取消',exact=True).click();expect(dialog).to_have_count(0)
        page.get_by_role('button',name='编辑',exact=True).first.dispatch_event('click')
        expect(dialog).to_be_visible()
        expect(dialog.get_by_role('button',name='多方向快捷输入',exact=True)).to_be_visible()
        dialog.get_by_role('tab',name='补充子订单',exact=True).click()
        dialog.get_by_role('button',name='小量新增',exact=True).click()
        child_dialog=page.locator('.suborder-editor-dialog:visible')
        expect(child_dialog.get_by_role('button',name='多方向快捷输入',exact=True)).to_be_visible()
        child_dialog.get_by_role('button',name='取消',exact=True).click()
        for mode in ['quantity','filenames']:
            page.goto(BASE+'/quick-directions-check/batch/'+mode)
            batch=page.locator('.suborder-batch-create-dialog:visible')
            expect(batch.get_by_role('button',name='多方向快捷输入',exact=True)).to_be_visible()
        page.goto(BASE+'/quick-directions-check/consultation')
        page.get_by_role('button',name='新增咨询',exact=True).click()
        consultation=page.locator('.el-dialog:visible').filter(has=page.locator('.consultation-form-section')).first
        type_field=consultation.locator('.el-form-item').filter(has=page.locator('label',has_text='咨询类型')).first
        type_field.get_by_role('combobox').click()
        page.get_by_role('option',name='笔译项目',exact=True).click()
        expect(consultation.get_by_role('button',name='多方向快捷输入',exact=True)).to_be_visible()
        assert not errors,errors
        browser.close()
    print('PASS: 纯文本、去格式、逐项匹配、目录删除确认/失败重试、单方向限制、新增编辑入口与正常窗口宽度。')


if __name__=='__main__':run()
