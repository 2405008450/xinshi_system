"""任务进度子任务切换验收：所有业务请求均模拟，不读取或修改业务库。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
vr=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/router/index.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import{createApp,h}from VUE;import{createRouter,createWebHistory}from VR;import Page from '/src/views/technology/TechnicalDevelopment.vue';import '/src/styles/theme.css';import '/src/styles/common.css';localStorage.setItem('user_id','u1');createApp({render:()=>h(Page,{dialogOnly:true,progressMode:true,initialRoomId:'room-root'})}).use(createRouter({history:createWebHistory(),routes:[]})).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('VR',json.dumps(vr))

def task(uid,number,name,parent=None):
    return dict(id=uid,task_no=number,name=name,parent_id=parent,content=name+'说明',executor_id='u1',executor_name='本人',arranger_id='u1',arranger_name='本人',progress=10,revision=1,progress_history=[],feedback=[],file_count=0,conversation=dict(room_id='room-root' if uid=='root' else ''),research=None)
tasks={row['id']:row for row in [task('root','DT-261207-001','系统开发'),task('child','DT-261207-001.001','接口测试','root'),task('grandchild','DT-261207-001.001.001','性能检测','child'),task('other','DT-261207-002','无关任务')]}
writes=[];errors=[]
def api(route):
    path=route.request.url.split('/api/',1)[1].split('?',1)[0]
    if path=='technical-development/tasks':result=dict(enabled=True,items=list(tasks.values()))
    elif path=='technical-development/people':result=dict(arrangers=[dict(id='u1',name='本人')],executors=[dict(id='u1',name='本人')])
    elif path.endswith('/progress'):
        uid=path.split('/')[-2];data=route.request.post_data_json;writes.append((uid,data));row=tasks[uid]
        row['progress_history'].insert(0,dict(id=str(len(writes)),previous_percentage=row['progress'],percentage=data['percentage'],content=data['content'],reason=data['reason'],author_name='本人',created_at='2026-12-07T11:00:00+08:00'))
        row.update(progress=data['percentage'],revision=row['revision']+1);result=row
    elif path.startswith('technical-development/tasks/'):result=tasks[path.rsplit('/',1)[-1]]
    else:result=dict(items=[],can_enter=True)
    route.fulfill(json=result)

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport=dict(width=1400,height=1100));page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/child-progress-check',lambda r:r.fulfill(body=html,content_type='text/html'));page.goto(BASE+'/child-progress-check')
    dialog=page.get_by_role('dialog',name='具体任务与进度',exact=True)
    expect(dialog.locator('.task-progress-heading')).to_contain_text('系统开发')
    expect(dialog.get_by_role('combobox',name='选择进度任务',exact=True)).to_have_count(0)
    def choose(name):
        dialog.get_by_role('textbox',name='搜索进度任务',exact=True).fill('')
        dialog.get_by_role('combobox',name='选择进度子任务',exact=True).click()
        expect(page.get_by_role('option').filter(has_text='无关任务')).to_have_count(0)
        page.get_by_role('option').filter(has_text=name).click()
        expect(dialog.locator('.task-progress-heading')).to_contain_text(name)
    def edit_progress(value,text):
        if dialog.get_by_role('button',name='任务进度',exact=True).get_attribute('aria-expanded')=='false':dialog.get_by_role('button',name='任务进度',exact=True).click()
        dialog.get_by_role('spinbutton').fill(str(value))
        dialog.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^具体进度$'))).locator('textarea').fill(text)
    choose('接口测试');edit_progress(20,'接口工作草稿')
    dialog.get_by_role('textbox',name='搜索进度任务',exact=True).fill('性能')
    dialog.get_by_role('combobox',name='选择进度子任务',exact=True).click();page.get_by_role('option').filter(has_text='性能检测').click()
    expect(dialog.locator('.task-progress-heading')).to_contain_text('性能检测');edit_progress(40,'性能检测已完成首轮')
    dialog.get_by_role('button',name='保存进度',exact=True).click()
    expect(dialog.get_by_role('button',name='保存进度',exact=True)).to_be_enabled()
    expect(dialog.locator('.task-progress-summary')).to_contain_text('40%')
    assert writes[0][0]=='grandchild' and tasks['root']['progress']==10 and tasks['child']['progress']==10
    choose('接口测试')
    if dialog.get_by_role('button',name='任务进度',exact=True).get_attribute('aria-expanded')=='false':dialog.get_by_role('button',name='任务进度',exact=True).click()
    expect(dialog.get_by_role('spinbutton')).to_have_value('20')
    expect(dialog.locator('textarea').first).to_have_value('接口工作草稿')
    choose('系统开发');expect(dialog.locator('.task-progress-heading')).to_contain_text('DT-261207-001 · 系统开发')
    output=Path('frontend/public/help/20261207');output.mkdir(parents=True,exist_ok=True)
    dialog.locator('.el-dialog').screenshot(path=str(output/'task-progress-child-selector.png'))
    assert not errors,errors
    print(json.dumps(dict(child_and_third_level=True,search=True,correct_save_target=True,drafts_isolated=True,return_to_parent=True,page_errors=errors)))
    browser.close()
