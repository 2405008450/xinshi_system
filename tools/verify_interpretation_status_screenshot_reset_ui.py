"""口译状态截图隔离回归；启用真实自动草稿插件，全部业务 API 模拟。"""
import json
import os
import re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

BASE=os.environ.get('XINSHI_UI_TEST_BASE','http://localhost:3000')

def run():
    source=urlopen(BASE+'/src/main.js').read().decode()
    vue=json.dumps(re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1))
    html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
    import {createApp,h,ref} from VUE;
    import Reason from '/src/components/common/PartialCancellationReasonDialog.vue';
    import Progress from '/src/components/interpretation/InterpretationProgressDialog.vue';
    import {installAutoDrafts} from '/src/utils/autoDrafts.js';
    localStorage.setItem('user_id','status-reset-test');localStorage.setItem('token','mock-token');
    const app=createApp({setup(){const progress=ref(),reason=ref();return()=>h('main',{},[h('button',{onClick:()=>progress.value.open('first')},'打开项目一'),h('button',{onClick:()=>progress.value.open('second')},'打开项目二'),h(Progress,{ref:progress}),h('button',{onClick:()=>reason.value.open('',{status:'cancelled'})},'打开取消原因'),h(Reason,{ref:reason,'data-auto-draft':'off'})])}});
    installAutoDrafts(app);app.mount('#app');</script>'''.replace('from VUE','from '+vue)
    reference='screenshot://12345678-1234-1234-1234-123456789abc#'+'a'*64
    png=Path('frontend/public/interpretation-demand-release-notice.png').read_bytes()
    writes=[];held=[];hold_upload=[False];errors=[]
    def api(route):
        path=urlparse(route.request.url).path
        if path=='/api/editor-screenshots':
            if hold_upload[0]:held.append(route);return
            result={'reference':reference}
        elif path.startswith('/api/editor-screenshots/'):
            route.fulfill(content_type='image/png',body=png);return
        elif path.endswith('/progress-context'):
            result={'users':[],'statuses':[{'value':'initial_follow_up','label':'初步跟进'},{'value':'project_in_progress','label':'项目进行中'}]}
        elif path.endswith('/progress-records'):
            if route.request.method=='POST':writes.append(route.request.post_data_json);result={}
            else:result=[]
        elif re.fullmatch(r'/api/projects/interpretation/(first|second)',path):
            result={'id':path.split('/')[-1],'project_status':'initial_follow_up','updated_at':'2026-12-04T09:00:00+08:00','project_name':'截图隔离测试','order_no':'IP-TEST','interpreter_assignments':[]}
        else:result={'payload':None}
        route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        context=browser.new_context(viewport={'width':1360,'height':950},service_workers='block')
        context.route(re.compile('^'+re.escape(BASE)+'/api/'),api)
        context.route(BASE+'/interpretation-status-reset-test',lambda r:r.fulfill(content_type='text/html',body=html))
        page=context.new_page();page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(BASE+'/interpretation-status-reset-test')
        dialog=page.locator('.interpretation-three-progress:visible')
        field=dialog.locator('textarea').first
        def open_project(name='打开项目一'):
            page.get_by_role('button',name=name,exact=True).click()
            expect(dialog.locator('.el-loading-mask:visible')).to_have_count(0)
            expect(field).to_have_value('')
            expect(dialog.locator('form .screenshot-preview')).to_have_count(0)
        def attach():
            dialog.locator('input[type=file][accept=\"image/*\"]').set_input_files('frontend/public/interpretation-demand-release-notice.png')
        # Closing an unsaved status change must not restore its screenshot on reopen.
        open_project();field.fill('上一次的状态截图');attach()
        expect(dialog.locator('form .screenshot-preview')).to_have_count(1)
        dialog.get_by_role('button',name='取消',exact=True).click();expect(dialog).not_to_be_visible()
        open_project()
        # A submitted screenshot is retained in the saved payload, but not the next entry.
        field.fill('本次确认状态');attach()
        expect(dialog.locator('form .screenshot-preview')).to_have_count(1)
        dialog.get_by_role('button',name='保存并发送到会话',exact=True).click()
        expect(dialog).not_to_be_visible()
        assert len(writes)==1 and reference in writes[0]['change_note']
        open_project('打开项目二')
        # A previous asynchronous upload must never attach to the next project.
        hold_upload[0]=True;field.fill('正在上传的旧状态');attach()
        page.wait_for_function("()=>document.querySelector('.interpretation-three-progress [data-screenshot-uploading=true]')!==null")
        dialog.get_by_role('button',name='取消',exact=True).click();expect(dialog).not_to_be_visible()
        page.get_by_role('button',name='打开项目一',exact=True).click()
        expect(field).to_have_value('')
        expect(dialog.locator('form .screenshot-preview')).to_have_count(0)
        assert len(held)==1
        held.pop().fulfill(content_type='application/json',body=json.dumps({'reference':reference}))
        expect(dialog.locator('.el-loading-mask:visible')).to_have_count(0)
        expect(field).to_have_value('')
        expect(dialog.locator('form .screenshot-preview')).to_have_count(0)
        output=Path('frontend/public/help/20261204');output.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(output/'interpretation-status-fresh-entry.png'))
        dialog.get_by_role('button',name='取消',exact=True).click();expect(dialog).not_to_be_visible()
        hold_upload[0]=False
        page.get_by_role('button',name='打开取消原因',exact=True).click()
        reason=page.locator('.partial-cancellation-dialog:visible')
        expect(reason.locator('textarea').last).to_have_value('')
        reason.locator('input[type=file][accept="image/*"]').set_input_files('frontend/public/interpretation-demand-release-notice.png')
        expect(reason.locator('.screenshot-preview')).to_have_count(1)
        reason.get_by_role('button',name='取消',exact=True).click();expect(reason).not_to_be_visible()
        page.get_by_role('button',name='打开取消原因',exact=True).click()
        expect(reason.locator('textarea').last).to_have_value('')
        expect(reason.locator('.screenshot-preview')).to_have_count(0)
        page.screenshot(path=str(output/'interpretation-cancellation-fresh-entry.png'))
        assert not errors,errors
        browser.close()
    print('PASS: unsaved close/reopen, saved payload retains screenshot, next entry/project empty, late upload isolated; real auto-draft plugin enabled')

if __name__=='__main__':run()
