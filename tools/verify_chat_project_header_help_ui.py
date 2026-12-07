"""会话项目标题、翻译方向、经理与状态帮助截图；全部业务API使用演示数据。"""
import json
import re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import{createApp,h}from VUE;
import Heading from '/src/components/chat/TranslationChatHeading.vue';
import Managers from '/src/components/chat/ChatConversationManagers.vue';
import Status from '/src/components/chat/ChatProjectStatusAction.vue';
import Deadline from '/src/components/chat/ChatCustomerDeadline.vue';
import '/src/styles/theme.css';import '/src/styles/common.css';
localStorage.setItem('user_id','demo-header-user');localStorage.setItem('user_permissions','["projects:read","projects:write"]');
const section=(id,title,children)=>h('section',{id,style:'border:1px solid #dbe3ed;border-radius:10px;background:white;padding:24px;margin:20px 0'},[h('h3',{style:'margin:0 0 20px'},title),...children]);
createApp({render:()=>h('main',{style:'max-width:1080px;margin:24px auto;padding:0 20px'},[
 h('h2','会话项目操作 · 演示数据'),
 section('annotation','标注项目会话：项目经理与项目状态',[h('div',{style:'display:flex;flex-wrap:wrap;align-items:center;gap:14px'},[h('strong','AP-261207-001 · 演示标注项目'),h(Managers,{projectId:'linked',projectType:'discussion',active:true}),h(Status,{projectId:'linked',projectType:'discussion',active:true})])]),
 section('translation','笔译会话：翻译方向与交稿时间',[h(Heading,{projectId:'tp-1',orderNo:'TP-261207-001',active:true})]),
 section('linked','关联项目讨论群：项目资料随关联项目显示',[h(Deadline,{projectId:'tp-linked',projectType:'discussion',active:true})])
])}).mount('#app');</script>'''.replace('VUE',json.dumps(vue))

project=dict(id='ann-1',order_no='AP-261207-001',project_name='演示标注项目',client_manager_id='client-manager',client_manager_name='客户经理甲',
 project_status='in_progress',updated_at='2026-12-07T10:00:00+08:00',role_assignments=[dict(role_code='project_manager',assignee_id='pm-a',assignee_name='项目经理甲')])
directions='中文 → 英语；中文 → 德语；英语 → 日语'
writes=[]
def api(route):
    path=route.request.url.split('/api/',1)[1].split('?',1)[0]
    if path=='chat/conversations/discussion/linked/project-context':result=dict(project=dict(id='ann-1',type='annotation',order_no='AP-261207-001'))
    elif path.endswith('/deadline-context'):result=dict(applicable=True,order_no='TP-261207-001',project_name='演示多语种项目',language_pair=directions,deadline='2026-12-08T18:00:00+08:00')
    elif path=='projects/annotation/manager-options':result=[dict(id='pm-a',full_name='项目经理甲'),dict(id='pm-b',full_name='项目经理乙')]
    elif path=='projects/annotation/ann-1/managers':
        writes.append(route.request.post_data_json);result=project
    elif path=='projects/annotation/ann-1':result=project
    else:result=dict(items=[],total=0)
    route.fulfill(json=result)

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport=dict(width=1400,height=1050));page.set_default_timeout(15000);errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api)
    page.route(BASE+'/chat-project-header-help-check',lambda route:route.fulfill(body=html,content_type='text/html'))
    page.goto(BASE+'/chat-project-header-help-check')
    shots=Path('frontend/public/help/20261207');shots.mkdir(parents=True,exist_ok=True)
    expect(page.get_by_role('button',name='添加项目经理',exact=True)).to_be_enabled()
    expect(page.get_by_role('button',name='查看全部3个翻译方向',exact=True)).to_have_count(2)
    page.locator('#annotation').screenshot(path=str(shots/'chat-project-managers-status.png'))
    page.locator('#translation').screenshot(path=str(shots/'chat-translation-heading.png'))
    page.locator('#translation').get_by_role('button',name='查看全部3个翻译方向',exact=True).click()
    directions_window=page.locator('.chat-translation-directions-popover:visible')
    expect(directions_window).to_contain_text('中文 → 德语')
    expect(directions_window).to_contain_text('英语 → 日语')
    expect(directions_window).to_have_css('opacity','1')
    directions_window.screenshot(path=str(shots/'chat-all-translation-directions.png'))
    page.mouse.click(30,20)
    page.get_by_role('button',name='添加项目经理',exact=True).click()
    editor=page.get_by_role('dialog',name='编辑项目经理',exact=True)
    expect(editor).to_contain_text('各级订单独立管理')
    expect(editor.get_by_role('button',name='保存并同步',exact=True)).to_be_disabled()
    editor.locator('.el-dialog').screenshot(path=str(shots/'chat-add-project-manager.png'))
    editor.get_by_role('button',name='取消',exact=True).click()
    page.get_by_role('button',name='调整项目状态',exact=True).click()
    menu=page.locator('.project-status-dropdown-popper:visible')
    expect(menu).to_be_visible()
    menu.screenshot(path=str(shots/'chat-adjust-project-status.png'))
    page.keyboard.press('Escape')
    assert not writes,'帮助截图不得保存业务数据'
    assert not errors,errors
    browser.close()
print(json.dumps(dict(screenshots=5,linked_project_managers=True,multiple_directions=True,state_action=True,no_business_writes=True,page_errors=[])))
