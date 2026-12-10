"""聊天缩放和总结详情的图文帮助截图；真实组件，全部业务接口模拟。需本机 Vite。"""
import json,re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
BASE='http://localhost:3000'
OUT=ROOT/'frontend/public/help/20261210'
compiled=urlopen(BASE+'/src/components/common/ProjectBillingPeriods.vue',timeout=20).read().decode()
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
router=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=20).read().decode()).group(1)
html='''<html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:0;background:#eaf0f7;font-family:Arial,"Microsoft YaHei",sans-serif}.demo-window{box-sizing:border-box;position:fixed;overflow:hidden;border:1px solid #cbd5e1;border-radius:12px;background:white;box-shadow:0 12px 32px #0f172a29}.demo-toolbar{padding:12px;display:flex;gap:10px}.demo-label{padding:8px 16px;font-size:13px;color:#475569}</style><div id="app"></div><script type="module">
import {createApp,h,ref,computed,nextTick} from VUE;
import {createRouter,createMemoryHistory} from ROUTER;
import ElementPlus from '/node_modules/.vite/deps/element-plus.js';
import Workspace from '/src/components/chat/ChatWorkspace.vue';
import Handles from '/src/components/common/WindowFrameHandles.vue';
import Detail from '/src/views/resource/components/DevelopmentIssueDetail.vue';
import References from '/src/components/chat/ChatSourceReferences.vue';
import Help from '/src/components/common/ProjectOperationHelp.vue';
import {dec10ChatSummaryHelp} from '/src/utils/dec10ChatSummaryHelp.js';
import {issueApi} from '/src/api/resourceIssues.js';
const mode=ref('workspace'),row=ref({id:'long'}),refs=ref(),rect=ref({x:35,y:65,width:1240,height:790});
const sessions=[{key:'discussion:a',projectId:'a',projectType:'discussion',kind:'discussion',title:'演示项目沟通',subtitle:'项目讨论',unread:2,lastMessage:{preview:'请核对项目进度与客户要求',senderName:'演示同事'}},{key:'discussion:b',projectId:'b',projectType:'discussion',kind:'discussion',title:'客户账单与结算确认',subtitle:'内部讨论',lastMessage:{preview:'本周工作安排已更新',senderName:'演示同事'}}];
window.helpDemo={setMode(value){mode.value=value;rect.value={x:35,y:65,width:value==='small'?520:1240,height:value==='small'?650:790}},setRow(id){row.value={id}}};
const style=computed(()=>({left:rect.value.x+'px',top:rect.value.y+'px',width:rect.value.width+'px',height:rect.value.height+'px'}));
async function source(value,event){const anchor=event?.currentTarget;const data=await issueApi.locateSource(value.id);if(data.available)refs.value.open({projectType:data.source_type,projectId:data.source_conversation_id,messageId:data.source_message_id,title:'演示项目沟通'},{currentTarget:anchor})}
createApp({setup(){return()=>mode.value==='help'?h(Help,{title:'会话使用帮助',moduleLabel:'会话',updatedAt:'2026-12-10',sections:dec10ChatSummaryHelp}):mode.value==='detail'?h('div',{class:'demo-toolbar'},[h(Detail,{key:row.value.id,row:row.value,onSource:source},{reference:()=>h('button',{id:'open-detail'},'查看总结详情')}),h(References,{ref:refs})]):h('div',[h('p',{class:'demo-label'},'演示数据 · 将鼠标移到窗口边缘或四角，拖动调整大小'),h('div',{class:'demo-window',style:style.value},[h(Handles,{onChange:value=>rect.value=value}),h(Workspace,{key:mode.value,active:true,maximized:mode.value==='summary',narrow:rect.value.width<640,mobile:false,sidebarOpen:rect.value.width<640,sessions,searchSessions:sessions,title:'项目沟通',projectId:'',projectType:'',activeKey:'',sessionWidth:300})])])}}).use(ElementPlus).use(createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{render:()=>null}}]})).mount('#app');
</script></html>'''.replace('from VUE','from '+json.dumps(vue)).replace('from ROUTER','from '+json.dumps(router))

errors=[];requests=[]
def api(route):
    path=urlparse(route.request.url).path
    requests.append(path)
    if path.endswith('/source'):
        data=dict(available=True,source_type='annotation',source_conversation_id='demo-project',source_message_id='message-1')
    elif path.endswith('/references'):
        data=dict(original=dict(id='message-1',content='请客户部同事核对本月账单，补充译员收款资料后提交。',sender_name='演示同事',created_at='2026-12-10T09:00:00+08:00'),items=[dict(id='message-2',content='已核对订单与金额，待补充两位译员的收款信息。',sender_name='演示人员',created_at='2026-12-10T09:10:00+08:00',reference_number=1),dict(id='message-3',content='收到，资料补齐后统一提交结算。',sender_name='演示同事',created_at='2026-12-10T09:20:00+08:00',reference_number=2,ancestor_ids=['message-2'])],total=2,has_more=False,direct_count=1,selected_message_id='message-1')
    elif '/resource-development/issues/' in path:
        id=path.rsplit('/',1)[-1]
        data=dict(id=id,content='技术类开拓思路' if id=='short' else '@客户部同事：\n本月账单统计译员待结付款项目，请大家自行核对订单、项目与金额。\n确认无误后，补充收款信息与实际进度，按安排提交结算。',source_type='annotation',source_title='演示项目沟通',source_content='请核对本月账单并补充收款资料',specific_classification='译员结算付款前，内部确认' if id!='short' else '技术类开拓思路',follower_names=['演示人员'],actual_progress='已核对订单，待补齐收款资料',notify_department_names=['客户部','项目部'],notify_user_names=['演示同事'],notified_user_names=['演示同事','演示人员'],view_department_names=['客户部','项目部'],summary=dict(view_all=True),category='execution',proposer_name='演示同事',collected_by_name='演示人员',created_at='2026-12-10T09:00:00+08:00',updated_at='2026-12-10T09:30:00+08:00',tasks=[])
    elif path.endswith('/access'):
        data=dict(can_read=True,can_write=True,summary_ready=True,user_id='help-demo',user_name='演示人员',can_manage=True)
    elif path.endswith('/options'):
        data=dict(users=[],departments=[],categories=[])
    elif path.endswith('/session-categories'):
        data=dict(ready=True,hierarchy_ready=True,items=[dict(id='demo-folder',name='演示项目分组',parent_key=None,builtin=False)],can_manage=False)
    else:
        data=dict(items=[],total=0,nodes=[],revision=0,people=[],departments=[],users=[])
    route.fulfill(json=data)

