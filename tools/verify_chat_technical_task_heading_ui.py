"""技术任务会话标题编辑及进度入口：全部业务接口隔离模拟。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
vr=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/router/index.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import{createRouter,createWebHistory}from VR;
import Heading from '/src/components/chat/ChatTechnicalTaskHeading.vue';import{technicalDevelopmentAccess as access}from '/src/utils/technicalDevelopmentAccess.js';
import '/src/styles/theme.css';import '/src/styles/common.css';localStorage.setItem('user_id','u1');Object.assign(access,{userId:'u1',can_enter:true});
const room=ref('dt');window.selectRoom=value=>room.value=value;window.deny=()=>access.can_enter=false;
createApp({render:()=>h('header',{style:'padding:24px;display:flex;gap:12px;align-items:center'},[h(Heading,{projectId:room.value,projectType:'discussion',active:true},{default:()=>h('strong','普通会话')})])}).use(createRouter({history:createWebHistory(),routes:[]})).mount('#app');
</script>'''.replace('VUE',json.dumps(vue)).replace('VR',json.dumps(vr))
def task(uid,research=None):
    return dict(id=uid,task_no=('DT' if uid=='dt' else 'TT')+'-261207-001',name='开发任务' if uid=='dt' else '其他测试' if uid=='other' else '模型研究与测试',content='已有具体任务',executor_id='u1',executor_name='本人',arranger_id='u1',arranger_name='本人',parent_id=None,progress=10,revision=1,progress_history=[],feedback=[],research=research,adjustment='',notes='')
tasks={'dt':task('dt'),'research':task('research',dict(category='research',vendor='演示厂商',subject_name='演示模型',parameters='7B')),'other':task('other',dict(category='other'))}
writes=[];errors=[]
def api(route):
    path=route.request.url.split('/api/',1)[1].split('?',1)[0]
    if path.startswith('chat/conversations/'):
        row=tasks.get(path.split('/')[3]);result=dict(project=None,technical_task=dict(id=row['id'],task_no=row['task_no'],name=row['name']) if row else None)
    elif path=='technical-development/tasks':result=dict(items=list(tasks.values()),enabled=True)
    elif path=='technical-development/people':result=dict(arrangers=[dict(id='u1',name='本人')],executors=[dict(id='u1',name='本人')])
    elif path.startswith('technical-development/tasks/'):
        uid=path.split('/')[2];row=tasks[uid]
        if route.request.method=='PUT':
            data=route.request.post_data_json;writes.append((uid,data));row.update(data,revision=row['revision']+1)
        result=row
    elif path=='business-numbers/reserve':raise AssertionError('编辑已有任务不得预占新编号')
    else:result=dict(items=[],can_enter=True)
    route.fulfill(json=result)

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport=dict(width=1400,height=1000));page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/chat-task-heading-check',lambda r:r.fulfill(body=html,content_type='text/html'));page.goto(BASE+'/chat-task-heading-check')
    shots=Path('frontend/public/help/20261207');shots.mkdir(parents=True,exist_ok=True)
    expect(page.get_by_role('button',name='编辑技术任务')).to_contain_text('DT-261207-001');page.locator('header').screenshot(path=str(shots/'technical-chat-task-actions.png'))
    for uid,title in [('dt','技术开发'),('research','模型与Agent'),('other','其他研究与测试')]:
        page.evaluate('(id)=>window.selectRoom(id)',uid)
        page.get_by_role('button',name='编辑技术任务').click()
        dialog=page.get_by_role('dialog',name='编辑'+title+'任务',exact=True)
        expect(dialog).to_be_visible()
        if uid=='dt':
            title_handle=dialog.locator('.el-dialog__header');title_handle.hover(position=dict(x=60,y=8))
            box=dialog.locator('.el-dialog');start=box.bounding_box();handle=title_handle.bounding_box();x=handle['x']+60;y=handle['y']+8
            page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+100,y+40,steps=8);page.mouse.up()
            moved=box.bounding_box();assert abs(moved['x']-start['x'])>50
            page.mouse.move(x+100,y+40);page.mouse.down();page.mouse.move(-500,-500,steps=8);page.mouse.up()
            bounded=box.bounding_box();assert bounded['x']>=-1 and bounded['y']>=-1
            dialog.get_by_role('button',name='关闭窗口',exact=True).click();expect(dialog).not_to_be_visible()
            page.get_by_role('button',name='编辑技术任务').click();expect(dialog).to_be_visible()
            dialog.locator('.el-dialog__header').hover(position=dict(x=60,y=8))
            reset=box.bounding_box();assert abs(reset['x']-start['x'])<3 and abs(reset['y']-start['y'])<3
            dialog.locator('.el-dialog__body').evaluate('(el)=>el.scrollTop=el.scrollHeight')
            expect(dialog.get_by_role('button',name='保存',exact=True)).to_be_in_viewport()
            dialog.locator('.el-dialog__body').evaluate('(el)=>el.scrollTop=0')
            dialog.locator('.el-dialog').screenshot(path=str(shots/'technical-chat-task-edit.png'))
        content=dialog.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^具体任务$'))).locator('textarea')
        expect(content).to_have_value('已有具体任务');content.fill('在会话中编辑'+uid)
        dialog.get_by_role('button',name='保存',exact=True).click();expect(dialog).not_to_be_visible()
        assert writes[-1][0]==uid and writes[-1][1]['content']=='在会话中编辑'+uid
        page.get_by_role('button',name='具体任务与进度',exact=True).click()
        progress=page.get_by_role('dialog',name='具体任务与进度',exact=True)
        expect(progress.locator('.task-progress-heading')).to_contain_text(tasks[uid]['task_no'])
        expect(progress).to_contain_text('在会话中编辑'+uid)
        if uid=='dt':progress.locator('.el-dialog').screenshot(path=str(shots/'technical-chat-task-progress.png'))
        progress.get_by_role('button',name='关闭',exact=True).click();expect(progress).not_to_be_visible()
    page.evaluate("window.selectRoom('general')");expect(page.get_by_role('button',name='编辑技术任务')).to_have_count(0);expect(page.locator('header')).to_contain_text('普通会话')
    page.evaluate("window.selectRoom('dt')");expect(page.get_by_role('button',name='编辑技术任务')).to_be_visible()
    page.evaluate('window.deny()');expect(page.get_by_role('button',name='编辑技术任务')).to_have_count(0)
    assert not errors,errors
    print(json.dumps(dict(edit_three_categories=True,progress_linked=True,ordinary_and_unauthorized_hidden=True,writes=len(writes),page_errors=errors)))
    browser.close()
