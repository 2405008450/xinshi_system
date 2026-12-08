"""实际组件回归：全部业务接口拦截，不发送邮件、消息或写入业务库。"""
import json
import re
from urllib.parse import urlparse
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

BASE = 'http://127.0.0.1:3000'


def run():
    source = urlopen(BASE + '/src/views/project/ProjectWorkspace.vue', timeout=30).read().decode()
    def dependency(name):
        return json.dumps(re.search(r'from ["\']([^"\']*/' + name + r'\.js[^"\']*)', source).group(1))
    html = '''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;
import Projects from '/src/views/project/translation/ProjectDetails.vue';
import ChatHeading from '/src/components/chat/TranslationChatHeading.vue';
import Extras from '/src/views/project/translation/components/OrderInheritedExtras.vue';
import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
const app=createApp({setup(){const child=ref({serviceContent:'翻译+CAD排版'});return ()=>[h(ChatHeading,{projectId:'qa',orderNo:'TP-261208-001'}),h(Projects),h('div',{id:'child'},[h(AppForm,{model:child.value},()=>h(Extras,{model:child.value})),h('output',child.value.serviceContent)])]}});
app.component('AppForm',AppForm);app.component('DraggableFormDialog',Dialog);
app.use(createRouter({history:createWebHistory(),routes:[{path:location.pathname,component:{render:()=>null}}]}));app.mount('#app');</script>'''.replace('from VUE', 'from ' + dependency('vue')).replace('from ROUTER', 'from ' + dependency('vue-router'))
    row = dict(id='qa',order_no='TP-261208-001',project_name='验收.docx',source_file_name='验收.docx',
               service_content='翻译+CAD排版',project_status='confirmed',list_projection=True,
               sub_order_count=0,sub_order_status_counts=[],sub_orders=[],assigned_translators=[])
    def api(route):
        path = urlparse(route.request.url).path
        result = []
        if 'deadline-context' in path:
            result = dict(service_content='翻译；InDesign排版；盖章',project_name='验收',order_no=row['order_no'])
        elif path.endswith('/list-page') or path.endswith('/page'):
            result = dict(items=[row],total=1)
        elif path == '/api/projects/translation/qa':
            result = {**row,'list_projection':False}
        elif '/editor-drafts' in path:
            result = dict(payload=None,revision=0)
        route.fulfill(json=result)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge',headless=True)
        page = browser.new_page(viewport=dict(width=1440,height=900))
        errors = []
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.add_init_script("localStorage.setItem('user_id','service-content-qa');localStorage.setItem('user_roles','[\"admin\"]')")
        page.route(BASE+'/api/**',api)
        page.route(BASE+'/translation-service-content-check',lambda route:route.fulfill(content_type='text/html',body=html))
        page.goto(BASE+'/translation-service-content-check')
        page.wait_for_timeout(2000)
        assert not errors, errors
        expect(page.locator('.translation-chat-heading__service')).to_have_text('项目子类型：翻译、InDesign排版、盖章',timeout=30000)
        page.get_by_role('button',name='新增项目',exact=True).click()
        dialog = page.locator('.project-editor-dialog:visible')
        field = dialog.locator('[data-field-key="serviceContent"]')
        field.get_by_role('combobox').click()
        for old in ['翻译+InDesign排版','翻译+CorelDRAW排版','翻译+Illustrator排版','翻译+CAD排版','翻译+其他排版']:
            expect(page.get_by_role('option',name=old,exact=True)).to_have_count(0)
        for value in ['翻译','InDesign排版','盖章']:
            page.get_by_role('option',name=value,exact=True).click()
        page.keyboard.press('Escape')
        expect(field).to_contain_text('翻译')
        expect(field).to_contain_text('InDesign排版')
        expect(field).to_contain_text('盖章')
        expect(dialog.locator('.el-dialog__footer')).to_be_in_viewport()
        dialog.get_by_role('button',name='取消',exact=True).click()
        expect(dialog).to_have_count(0)
        # 此隔离页同时挂载三类组件，避免额外测试区域遮挡列表固定栏。
        page.get_by_role('button',name='编辑',exact=True).first.dispatch_event('click')
        expect(dialog).to_be_visible()
        expect(field).to_contain_text('翻译')
        expect(field).to_contain_text('CAD排版')
        expect(field).not_to_contain_text('翻译+CAD排版')
        expect(dialog.locator('.el-dialog__footer')).to_be_in_viewport()
        dialog.get_by_role('button',name='取消',exact=True).click()
        child = page.locator('#child')
        child.get_by_role('combobox').click()
        page.get_by_role('option',name='盖章',exact=True).click()
        page.keyboard.press('Escape')
        expect(child.locator('output')).to_have_text('翻译；CAD排版；盖章')
        page.set_viewport_size(dict(width=420,height=820))
        box = page.locator('.translation-chat-heading__service').bounding_box()
        assert box['x']+box['width'] <= 420, box
        assert not errors, errors
        browser.close()
    print('PASS: 新增多选、移除五项、编辑兼容、子订单共用多选、固定底栏及会话顶部项目子类型。')


if __name__ == '__main__':
    run()