def capture():
    OUT.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport=dict(width=1500,height=1000));page.set_default_timeout(20000)
        page.add_init_script("localStorage.setItem('user_id','help-demo');localStorage.setItem('user_name','演示人员');localStorage.setItem('user_permissions',JSON.stringify(['projects:read']));")
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.route(BASE+'/api/**',api)
        page.route(BASE+'/dec10-chat-summary-help',lambda route:route.fulfill(content_type='text/html',body=html))
        page.goto(BASE+'/dec10-chat-summary-help')
        frame=page.locator('.demo-window');expect(frame).to_be_visible();expect(frame.locator(':scope > .app-window-resize--se')).to_be_visible()
        frame.screenshot(path=str(OUT/'chat-free-resize-workspace.png'),animations='disabled')
        page.evaluate("helpDemo.setMode('small')");expect(frame).to_have_css('width','520px')
        frame.screenshot(path=str(OUT/'chat-free-resize-small.png'),animations='disabled')
        handle=frame.locator(':scope > .app-window-resize--se');box=handle.bounding_box();page.mouse.move(box['x']+7,box['y']+7);page.mouse.down();page.mouse.move(box['x']+167,box['y']+87,steps=6);page.mouse.up()
        expect(frame).to_have_css('width','680px')
        frame.screenshot(path=str(OUT/'chat-free-resize-small-expanded.png'),animations='disabled')
        page.evaluate("helpDemo.setMode('summary')");page.get_by_role('button',name='总结',exact=True).first.click()
        expect(page.locator('.chat-workspace--compact-header')).to_be_visible()
        title=page.locator('.chat-workspace__heading strong');header=page.locator('.chat-workspace__header');t=title.bounding_box();b=header.bounding_box();assert t['y']>=b['y'] and t['y']+t['height']<=b['y']+b['height']
        page.screenshot(path=str(OUT/'chat-summary-header.png'),clip={**frame.bounding_box(),'height':190},animations='disabled')
        page.evaluate("helpDemo.setMode('detail')");page.locator('#open-detail').click();panel=page.locator('.issue-detail-popover:visible');expect(panel.locator('details')).not_to_have_attribute('open','')
        panel.screenshot(path=str(OUT/'summary-detail-collapsed.png'),animations='disabled')
        panel.locator('summary').click();expect(panel.get_by_text('需同步部门',exact=True)).to_be_visible()
        panel.screenshot(path=str(OUT/'summary-detail-expanded.png'),animations='disabled')
        panel.get_by_role('button',name='查看引用',exact=True).click();dialog=page.locator('.chat-message-references:visible');expect(dialog).to_contain_text('已核对订单与金额')
        dialog.screenshot(path=str(OUT/'summary-detail-references.png'),animations='disabled');dialog.get_by_role('button',name='关闭',exact=True).last.click();expect(dialog).to_be_hidden();page.evaluate("helpDemo.setMode('workspace')");expect(panel).to_be_hidden();page.evaluate("helpDemo.setMode('detail')")
        page.evaluate("helpDemo.setRow('short')");page.locator('#open-detail').click();panel=page.locator('.issue-detail-popover:visible');panel.locator('summary').click();expect(panel.get_by_text('具体分类',exact=True)).to_be_visible();expect(panel.get_by_text('具体分类',exact=True)).to_have_count(1)
        panel.screenshot(path=str(OUT/'summary-detail-short.png'),animations='disabled')
        panel.get_by_role('button',name='关闭窗口',exact=True).click()
        page.evaluate("helpDemo.setMode('help')");search=page.get_by_role('textbox',name='搜索会话帮助');search.fill('查看引用');page.get_by_role('button',name='查询',exact=True).click();expect(page.locator('.help-section')).to_have_count(1)
        image=page.locator('.help-section .el-image').first;expect(image.locator('img')).to_be_visible();image.click();expect(page.locator('.el-image-viewer__wrapper')).to_be_visible();page.keyboard.press('Escape')
        assert not errors,errors
        browser.close()
    print(json.dumps(dict(screenshots=8,browser_errors=errors),ensure_ascii=False))

if __name__=='__main__':capture()
