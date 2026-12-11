"""研究任务级联、必填提示、旧草稿、计数、保存状态及模型横向布局隔离验收。"""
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
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import{createApp,h}from VUE;import{createRouter,createWebHistory}from VR;import Page from '/src/views/technology/TechnicalDevelopment.vue';import '/src/styles/theme.css';import '/src/styles/common.css';localStorage.setItem('user_id',PERSON);localStorage.setItem('user_name','演示人员');window.form=()=>{for(let vm=document.querySelector('.task-form')?.__vueParentComponent;vm;vm=vm.parent){if(vm.attrs?.model?.research)return vm.attrs.model;if(vm.props?.model?.research)return vm.props.model}throw Error('form not found')};createApp({render:()=>h(Page,{researchMode:true})}).use(createRouter({history:createWebHistory(),routes:[]})).mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('VR',json.dumps(vr)).replace('PERSON',json.dumps(PERSON))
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
    browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=1740,height=1100));page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),api);page.route(BASE+'/research-regression-check',lambda r:r.fulfill(body=html,content_type='text/html'));page.goto(BASE+'/research-regression-check')
    page.get_by_role('button',name='新增任务',exact=True).click();new=page.get_by_role('dialog',name='新增模型与Agent任务',exact=True)
    new.get_by_role('button',name='保存',exact=True).click();expect(new.get_by_text('请选择执行人',exact=True)).to_be_visible();expect(new.get_by_role('button',name='保存',exact=True)).to_be_enabled();assert not writes
    page.evaluate("()=>window.form().name=''");new.get_by_role('button',name='保存',exact=True).click();expect(new.get_by_text('请填写任务名称',exact=True)).to_be_visible();assert not writes
    def field(dialog,label):return dialog.locator('.el-form-item').filter(has=page.locator('.el-form-item__label').filter(has_text=re.compile('^'+re.escape(label)+'$')))
    def choose(dialog,child=False):
        dialog.get_by_role('button',name='选择任务名称',exact=True).click();cascade=page.locator('.research-task-cascade:visible');cascade.get_by_role('button',name='模型测试',exact=True).click()
        cascade.get_by_role('textbox',name='自定义二级任务',exact=True).fill('文档测试');cascade.get_by_role('button',name='添加二级任务',exact=True).click()
        if child:
            cascade.get_by_role('textbox',name='自定义三级任务',exact=True).fill('表格解析');cascade.get_by_role('button',name='添加三级任务',exact=True).click()
            assert '表格解析' in page.locator('.task-cascade-footer:visible').inner_text(),page.locator('.research-task-cascade:visible').inner_text()
        else:expect(cascade.get_by_role('textbox',name='自定义三级任务',exact=True)).to_have_count(0)
        page.locator('.research-task-cascade:visible').screenshot(path=str(SHOTS/('research-cascade-three-levels.png' if child else 'research-cascade-two-levels.png')))
        confirm=page.locator('.task-cascade-footer:visible').get_by_role('button',name='确定',exact=True)
        confirm.click()
    choose(new)
    for label in ['具体任务','测试环境','测试说明']:field(new,label).get_by_role('textbox').fill(label+'内容')
    for label in ['安排人','执行人']:
        field(new,label).get_by_role('combobox').click();page.get_by_role('option',name='演示人员',exact=True).last.click();page.keyboard.press('Escape')
    count=page.evaluate("async()=>{const{windowUnsavedItems}=await import(performance.getEntriesByType('resource').map(x=>x.name).find(x=>x.includes('/src/utils/windowUnsavedState.js?t='))||'/src/utils/windowUnsavedState.js');return windowUnsavedItems(document.querySelector('.technical-task-dialog')).map(x=>x.label)}")
    assert len(count)==7,(count,len(count))
    # 模拟旧草稿恢复：没有models，携带旧版顶层与模型资料字段。不得原样发给严格接口。
    page.evaluate("()=>{const f=window.form();f.id='legacy-id';f.due_at='2026-12-31T10:30:00+08:00';f.legacy_field='旧草稿';f.research={...f.research,models:null,model_details:'旧版字段'}}")
    out=SHOTS;new.screenshot(path=str(out/'research-cascade-required-and-count.png'))
    new.get_by_role('button',name='保存',exact=True).click();expect(new).not_to_be_visible();assert writes[-1]['due_at']=='2026-12-31T10:30:00+08:00'
    assert 'legacy_field' not in writes[-1] and 'model_details' not in writes[-1]['research'] and writes[-1]['research']['subtask']=='文档测试'
    page.locator('.task-name-edit').first.click();edit=page.get_by_role('dialog',name='编辑模型与Agent任务',exact=True);edit.locator('.el-dialog__header').hover(position=dict(x=50,y=8));assert 700<=edit.locator('.el-dialog').bounding_box()['width']<=740
    def header_fits():
        search=edit.locator('.dialog-field-search-header__search').bounding_box()
        for control in edit.locator('.app-window-controls button').all():
            b=control.bounding_box();assert search['y']>=b['y']+b['height'] or search['x']+search['width']<=b['x'],(search,b)
    header_fits()
    box=edit.locator('.el-dialog');start=box.bounding_box();header=edit.locator('.el-dialog__header').bounding_box();x=header['x']+60;y=header['y']+8
    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+45,y+30,steps=8);page.mouse.up();assert box.bounding_box()['y']>start['y']+20
    header=edit.locator('.el-dialog__header').bounding_box();page.mouse.move(header['x']+60,header['y']+8);page.mouse.down();page.mouse.move(-500,-500,steps=8);page.mouse.up();assert box.bounding_box()['x']>=0 and box.bounding_box()['y']>=0
    edit.get_by_role('button',name='关闭窗口',exact=True).click();expect(edit).not_to_be_visible();page.locator('.task-name-edit').first.click();edit.locator('.el-dialog__header').hover(position=dict(x=60,y=8));reset=box.bounding_box();assert abs(reset['x']-start['x'])<3 and abs(reset['y']-start['y'])<3
    edit.screenshot(path=str(SHOTS/'research-compact-editor.png'))
    edit.screenshot(path=str(HELP/'research-editor-header-clear.png'))
    widths=[]
    for i in range(7):
        edit.get_by_role('button',name='新增模型',exact=True).click();card=edit.locator('.research-model-card').nth(i);card.get_by_role('textbox',name='模型名称',exact=True).fill(f'模型{i+1}');widths.append(edit.locator('.el-dialog').bounding_box()['width'])
    assert widths[0]<widths[1]<widths[2]<widths[3]<widths[4] and abs(widths[5]-widths[4])<3,widths
    expect(page.get_by_role('dialog',name='更多模型',exact=True)).to_have_count(0);scroll=edit.locator('.research-model-cards');assert scroll.evaluate('(el)=>el.scrollWidth>el.clientWidth')
    edit.screenshot(path=str(out/'research-seven-models-horizontal.png'))
    mode='error';edit.get_by_role('button',name='保存',exact=True).click();expect(edit.get_by_text(re.compile('模型资料／第1项／模型参数')).first).to_be_visible();expect(edit.get_by_role('button',name='保存',exact=True)).to_be_enabled()
    mode='normal';edit.get_by_role('button',name='保存',exact=True).click();expect(edit).not_to_be_visible();assert len(writes[-1]['research']['models'])==7
    page.get_by_role('button',name='更多操作',exact=True).first.click();page.get_by_role('menuitem',name='添加子任务',exact=True).click();child=page.get_by_role('dialog',name='新增模型与Agent子任务',exact=True);choose(child,True)
    field(child,'执行人').get_by_role('combobox').click();page.get_by_role('option',name='演示人员',exact=True).last.click();page.keyboard.press('Escape');child.screenshot(path=str(SHOTS/'research-custom-child.png'));child.get_by_role('button',name='保存',exact=True).click();expect(child).not_to_be_visible();assert writes[-1]['name']=='表格解析' and writes[-1]['research']['subtask']=='文档测试'
    # 验证请求进入XHR前卡住时，整体截止时间仍会中止，不会永远保存。
    page.locator('.task-name-edit').first.click();expect(edit).to_be_visible()
    original=page.evaluate('()=>({task_no:window.form().task_no,parent_id:window.form().parent_id})');before=len(writes)
    edit.get_by_role('button',name='清空',exact=True).click()
    cleared=page.evaluate('()=>JSON.parse(JSON.stringify(window.form()))')
    assert cleared.get('task_no')==original.get('task_no') and cleared['parent_id']==original['parent_id']
    assert not any(cleared[k] for k in ['name','content','arranger_id','executor_id','due_at','adjustment','notes']) and not cleared['research']['models'] and len(writes)==before
    edit.get_by_role('button',name='保存',exact=True).click();expect(edit.get_by_text('请填写任务名称',exact=True)).to_be_visible();assert len(writes)==before
    edit.get_by_role('button',name='取消',exact=True).click();page.locator('.task-name-edit').first.click();expect(edit.locator('.research-model-card')).to_have_count(7)
    page.set_viewport_size(dict(width=620,height=850));expect(edit.get_by_role('button',name='保存',exact=True)).to_be_in_viewport();header_fits()
    assert edit.locator('.el-dialog__header').bounding_box()['height']<230
    edit.screenshot(path=str(HELP/'research-editor-small-screen.png'))
    page.set_viewport_size(dict(width=1740,height=1100));page.wait_for_load_state('networkidle');page.clock.install()
    page.evaluate("()=>{const locks=navigator.locks,original=locks.request.bind(locks);locks.request=(name,options,callback)=>{if(!options.signal)return original(name,options,callback);locks.request=original;window.adapterBlocked=true;return new Promise((resolve,reject)=>options.signal.addEventListener('abort',()=>reject(new DOMException('cancelled','AbortError'))))}}")
    edit.get_by_role('button',name='保存',exact=True).click();page.wait_for_function('window.adapterBlocked===true');page.clock.fast_forward(31000);expect(edit.get_by_text(re.compile('保存请求超时')).first).to_be_visible();expect(edit.get_by_role('button',name='保存',exact=True)).to_be_enabled()
    assert not errors,errors
    print(json.dumps(dict(single_cascade=True,root_two_levels=True,child_three_levels=True,required_prompt=True,unsaved_fields=len(count),legacy_payload_valid=True,seven_models_same_window=True,incremental_width=True,error_recovers=True,queue_deadline=True,page_errors=errors)));browser.close()
