"""财务显示隔离、客户内嵌对账、四状态筛选及三块布局；所有接口模拟。"""
import json,re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]

def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    prefix='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref,reactive,defineComponent} from VUE;import {createRouter,createWebHistory} from ROUTER;'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
    mount=".use(createRouter({history:createWebHistory(),routes:[{path:'/finance-alignment-test',component:{render:()=>null}}]})).mount('#app')</script>"
    out=ROOT/'tmp/finance-alignment';out.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        errors=[]
        def new_page(html,api=None):
            page=browser.new_page(viewport={'width':1500,'height':1100});page.set_default_timeout(15000)
            page.add_init_script("localStorage.setItem('user_id','finance-alignment');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:write']))")
            page.route(BASE+'/finance-alignment-test',lambda r:r.fulfill(content_type='text/html',body=html))
            page.route(BASE+'/api/**',api or (lambda r:r.fulfill(json={'items':[],'total':0})))
            page.on('pageerror',lambda e:errors.append(e.stack));return page

        display=prefix+'''import Settings from '/src/components/common/StatementDisplaySettings.vue';import {useStatementDisplayOptions} from '/src/composables/useStatementDisplayOptions.js';
const module=ref('translation');window.module=module;
const Demo=defineComponent({props:['client'],setup(props){const options=useStatementDisplayOptions(()=>module.value,()=>props.client);return ()=>h('section',{'data-client':props.client},[h('h3','客户 '+props.client),h(Settings,{modelValue:options,module:module.value,'onUpdate:modelValue':value=>Object.assign(options,value)}),h('pre',JSON.stringify(options))])}});
createApp({setup(){return ()=>h('main',[h(Demo,{client:'A'}),h(Demo,{client:'B'})])}})'''+mount
        page=new_page(display);page.goto(BASE+'/finance-alignment-test')
        for module in ['translation','interpretation','annotation','recruitment']:
            page.evaluate('value=>window.module.value=value',module)
            a=page.locator('[data-client=A]');b=page.locator('[data-client=B]')
            a.get_by_role('button',name='显示设置',exact=True).click()
            pop=page.locator('.statement-display-settings:visible')
            pop.get_by_text('备注',exact=True).click()
            combo=pop.get_by_role('combobox',name='小计小数位数',exact=True)
            combo.locator('xpath=ancestor::div[contains(@class,"el-select__wrapper")][1]').click()
            page.get_by_role('option',name='4位',exact=True).click()
            expect(a.locator('pre')).to_contain_text('"hiddenColumns":["remarks"]')
            expect(a.locator('pre')).to_contain_text('"subtotal":4')
            expect(b.locator('pre')).to_contain_text('"hiddenColumns":[]')
            expect(b.locator('pre')).to_contain_text('"amountDigits":{}')
            pop.get_by_role('button',name='关闭',exact=True).click()
        page.reload();expect(page.locator('[data-client=A] pre')).to_contain_text('"subtotal":4')
        page.screenshot(path=str(out/'client-display-isolation.png'));page.close()

        for module in ['interpretation','annotation','recruitment']:
            model={'rates':[],'fixed_totals':[],'adjusted_totals':[],'settlement_adjustments':[],'has_overtime':False,'explanation':'内部说明',
                   'settlement':{'billing_month':'2026-12','payment_method':'individual','tax_basis':'incl_tax','pricing_mode':'time','statement_required':True,'invoice_required':False,'payments':[]}}
            def project(uid,client,status):return {'id':uid,'module':module,'order_no':'IP-261201-'+uid,'project_name':'项目'+uid,'client_id':client,'client_name':'客户'+client,'client_short_name':'客户'+client,'project_status':status,'billing_month':'2026-12','settlement_mode':'individual','ready':True,'revision':0,'payload':model,'billing_totals':{'CNY':'100'},'totals_incl_tax':{'CNY':'100'},'children':[]}
            rows=[project('p1','c1','ended'),project('p2','c2','cancelled')]
            progress_failure=[True]
            def api(route):
                path=urlsplit(route.request.url).path
                if path.endswith('/page'):result={'items':rows,'total':2}
                elif path.endswith('/progress'):
                    if progress_failure[0]:route.fulfill(status=500,json={'detail':'演示进度失败'});return
                    result={'documents':[]}
                elif '/statement-workspace/project/' in path:
                    uid=path.rsplit('/',1)[-1];row=next(item for item in rows if item['id']==uid)
                    result={'client_id':row['client_id'],'client_name':row['client_name'],'revision':0,'candidates':[row],'documents':[],'history':[],'pending':[]}
                else:result={'items':[],'total':0}
                route.fulfill(json=result)
            html=prefix+"import Workspace from '/src/components/common/BusinessStatementWorkspace.vue';createApp({setup(){return ()=>h(Workspace,{modelValue:true,module:"+json.dumps(module)+"})}})"+mount
            page=new_page(html,api);page.goto(BASE+'/finance-alignment-test')
            expect(page.get_by_text(re.compile('客户列表已加载，账单生成进度暂未核对'))).to_be_visible()
            expect(page.locator('.statement-client-title')).to_have_count(1 if module=='interpretation' else 2)
            if module=='interpretation':
                combo=page.get_by_role('combobox',name='对账单项目状态',exact=True)
                combo.locator('xpath=ancestor::div[contains(@class,"el-select__wrapper")][1]').click()
                page.get_by_role('option',name='已取消',exact=True).click()
                page.keyboard.press('Escape')
                expect(page.locator('.statement-client-title')).to_have_count(2)
                page.get_by_role('button',name='重置',exact=True).click()
                expect(page.locator('.statement-client-title')).to_have_count(1)
            progress_failure[0]=False
            page.get_by_role('button',name='重新核对账单进度',exact=True).click()
            expect(page.get_by_role('button',name='重新核对账单进度',exact=True)).to_have_count(0)
            page.locator('.statement-client-title').first.click()
            embedded=page.locator('.statement-inline-scope .statement-embedded').first
            expect(embedded).to_be_visible()
            embedded.locator('.oral-customer-projects summary').click()
            table=embedded.locator('.statement-project-finance')
            expect(table).to_contain_text('单价／工作量');expect(table).to_contain_text('含税总价')
            expect(table).to_contain_text('子订单／子编号')
            assert page.locator('.el-overlay-dialog:visible').count()==1,'客户工作区应在原窗口内展开'
            page.screenshot(path=str(out/f'{module}-statement-inline.png'))
            page.close()
        browser.close()
        assert not errors,errors
    print('PASS: four-module client display isolation; three inline workspaces; four-state defaults/manual override; progress failure recovery')

if __name__=='__main__':run()
