"""财务人员部门偏好实组件验证；接口为演示数据，无业务写入。"""
import json,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
    dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;
import Settings from '/src/components/common/FinanceSettingsDialog.vue';import Multi from '/src/components/common/CustomerDepartmentManagerSelect.vue';import Name from '/src/components/common/FinanceManagerNameSelect.vue';
const opened=ref(true),scope=ref('translation.main');window.setScope=s=>scope.value=s;
createApp({setup(){return()=>h('div',[h('h3','客户经理筛选演示'),h('div',{id:'multi-person'},[h(Multi,{scopeKey:scope.value,modelValue:[]})]),h(Name,{scopeKey:'interpretation.invoice',modelValue:''}),h('button',{onClick:()=>opened.value=true},'打开设置'),h(Settings,{modelValue:opened.value,'onUpdate:modelValue':v=>opened.value=v})])}}).use(createRouter({history:createWebHistory(),routes:[{path:'/finance-manager-departments-test',component:{render:()=>null}}]})).mount('#app');</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    calls=[];errors=[]
    customer={'id':'customer','name':'演示客户部人员','username':'customer_demo','active':True}
    sales={'id':'sales','name':'演示销售部人员','username':'sales_demo','active':True}
    def api(route):
        path=urlsplit(route.request.url).path
        if path.endswith('/manager-options'):
            scope=parse_qs(urlsplit(route.request.url).query).get('department_scope',['both'])[0];calls.append(scope)
            result={'items':[customer] if scope=='customer' else [sales] if scope=='sales' else [customer,sales]}
        else:result={'items':[],'total':0,'can_manage':False}
        route.fulfill(json=result)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1500,'height':1050});page.set_default_timeout(15000)
        page.add_init_script("localStorage.setItem('user_id','department-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']))")
        page.on('pageerror',lambda e:errors.append(str(e)));page.route(BASE+'/api/**',api)
        page.route(BASE+'/finance-manager-departments-test',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/finance-manager-departments-test')
        settings=page.locator('.finance-settings-dialog');expect(settings).to_be_visible()
        settings.get_by_text('客户部／销售部设置',exact=True).click()
        panel=settings.locator('.finance-manager-department-settings');expect(panel).to_be_visible()
        for module in ['笔译','口译','标注','招聘']:
            expect(panel.get_by_role('combobox',name=module+' · 财务主表人员范围',exact=True)).to_be_visible()
        def choose(label,option):
            panel.locator('.el-form-item').filter(has_text=label).locator('.el-select').click();page.get_by_role('listbox',name=label+'人员范围',exact=True).get_by_role('option',name=option,exact=True).click()
        choose('笔译 · 财务主表','仅客户部');choose('口译 · 发票开具','仅销售部')
        assert set(calls)=={'both'},calls # 未保存的草稿不会影响当前窗口。
        panel.get_by_role('button',name='保存人员范围',exact=True).click()
        page.wait_for_function("JSON.parse(localStorage.getItem('finance-manager-departments:department-demo'))['translation.main']==='customer'")
        for index,group in enumerate(['笔译','口译','标注','招聘']):
            panel.locator('section').filter(has=page.get_by_role('heading',name=group,exact=True)).screenshot(path=str(ROOT/f'frontend/public/help/20261206/finance-manager-settings-{index}.png'),animations='disabled')
        settings.screenshot(path=str(ROOT/'frontend/public/help/20261206/finance-manager-department-settings.png'),animations='disabled')
        settings.get_by_role('button',name='关闭窗口',exact=True).click();expect(settings).to_be_hidden()
        multi=page.locator('#multi-person .el-select')
        multi.click();expect(page.get_by_role('option',name='演示客户部人员（customer_demo）',exact=True)).to_be_visible();expect(page.get_by_role('option',name='演示销售部人员（sales_demo）',exact=True)).to_have_count(0);page.keyboard.press('Escape');page.wait_for_timeout(250)
        page.locator('.finance-manager-name-select .el-select').click();expect(page.get_by_role('option',name='演示销售部人员（sales_demo）',exact=True)).to_be_visible();expect(page.get_by_role('option',name='演示客户部人员（customer_demo）',exact=True)).to_have_count(0)
        page.screenshot(path=str(ROOT/'frontend/public/help/20261206/finance-sales-manager-options.png'),animations='disabled');page.keyboard.press('Escape');page.wait_for_timeout(250)
        assert {'both','customer','sales'}<=set(calls),calls
        for scope in ['translation.statement','translation.invoice','translation.audit','translation.collection','interpretation.main','annotation.main','recruitment.main','revenue']:
            page.evaluate('window.setScope',scope);multi.click();expect(page.get_by_role('option',name='演示客户部人员（customer_demo）',exact=True)).to_be_visible();expect(page.get_by_role('option',name='演示销售部人员（sales_demo）',exact=True)).to_be_visible();page.keyboard.press('Escape');page.wait_for_timeout(250)
        page.reload();settings.get_by_text('客户部／销售部设置',exact=True).click();panel=settings.locator('.finance-manager-department-settings')
        expect(panel.locator('.el-form-item').filter(has_text='笔译 · 财务主表')).to_contain_text('仅客户部')
        expect(panel.locator('.el-form-item').filter(has_text='口译 · 发票开具')).to_contain_text('仅销售部')
        choose('笔译 · 财务主表','仅销售部');settings.get_by_role('button',name='关闭窗口',exact=True).click()
        page.get_by_role('button',name='继续编辑',exact=True).click();expect(settings).to_be_visible()
        assert page.evaluate("JSON.parse(localStorage.getItem('finance-manager-departments:department-demo'))['translation.main']")=='customer'
        panel.get_by_role('button',name='恢复默认',exact=True).click();panel.get_by_role('button',name='保存人员范围',exact=True).click();settings.get_by_role('button',name='关闭窗口',exact=True).click()
        multi.click();expect(page.get_by_role('option',name='演示销售部人员（sales_demo）',exact=True)).to_be_visible()
        assert not errors,errors;browser.close()
    print('PASS: 四类窗口默认两部门、独立设置、保存前不生效、缓存隔离、实时同步、刷新回显、恢复默认及两种人员选择器')

if __name__=='__main__':run()
