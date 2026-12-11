"""项目进度关闭确认层级、取消、放弃及连续关闭回归；只使用模拟接口。"""
import json,re,sys
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
source=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=20).read().decode()
dep=lambda name:re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import {createRouter,createMemoryHistory} from ROUTER;
import Project from '/src/views/project/AnnotationProjects.vue';
const visible=ref(true);window.openProgress=()=>visible.value=true;
createApp({render:()=>h('main',[h('button',{id:'background'},'背景操作'),visible.value?h(Project,{embedded:true,progressOnly:true,progressProjectId:'demo-project',onProgressClosed:()=>visible.value=false}):null])}).use(createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{render:()=>null}}]})).mount('#app');
</script>'''.replace('from VUE','from '+json.dumps(dep('vue'))).replace('from ROUTER','from '+json.dumps(dep('vue-router')))

def api(route):
    path=urlparse(route.request.url).path
    if path=='/api/projects/annotation/demo-project':
        data=dict(id='demo-project',order_no='AP-261211-001',project_name='演示项目',project_status='trial_preparation',is_deleted=False,language_pairs=[],prices=[],assignments=[],materials=[])
    elif path=='/api/editor-drafts':data=dict(payload=None,revision=0)
    elif path.endswith('/access'):data=dict(can_read=True,can_write=True,summary_ready=True)
    elif path.endswith('/page'):data=dict(items=[],total=0)
    else:data=[]
    route.fulfill(json=data)

with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1500,'height':1000});page.set_default_timeout(18000)
    page.add_init_script("localStorage.setItem('user_id','overlay-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']));")
    errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
    page.route(BASE+'/api/**',api)
    page.route(BASE+'/progress-close-check',lambda r:r.fulfill(content_type='text/html',body=html))
    page.goto(BASE+'/progress-close-check')
    dialog=page.locator('.annotation-progress-dialog:visible')
    expect(dialog).to_be_visible()
    expect(page.locator('.dialog-fade-enter-active')).to_have_count(0)
    initial=dialog.bounding_box()
    grip=dialog.locator('.app-window-drag-strip').bounding_box()
    page.mouse.move(grip['x']+25,grip['y']+10);page.mouse.down()
    page.mouse.move(grip['x']+85,grip['y']+40,steps=4);page.mouse.up()
    moved=dialog.bounding_box()
    assert moved['x']>initial['x']+40 and moved['y']>initial['y']+20,(initial,moved)
    grip=dialog.locator('.app-window-drag-strip').bounding_box()
    page.mouse.move(grip['x']+25,grip['y']+10);page.mouse.down()
    page.mouse.move(-1000,-1000,steps=4);page.mouse.up()
    assert dialog.bounding_box()['x']>=0 and dialog.bounding_box()['y']>=0
    note=dialog.get_by_role('textbox',name='进度/说明',exact=True)
    expect(note).to_be_enabled();note.fill('尚未保存的演示进度')
    dialog.get_by_role('button',name='关闭窗口',exact=True).click()
    confirm=page.locator('.el-message-box:visible');expect(confirm).to_contain_text('未保存的进度')
    z=page.evaluate('''()=>{const overlay=el=>el.closest('.el-overlay');return [Number(getComputedStyle(overlay(document.querySelector('.annotation-progress-dialog'))).zIndex),Number(getComputedStyle(overlay(document.querySelector('.el-message-box'))).zIndex)]}''')
    if '--expect-behind' in sys.argv:
        assert z[1]<z[0],z
        print('REPRODUCED: close confirmation behind project dialog',z)
        browser.close();sys.exit(0)
    assert z[1]>z[0],z
    # 模拟连续触发同一个关闭控件，不能叠加多个确认框。
    page.evaluate("()=>{const button=document.querySelector('.annotation-progress-dialog .app-window-controls button:last-child');for(let i=0;i<4;i++)button.click()}")
    expect(page.locator('.el-message-box:visible')).to_have_count(1)
    confirm.get_by_role('button',name='继续填写',exact=True).click()
    expect(note).to_have_value('尚未保存的演示进度')
    expect(page.locator('.el-overlay-message-box:visible')).to_have_count(0)
    dialog.get_by_role('button',name='关闭窗口',exact=True).click()
    page.locator('.el-message-box:visible').get_by_role('button',name='放弃并关闭',exact=True).click()
    expect(dialog).to_have_count(0)
    expect(page.locator('.el-overlay:visible')).to_have_count(0)
    page.locator('#background').click()
    for _ in range(3):
        page.evaluate('window.openProgress()')
        expect(dialog).to_be_visible()
        expect(page.locator('.dialog-fade-enter-active')).to_have_count(0)
        reopened=dialog.bounding_box()
        assert abs(reopened['x']-initial['x'])<2 and abs(reopened['y']-initial['y'])<2,(initial,reopened)
        dialog.get_by_role('button',name='关闭窗口',exact=True).click()
        expect(dialog).to_have_count(0)
        expect(page.locator('.el-overlay:visible')).to_have_count(0)
    assert not errors,errors
    browser.close()
    print('PASS: foreground confirmation, cancel keeps draft, discard closes, repeated close leaves no mask')
