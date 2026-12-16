"""客户管理主负责人页签与交接实组件验收；全部接口模拟，无业务数据写入。"""
import json,re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
    dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
    <div id="app"></div><script type="module">
    import {createApp,h} from VUE;import {createRouter,createMemoryHistory} from ROUTER;
    import '/src/styles/theme.css';import '/src/styles/common.css';import '/src/styles/controlSizing.css';
    import Clients from '/src/views/client/Clients.vue';
    import AppForm from '/src/components/common/AppForm.vue';
    import DraggableFormDialog from '/src/components/common/DraggableFormDialog.vue';
    const router=createRouter({history:createMemoryHistory(),routes:[{path:'/clients',component:{render:()=>null}}]});
    router.push('/clients');
    createApp({render:()=>h(Clients,{editorClientId:'c1'})}).component('AppForm',AppForm)
      .component('DraggableFormDialog',DraggableFormDialog).use(router).mount('#app')
    </script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    people=[{'id':key,'key':key,'name':name,'username':key} for key,name in [('a','演示甲'),('b','演示乙'),('c','演示丙')]]
    def primary(kind='client',uid='c1'):
        return {'owner_type':kind,'owner_id':uid,'name':'演示母客户' if kind=='client' else '演示子客户','revision':0,'source':'auto','storage_ready':True,'primaries':[people[0],{**people[1],'sub_clients':['演示子客户']}] if kind=='client' else [people[1]],'base_primaries':[people[0] if kind=='client' else people[1]],'ranking':[{'key':'a','id':'a','name':'演示甲','count':5,'modules':{'translation':3,'interpretation':1,'annotation':1}},{'key':'b','id':'b','name':'演示乙','count':2,'modules':{'recruitment':2}}],'missing_projects':1,'project_count':8,'people':people,'children':[]}
    root=primary();sub=primary('sub_client','s1');root['children']=[sub]
    histories={'c1':[],'s1':[]};posted=[];errors=[]
    client={'id':'c1','client_code':'C-DEMO','client_name':'演示母客户全称','client_short_name':'演示母客户','client_status':'active','addresses':[],'contact_names':[],'contact_people':[],'sub_clients':[{'id':'s1','parent_client_id':'c1','sub_client_code':'C-DEMO.001','client_name':'演示子客户','client_short_name':'演示子客户','addresses':[],'contact_people':[]}]}
    project_rows=[dict(id=module,module=module,order_no='DEMO-'+str(i),project_name='演示项目'+str(i),manager_key='a' if i<4 else 'b',manager_name='演示甲' if i<4 else '演示乙',status='in_progress') for i,module in enumerate(['translation','interpretation','annotation','recruitment'],1)]
    def api(route):
        path=urlsplit(route.request.url).path
        if '/primary-managers/' in path:
            uid='s1' if '/sub_client/' in path else 'c1';value=sub if uid=='s1' else root
            if route.request.method=='POST':
                body=route.request.post_data_json;posted.append(body);old=list(value['primaries'])
                ids=body['manager_ids'] if body['action']=='adjust' else [body['manager_id']]
                value.update(revision=value['revision']+1,source='manual',base_primaries=[p for p in people if p['id'] in ids])
                value['primaries']=list(value['base_primaries'])
                if uid=='s1':root['primaries']=list({p['key']:p for p in root['base_primaries']+sub['primaries']}.values())
                else:value['primaries']=list({p['key']:p for p in value['primaries']+sub['primaries']}.values())
                histories[uid].insert(0,dict(id=str(value['revision']),revision=value['revision'],action=body['action'],previous_managers=old,new_managers=value['base_primaries'],reason=body['reason'],projects=project_rows[:len(body['projects'])],actor_name='演示操作人',changed_at='2026-12-06T01:00:00+08:00'))
                result=value
            elif path.endswith('/history'):result={'items':histories[uid],'total':len(histories[uid])}
            elif path.endswith('/projects'):result={'items':project_rows}
            else:result=value
        elif path=='/api/clients/c1':result=client
        else:result=[]
        route.fulfill(json=result)
    output=ROOT/'frontend/public/help/20261216';output.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':1050});page.set_default_timeout(15000)
        page.add_init_script("localStorage.setItem('user_id','a');localStorage.setItem('user_permissions',JSON.stringify(['clients:read','clients:write','projects:read','projects:write']))")
        page.route(BASE+'/api/**',api);page.route(BASE+'/client-primary-test',lambda r:r.fulfill(content_type='text/html',body=html));page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/client-primary-test')
        tab=page.get_by_role('tab',name='销售/客户经理与交接',exact=True)
        tab.click()
        editor=page.locator('.el-dialog:visible').filter(has=tab).first
        panel=editor.locator('.customer-primary-managers').first
        headings=panel.locator(':scope > details > summary')
        expect(headings).to_have_text(['销售经理','客户经理'])
        expect(panel.locator(':scope > details[open]')).to_have_count(0)
        expect(panel.locator('.el-loading-mask:visible')).to_have_count(0)
        page.mouse.move(0,0)
        editor.screenshot(path=str(output/'client-manager-regions-collapsed.png'),animations='disabled')
        headings.first.click()
        expect(panel.get_by_text('待开发',exact=True)).to_be_visible()
        headings.first.click()
        headings.last.click()
        expect(panel.locator('input').first).to_have_value('演示甲、演示乙')
        page.mouse.move(0,0)
        editor.screenshot(path=str(output/'client-primary-overview.png'),animations='disabled')
        panel.get_by_role('button',name='交接及转交项目',exact=True).click();dialog=page.locator('.primary-manager-edit-dialog:visible');expect(dialog).to_be_visible()
        def stable_position(window):
            expect(window.locator('.el-table tbody tr')).to_have_count(4)
            window.evaluate("""async el=>{
                await Promise.all(el.closest('.el-overlay').getAnimations({subtree:true})
                  .filter(a=>a.effect.getTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{})))
                await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))
            }""")
            return window.bounding_box()
        initial=stable_position(dialog);handle=dialog.locator('.el-dialog__header').bounding_box()
        page.mouse.move(handle['x']+30,handle['y']+25);page.mouse.down();page.mouse.move(handle['x']+90,handle['y']+55,steps=8);page.mouse.up()
        moved=dialog.bounding_box();assert moved['x']>initial['x']+20
        page.mouse.move(handle['x']+90,handle['y']+55);page.mouse.down();page.mouse.move(-500,-500,steps=8);page.mouse.up()
        bounded=dialog.bounding_box();assert bounded['x']>=-1 and bounded['y']>=-1
        dialog.get_by_role('button',name='关闭窗口',exact=True).click();expect(dialog).to_have_count(0)
        panel.get_by_role('button',name='交接及转交项目',exact=True).click();dialog=page.locator('.primary-manager-edit-dialog:visible')
        expect(dialog).to_be_visible();reset=stable_position(dialog);assert abs(reset['x']-initial['x'])<2 and abs(reset['y']-initial['y'])<2,(initial,reset)
        dialog.locator('.el-form-item').filter(has_text='接收人').locator('.el-select').click();page.get_by_role('option',name='演示丙（c）',exact=True).click()
        dialog.locator('textarea').fill('客户主负责人及所选项目交接')
        table=dialog.locator('.el-table');expect(table.locator('tbody tr')).to_have_count(4);expect(table.locator('tbody tr').last.locator('.el-checkbox')).to_have_class(re.compile('is-disabled'))
        table.locator('tbody tr').first.locator('.el-checkbox').click()
        dialog.screenshot(path=str(output/'client-primary-handover-projects.png'),animations='disabled')
        footer=dialog.locator('.el-dialog__footer');expect(footer).to_be_visible();dialog.locator('.el-dialog__body').evaluate('e=>e.scrollTop=e.scrollHeight');expect(footer).to_be_visible()
        dialog.get_by_role('button',name='确认交接并转交所选项目',exact=True).click();page.get_by_role('button',name='确认并记录',exact=True).click();expect(dialog).to_have_count(0)
        assert posted[-1]['projects']==[{'module':'translation','id':'translation'}],posted
        expect(panel.locator('input').first).to_have_value('演示丙、演示乙')
        panel.get_by_text('调整与交接记录',exact=True).scroll_into_view_if_needed()
        editor.screenshot(path=str(output/'client-primary-history.png'),animations='disabled')
        panel.get_by_role('button',name='查看／调整',exact=True).click();child=page.locator('.el-dialog:visible').filter(has_text='子客户 · 销售/客户经理与交接');expect(child).to_be_visible()
        expect(child.locator('.customer-primary-managers > details > summary')).to_have_text(['销售经理','客户经理'])
        expect(child.locator('.customer-primary-managers > details[open]')).to_have_count(0)
        child.locator('.customer-primary-managers > details > summary').nth(1).click();child.get_by_role('button',name='调整主负责人',exact=True).click();dialog=page.locator('.primary-manager-edit-dialog:visible')
        dialog.locator('.el-form-item').filter(has_text='主负责客户经理').locator('.el-select').click();page.get_by_role('option',name='演示丙（c）',exact=True).click();page.keyboard.press('Escape');dialog.locator('textarea').fill('子客户共同负责')
        dialog.screenshot(path=str(output/'sub-client-primary-adjust.png'),animations='disabled')
        dialog.get_by_role('button',name='保存',exact=True).click();page.get_by_role('button',name='确认并记录',exact=True).click();expect(dialog).to_have_count(0)
        expect(child.locator('input').first).to_have_value('演示乙、演示丙')
        assert not errors,errors;browser.close()
    print('PASS: 客户编辑新页签、销售区域待开发、多人及子客户汇入、交接勾选及禁选他人项目、历史、子客户多选调整、固定底部与原页面保留')

if __name__=='__main__':run()
