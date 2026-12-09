"""今天系统相关聊天的帮助界面截图，所有业务请求模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
vr=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/router/index.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>html,body,#app{height:100%;margin:0}</style><div id="app"></div><script type="module">import{createApp,h,ref}from VUE;import{createRouter,createMemoryHistory}from VR;import Actions from '/src/components/common/ClientFollowUpActions.vue';import Followups from '/src/components/common/ClientFollowUps.vue';import Recent from '/src/components/chat/ChatRecentGroups.vue';import Workspace from '/src/components/chat/ChatWorkspace.vue';import{sessionCategories}from '/src/composables/useChatSessionCategories.js';import '/src/styles/theme.css';import '/src/styles/common.css';
localStorage.setItem('user_id','audit-user');localStorage.setItem('user_permissions',JSON.stringify(['clients:read','clients:write','projects:read']));localStorage.setItem('user_name','演示人员');localStorage.setItem('xinshi.chatSessionPanel.audit-user','middle');
Object.assign(sessionCategories,{loaded:true,ready:true,hierarchyReady:true,items:[{id:'group',name:'演示项目分组',builtin:false,parentKey:null}]});
const page=ref('actions');window.showAuditView=value=>page.value=value;
const sessions=[{key:'discussion:a',projectId:'a',projectType:'discussion',kind:'discussion',title:'未读提及的项目',subtitle:'讨论',mentionUnread:1,mentionAllUnread:0,lastMessage:{preview:'请查看测试内容',mentionsMe:true,senderName:'演示同事'}},{key:'discussion:b',projectId:'b',projectType:'discussion',kind:'discussion',title:'已读提及的项目',subtitle:'讨论',mentionUnread:0,lastMessage:{preview:'这条提及已经阅读',mentionsMe:true,senderName:'演示同事'}}];
createApp({render:()=>h('div',{style:'height:100%;padding:20px;box-sizing:border-box'},page.value==='actions'?[h('h2','客户跟进'),h(Actions,{canWrite:true})]:page.value==='profile'?[h('h2','客户编辑 · 客户跟进'),h(Followups,{clientId:'client',canWrite:true})]:page.value==='recent'?h('div',{style:'max-width:650px'},[h(Recent,{sessions})]):h(Workspace,{active:true,maximized:true,narrow:false,mobile:false,sessions,searchSessions:sessions,title:'消息',projectId:'',projectType:'',activeKey:''}))}).use(createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('VR',json.dumps(vr))
stamp='2026-12-09T16:00:00+08:00'
staff=[dict(id='audit-user',name='演示人员',department='客户部'),dict(id='staff2',name='演示同事',department='销售部')]
item=dict(id='item',client_id='client',client_code='KH-261209-001',client_short_name='演示客户',client_name='演示客户有限公司',customer_description='有新项目需求，已预约沟通',content='已发送方案，等待客户确认',followed_by='演示人员',followed_on='2026-12-09',planned_contact_id='staff2',planned_contact_name='演示同事',revision=1,source='action',action_date='2026-12-09',responsible_name='演示人员')
action=dict(id='action',action_date='2026-12-09',responsible_id='audit-user',responsible_name='演示人员',created_by_name='演示人员',created_at=stamp,client_count=1,revision=1,items=[item])
errors=[]
def api(route):
    path=route.request.url.split('/api/',1)[1].split('?',1)[0]
    if path=='clients/follow-up-actions':data=dict(items=[action],total=1,staff_options=staff,defaults=dict(responsible_id='audit-user'))
    elif path=='clients/follow-up-actions/action':data=action
    elif path=='clients/client/follow-ups':data=dict(items=[item],total=1,defaults=dict(followed_by='演示人员'))
    elif path.endswith('personal-folders'):data=dict(nodes=[],revision=0)
    elif path.endswith('session-categories'):data=dict(ready=True,hierarchy_ready=True,items=[dict(id='group',name='演示项目分组',parent_key=None,builtin=False)],can_manage=False)
    else:data=dict(items=[],total=0,people=[],departments=[],nodes=[],revision=0)
    route.fulfill(json=data)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=1700,height=1000));page.on('pageerror',lambda e:errors.append(str(e)));page.set_default_timeout(15000)
    page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/dec09-help-check',lambda r:r.fulfill(body=html,content_type='text/html'));page.goto(BASE+'/dec09-help-check')
    out=Path('frontend/public/help/20261209');out.mkdir(parents=True,exist_ok=True)
    page.get_by_role('button',name='查看行动',exact=True).click();dialog=page.get_by_role('dialog',name='跟进行动 · 2026年12月09日',exact=True);expect(dialog.get_by_role('textbox',name='演示客户客户情况说明')).to_have_value(item['customer_description']);dialog.screenshot(path=str(out/'client-followup-action.png'))
    page.evaluate("window.showAuditView('profile')");expect(page.get_by_text('已发送方案，等待客户确认',exact=True)).to_be_visible();page.screenshot(path=str(out/'client-followup-profile-link.png'))
    page.evaluate("window.showAuditView('recent')");expect(page.locator('.has-unread-mention')).to_have_count(1);expect(page.locator('.is-read')).to_have_count(1);page.locator('.chat-recent-groups').screenshot(path=str(out/'chat-recent-mention-read-state.png'))
    page.evaluate("window.showAuditView('workspace')");expect(page.get_by_role('button',name='折叠所有会话',exact=True)).to_be_visible();page.screenshot(path=str(out/'chat-folder-icons-and-width.png'))
    assert not errors,errors
    print(json.dumps(dict(screenshots=4,page_errors=errors)));browser.close()
