"""真实口译设置组件回归；API 全部模拟，不写业务数据库。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import json
import re
from copy import deepcopy
from urllib.request import urlopen
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect
from interpretation_release_format import DEFAULT_ROWS, SAMPLE_VALUES, DEFAULT_NOTICE

BASE = 'http://localhost:3000'

def run():
    compiled = urlopen(BASE+'/src/views/project/interpretation/InterpretationSettingsDialog.vue').read().decode()
    vue = json.dumps(re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)', compiled).group(1))
    html = '''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
    import {createApp,h,ref} from VUE;
    import Notice from '/src/views/project/interpretation/DemandReleaseNoticeDialog.vue';
    import Dialog from '/src/components/common/DraggableFormDialog.vue';
    import api from '/src/api/index.js';
    import Settings from '/src/views/project/interpretation/InterpretationSettingsDialog.vue';
    createApp({setup(){const opened=ref(false),notice=ref(false),editor=ref(false);return()=>h('main',{},[h('button',{onClick:()=>opened.value=true},'打开设置'),h(Settings,{modelValue:opened.value,'onUpdate:modelValue':v=>opened.value=v,canWrite:true}),h('button',{onClick:()=>editor.value=true},'打开项目编辑验证'),h(Dialog,{modelValue:editor.value,title:'口译项目编辑验证',width:'600px',modal:false},()=>[h('button',{onClick:()=>notice.value=true},'测试生成发布需求'),h(Notice,{modelValue:notice.value,'onUpdate:modelValue':v=>notice.value=v,onConfirm:()=>api.post('/projects/interpretation-demand-release',{})})])])}}).mount('#app');</script>'''.replace('from VUE','from '+vue)
    state=dict(ready=True,revision=0,mention_user_ids=[],default_mention_user_ids=[],users=[],demand_release_ready=True,demand_release_lines=deepcopy(DEFAULT_ROWS),default_demand_release_lines=deepcopy(DEFAULT_ROWS),demand_release_sample_values=SAMPLE_VALUES,demand_release_notice=deepcopy(DEFAULT_NOTICE),default_demand_release_notice=deepcopy(DEFAULT_NOTICE))
    writes=[];errors=[];generations=[]
    image_path=Path('frontend/public/interpretation-demand-release-notice.png')
    screenshot_ref='screenshot://12345678-1234-1234-1234-123456789abc#'+'a'*64
    def api(route):
        path=urlparse(route.request.url).path
        if path=='/api/projects/interpretation-settings/demand-release-notice':
            result=state['demand_release_notice']
        elif path=='/api/projects/interpretation-demand-release':
            generations.append(True);result={'content':'测试发布需求'}
        elif path=='/api/editor-screenshots':
            result={'reference':screenshot_ref}
        elif path.startswith('/api/editor-screenshots/'):
            route.fulfill(content_type='image/png',body=image_path.read_bytes());return
        elif path=='/api/projects/interpretation-settings':
            if route.request.method=='PUT':
                data=route.request.post_data_json
                assert data['revision']==state['revision']
                state.update(data);state['revision']+=1;writes.append(data)
            result=state
        else:result={}
        route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        context=browser.new_context(viewport=dict(width=1440,height=1000),service_workers='block')
        context.route(re.compile(r'^http://localhost:3000/api/'),api)
        context.route(BASE+'/interpretation-release-format-check',lambda r:r.fulfill(content_type='text/html',body=html))
        page=context.new_page();page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(BASE+'/interpretation-release-format-check')
        page.get_by_role('button',name='打开设置',exact=True).click()
        dialog=page.locator('.interpretation-settings-dialog:visible')
        page.get_by_role('tab',name='需求发布格式').click()
        rows=dialog.locator('.release-format-line')
        expect(rows).to_have_count(len(DEFAULT_ROWS))
        for index,line in enumerate(DEFAULT_ROWS):
            expect(rows.nth(index).locator('textarea')).to_have_value(line['content'])
        expect(dialog.locator('.release-format-selection .el-checkbox')).to_have_count(len(DEFAULT_ROWS))
        preview=dialog.locator('.release-format-preview pre')
        expect(preview).to_contain_text('信实深圳翻译公司')
        # Prompt text and screenshot can be replaced independently from content rows.
        notice_settings=dialog.locator('.release-generation-notice-settings')
        expect(notice_settings).to_contain_text(DEFAULT_NOTICE['text'])
        notice_settings.locator('textarea').first.fill('请补充优先条件，没有则删除。')
        notice_settings.locator('input[type=file]').set_input_files(str(image_path))
        expect(notice_settings.locator('.screenshot-preview .el-image img')).to_be_visible()
        # Toggle title and blank lines.
        rows.nth(0).locator('.el-checkbox').click()
        expect(preview).not_to_contain_text('深圳中日商务陪同口译项目（信实深圳翻译公司）')
        rows.nth(1).get_by_role('spinbutton').fill('2')
        rows.nth(1).get_by_role('spinbutton').press('Tab')
        assert '需求人数：2人\n\n\n项目语言' in preview.inner_text()
        # Fixed text is fully editable, saved, and restored on reopen.
        last=rows.last
        last.locator('textarea').fill('自定义公司介绍，服务全球客户。')
        expect(preview).to_contain_text('自定义公司介绍，服务全球客户。')
        last.get_by_role('button',name=re.compile('上移')).click()
        expect(rows.nth(len(DEFAULT_ROWS)-2).locator('textarea')).to_have_value('自定义公司介绍，服务全球客户。')
        save=dialog.get_by_role('button',name='保存设置',exact=True)
        expect(save).to_be_in_viewport()
        # Only body scrolls; footer stays in view at top and bottom.
        dialog.locator('.el-dialog__body').evaluate('(el)=>el.scrollTop=0')
        expect(save).to_be_in_viewport()
        dialog.locator('.el-dialog__body').evaluate('(el)=>el.scrollTop=el.scrollHeight')
        expect(save).to_be_in_viewport()
        save.click();expect(dialog).not_to_be_visible();assert len(writes)==1
        page.get_by_role('button',name='打开设置',exact=True).click()
        expect(rows.nth(len(DEFAULT_ROWS)-2).locator('textarea')).to_have_value('自定义公司介绍，服务全球客户。')
        expect(rows.nth(0).get_by_role('checkbox')).not_to_be_checked()
        expect(notice_settings.locator('textarea').first).to_have_value('请补充优先条件，没有则删除。')
        assert state['demand_release_notice']['image']==screenshot_ref
        # Drag title, clamp to viewport, close and reset.
        page.wait_for_function("()=>!document.querySelector('[class*=dialog-fade-enter-]')")
        before=dialog.bounding_box();header=dialog.locator('.el-dialog__header').bounding_box()
        x,y=header['x']+260,header['y']+20
        page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+45,y+25,steps=8);page.mouse.up()
        after=dialog.bounding_box();assert abs(after['x']-before['x'])+abs(after['y']-before['y'])>15
        page.mouse.move(x+45,y+25);page.mouse.down();page.mouse.move(-1500,-1500,steps=8);page.mouse.up()
        bounded=dialog.bounding_box();assert bounded['x']>=-1 and bounded['y']>=-1
        dialog.get_by_role('button',name='关闭窗口',exact=True).click();expect(dialog).not_to_be_visible()
        page.get_by_role('button',name='打开设置',exact=True).click()
        page.wait_for_function("()=>!document.querySelector('[class*=dialog-fade-enter-]')")
        reset=dialog.bounding_box();assert abs(reset['x']-before['x'])<3 and abs(reset['y']-before['y'])<3
        dialog.get_by_role('button',name='恢复默认格式').click()
        expect(rows.nth(0).get_by_role('checkbox')).to_be_checked()
        expect(preview).to_contain_text('深耕口译领域十余载')
        dialog.get_by_role('button',name='新增内容行').click()
        expect(rows).to_have_count(len(DEFAULT_ROWS)+1)
        rows.last.locator('textarea').fill('额外联系：{项目地点}')
        expect(preview).to_contain_text('额外联系：深圳市')
        rows.last.get_by_role('button',name='移除',exact=True).click()
        expect(rows).to_have_count(len(DEFAULT_ROWS))
        page.screenshot(path='scratch/interpretation-release-format-desktop.png')
        page.set_viewport_size(dict(width=600,height=800))
        expect(save).to_be_in_viewport()
        rect=dialog.bounding_box();assert rect['x']>=-1 and rect['width']<=569
        page.screenshot(path='scratch/interpretation-release-format-mobile.png')
        dialog.get_by_role('button',name='关闭',exact=True).click()
        page.set_viewport_size(dict(width=1440,height=1000))
        page.get_by_role('button',name='打开项目编辑验证',exact=True).click()
        page.get_by_role('button',name='测试生成发布需求',exact=True).click()
        notice_dialog=page.locator('.demand-release-notice-dialog:visible')
        expect(notice_dialog).to_contain_text('请补充优先条件，没有则删除。')
        expect(notice_dialog.locator('.screenshot-preview .el-image img')).to_be_visible()
        assert not generations
        page.wait_for_function("()=>!document.querySelector('[class*=dialog-fade-enter-]')")
        notice_before=notice_dialog.bounding_box();notice_header=notice_dialog.locator('.el-dialog__header').bounding_box()
        nx,ny=notice_header['x']+280,notice_header['y']+20
        page.mouse.move(nx,ny);page.mouse.down();page.mouse.move(nx+40,ny+25,steps=8);page.mouse.up()
        moved=notice_dialog.bounding_box();assert abs(moved['x']-notice_before['x'])+abs(moved['y']-notice_before['y'])>15
        page.mouse.move(nx+40,ny+25);page.mouse.down();page.mouse.move(-1500,-1500,steps=8);page.mouse.up()
        bounded=notice_dialog.bounding_box();assert bounded['x']>=-1 and bounded['y']>=-1
        notice_dialog.get_by_role('button',name='取消',exact=True).click()
        expect(notice_dialog).not_to_be_visible();assert not generations
        page.get_by_role('button',name='测试生成发布需求',exact=True).click()
        expect(notice_dialog).to_contain_text('请补充优先条件，没有则删除。')
        page.wait_for_function("()=>!document.querySelector('[class*=dialog-fade-enter-]')")
        reset=notice_dialog.bounding_box();assert abs(reset['x']-notice_before['x'])<3 and abs(reset['y']-notice_before['y'])<3
        page.screenshot(path='scratch/interpretation-release-before-generate.png')
        page.set_viewport_size(dict(width=600,height=800))
        expect(notice_dialog.get_by_role('button',name='已阅读，生成需求发布',exact=True)).to_be_in_viewport()
        page.screenshot(path='scratch/interpretation-release-before-generate-mobile.png')
        notice_dialog.get_by_role('button',name='已阅读，生成需求发布',exact=True).click()
        page.wait_for_function("()=>!document.querySelector('.demand-release-notice-dialog') || document.querySelector('.demand-release-notice-dialog').offsetParent===null")
        page.wait_for_timeout(200)
        assert len(generations)==1
        assert not errors,errors
        browser.close()
    print('PASS: format edit/save, notice text/screenshot replace/save, cancel/confirm, nested dialogs, both dialog drag/bounds/reset, fixed footer, mobile')

if __name__=='__main__':run()
