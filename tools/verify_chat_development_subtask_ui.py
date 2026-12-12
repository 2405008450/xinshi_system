"""聊天添加子任务：项目搜索、层级限制及聊天内容带入的隔离验收。"""
import os,json,re,sys
os.environ['DATABASE_URL']='sqlite://'
os.environ['LOCAL_SCHEMA_MIGRATIONS_ENABLED']='false'
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
from pydantic import ValidationError
from technical_development import TaskCreate,TaskUpdate

BASE='http://localhost:3000';PERSON='11111111-1111-4111-8111-111111111111';ROOT='22222222-2222-4222-8222-222222222222'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js').read().decode()).group(1)
vr=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/router/index.js').read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import{createApp,h}from VUE;import{createRouter,createWebHistory}from VR;import Page from '/src/views/technology/TechnicalDevelopment.vue';import '/src/styles/theme.css';import '/src/styles/common.css';localStorage.setItem('user_id',PERSON);localStorage.setItem('user_name','演示人员');window.form=()=>{for(let vm=document.querySelector('.task-form')?.__vueParentComponent;vm;vm=vm.parent){if(vm.attrs?.model?.research)return vm.attrs.model;if(vm.props?.model?.research)return vm.props.model}throw Error('form not found')};createApp({render:()=>h(Page,{dialogOnly:true,subtaskMode:true,initialContent:'引用的聊天需求'})}).use(createRouter({history:createWebHistory(),routes:[]})).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('VR',json.dumps(vr)).replace('PERSON',json.dumps(PERSON))
rows={};writes=[];errors=[];mode='normal'
SHOTS=Path('scratch/research-form-regressions');SHOTS.mkdir(parents=True,exist_ok=True)
HELP=Path('frontend/public/help/20261210');HELP.mkdir(parents=True,exist_ok=True)
def api(route):
    req=route.request;path=req.url.split('/api/',1)[1].split('?',1)[0]
    if path=='technical-development/tasks' and req.method=='GET':result=dict(enabled=True,items=list(rows.values()))
    elif path=='technical-development/people':result=dict(arrangers=[dict(id=PERSON,name='演示人员')],executors=[dict(id=PERSON,name='演示人员')])
    elif path.startswith('technical-development/tasks'):
        if req.method in ['POST','PUT']:
            data=req.post_data_json
            if mode=='error':route.fulfill(status=422,json=dict(detail=[dict(loc=['body','research','models',0,'parameters'],type='string_type',msg='Input should be a valid string')]));return
            try:(TaskCreate if req.method=='POST' else TaskUpdate).model_validate(data)
            except ValidationError as e:route.fulfill(status=422,body=json.dumps(dict(detail=e.errors(include_url=False)),default=str),content_type='application/json');return
            uid=ROOT if req.method=='POST' and not rows else '33333333-3333-4333-8333-333333333333' if req.method=='POST' else path.split('/')[-1]
            row=rows.setdefault(uid,dict(id=uid,task_no='TT-261209-001' if uid==ROOT else 'TT-261209-001.001',level=1 if uid==ROOT else 2,parent_id=None,content='',progress=0,revision=0,progress_history=[],feedback=[],executor_name='演示人员',arranger_name='演示人员'))
            row.update(data,revision=row['revision']+1);writes.append(data);result=row
        else:result=rows[path.split('/')[-1]]
    else:result=dict(items=[],can_enter=True)
    route.fulfill(json=result)
with sync_playwright() as pw:
    parent=dict(id=ROOT,task_no='DT-261212-001',name='开发项目',parent_id=None,content='',progress=0,revision=1,executor_id=PERSON)
    child=dict(parent,id='33333333-3333-4333-8333-333333333333',task_no='DT-261212-001.001',name='二级功能',parent_id=ROOT)
    third=dict(parent,id='44444444-4444-4444-8444-444444444444',task_no='DT-261212-001.001.001',name='三级任务',parent_id=child['id'])
    rows.update({x['id']:x for x in [parent,child,third]})
    browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=1400,height=950));page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/research-regression-check',lambda r:r.fulfill(body=html,content_type='text/html'));page.goto(BASE+'/research-regression-check')
    picker=page.get_by_role('dialog',name='选择项目／上级任务',exact=True);expect(picker).to_be_visible();expect(picker.get_by_role('button',name='添加子任务',exact=True)).to_be_disabled()
    combo=picker.get_by_role('combobox');combo.click();expect(page.get_by_role('option',name='DT-261212-001.001.001 · 三级任务',exact=True)).to_have_count(0);combo.fill('二级');page.get_by_role('option',name='DT-261212-001.001 · 二级功能',exact=True).click()
    shots=Path('frontend/public/help/20261212');shots.mkdir(exist_ok=True)
    picker.screenshot(path=str(shots/'chat-development-subtask-project.png'))
    picker.get_by_role('button',name='添加子任务',exact=True).click();editor=page.get_by_role('dialog',name='新增技术开发子任务',exact=True);expect(editor).to_be_visible()
    assert page.evaluate('window.form().parent_id')==child['id'];assert page.evaluate('window.form().content')=='引用的聊天需求'
    editor.screenshot(path=str(shots/'chat-development-subtask-form.png'))
    assert not writes and not errors,(writes,errors)
    page.evaluate("()=>{window.form().name='聊天子任务';window.form().executor_id='11111111-1111-4111-8111-111111111111'}")
    editor.get_by_role('button',name='保存',exact=True).click();expect(editor).not_to_be_visible()
    assert writes[-1]['parent_id']==child['id'] and writes[-1]['content']=='引用的聊天需求',writes

    print('project_selection, third_level_excluded, chat_content, isolated_save: passed');browser.close()
