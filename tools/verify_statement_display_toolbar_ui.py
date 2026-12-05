"""真实显示设置/账单公共组件、四类工具栏与个人收款选择；全部模拟接口。"""
import json,re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1];BASE='http://127.0.0.1:4179'


def run():
    compiled=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode()
    def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',compiled).group(1))
    prefix='<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref,reactive,defineComponent} from '+dep('vue')+';import {createRouter,createWebHistory} from '+dep('vue-router')+';'
    suffix=".use(createRouter({history:createWebHistory(),routes:[{path:'/statement-display-test',component:{render:()=>null}}]})).mount('#app')</script>"
    out=ROOT/'frontend/public/help/20261204';out.mkdir(parents=True,exist_ok=True);errors=[]
    def api(route):
        path=urlsplit(route.request.url).path
        if path.endswith('/statement-options'):result={'items':[{'id':'bank','name':'演示个人银行','available':True},{'id':'wallet','name':'演示微信','available':True},{'id':'cash','name':'现金','available':True}]}
        elif '/statement-workspace/project/' in path:result={'client_id':'c1','client_name':'演示客户','revision':0,'candidates':[],'documents':[],'history':[],'pending':[]}
        elif path.endswith('/translation-statement-workspaces/c1'):result={'client_id':'c1','client_name':'演示客户','revision':0,'capabilities':{'edit_content':True},'payload':{'boards':[],'tasks':{},'version':1},'documents':[],'history':[]}
        else:result={'items':[],'total':0,'documents':[],'pending':[],'exists':False,'direct_generated':False,'preview_generated':False}
        route.fulfill(json=result)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        def page_for(html):
            page=browser.new_page(viewport={'width':1500,'height':1100});page.set_default_timeout(15000)
            page.add_init_script("localStorage.setItem('user_id','display-ui-test');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:write']));")
            page.route(BASE+'/statement-display-test',lambda r:r.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',api);page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/statement-display-test');return page
        display=prefix+'''import Settings from '/src/components/common/StatementDisplaySettings.vue';import Paper from '/src/components/common/CustomerStatementPaper.vue';import {useStatementDisplayOptions} from '/src/composables/useStatementDisplayOptions.js';import {statementPresentation} from '/src/utils/statementPresentation.js';
const module=ref('translation');window.module=module;
const original={company:'演示公司',title:'对账单',client_name:'演示完整客户',client_short_name:'演示简称',sub_client_name:'演示子客户',statement_number:'DEMO-NO-001',month:'2026-11',issue_date:'2026-12-04',tax_included:true,private_settings_available:true,settings:{bank_name:'演示公司银行',account_name:'演示公司账户',account_number:'COMPANY-001'},rows:[{order_no:'DEMO-001',received_date:'2026-11-01',project_name:'演示项目',language_pair:'中英',quantity:10,basis:'字',unit_price:'0.2',subtotal:'2.00',currency:'CNY',unit_label:'含税',remarks:'演示说明'}],totals:{CNY:'2.00'},pending:[]};
const Demo=defineComponent({props:['client'],setup(props){const options=useStatementDisplayOptions(()=>module.value,()=>props.client);return()=>h('section',{'data-client':props.client,style:'padding:20px'},[h('h3','客户 '+props.client),h(Settings,{modelValue:options,module:module.value,'onUpdate:modelValue':value=>Object.assign(options,value)}),h(Paper,{statement:{...statementPresentation({...original,module:module.value},options.clientNameMode,options.subClientDisplay),hidden_columns:options.hiddenColumns}})])}});
createApp({setup(){return()=>h('main',[h(Demo,{client:'A'}),h(Demo,{client:'B'})])}})'''+suffix
        page=page_for(display)
        labels={'对账单编号':'DEMO-NO-001','账单月份':'账单月份：','含税／不含税':'含税','账单日期':'账单日期：','收款账户信息':'COMPANY-001'}
        for module in ['translation','interpretation','annotation','recruitment']:
            page.evaluate('value=>window.module.value=value',module);a=page.locator('[data-client=A]');b=page.locator('[data-client=B]');paper=a.locator('.statement-paper');a.get_by_role('button',name='显示设置',exact=True).click();pop=page.locator('.statement-display-settings:visible')
            combo=pop.get_by_role('combobox',name='客户名称显示',exact=True);combo.locator('xpath=ancestor::div[contains(@class,"el-select__wrapper")][1]').click();expect(page.get_by_role('option',name='不显示',exact=True)).to_be_visible();page.get_by_role('option',name='不显示',exact=True).click()
            expect(paper).not_to_contain_text('演示完整客户');expect(paper).to_contain_text('演示子客户');expect(b.locator('.statement-paper')).to_contain_text('演示完整客户')
            for label,text in labels.items():
                pop.get_by_text(label,exact=True).click();expect(paper).not_to_contain_text(text);expect(b.locator('.statement-paper')).to_contain_text(text)
            if module=='translation':page.screenshot(path=str(out/'statement-information-display-settings.png'))
            pop.get_by_role('button',name='关闭',exact=True).click();expect(paper).to_contain_text('CNY 2.00')
        page.reload();a=page.locator('[data-client=A]');expect(a.locator('.statement-paper')).not_to_contain_text('COMPANY-001');page.close()

        chooser=prefix+'''import Paper from '/src/components/common/CustomerStatementPaper.vue';
createApp({setup(){const s=reactive('''+json.dumps({'company':'演示公司','title':'对账单','client_name':'演示客户','month':'2026-11','issue_date':'2026-12-04','tax_included':False,'private_settings_available':True,'settings':{'bank_name':'公司银行不可显示','account_name':'公司账户','account_number':'COMPANY-SECRET'},'rows':[],'totals':{},'pending':[]},ensure_ascii=False)+''');return()=>h(Paper,{statement:s,canChoosePaymentAccount:true,'onCollection-account':choice=>{s.collection_account_choice=choice;s.personal_collection_account=choice==='bank'?{kind:'bank',name:'演示个人银行',bank_name:'个人银行',account_name:'演示个人',account_number:'PERSONAL-001'}:choice==='cash'?{kind:'cash',name:'现金'}:{kind:'wallet',name:'演示微信',image:'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII='}}})}})'''+suffix
        page=page_for(chooser);paper=page.locator('.statement-paper');expect(paper).not_to_contain_text('COMPANY-SECRET')
        for index,(name,text) in enumerate([('演示个人银行','PERSONAL-001'),('演示微信','演示微信'),('现金','收款方式：现金')]):
            page.get_by_role('button',name='请选择个人收款信息' if index==0 else '更换个人收款信息',exact=True).click();page.get_by_role('combobox',name='个人收款信息',exact=True).locator('xpath=ancestor::div[contains(@class,"el-select__wrapper")][1]').click();page.get_by_role('option',name=name,exact=True).click();expect(paper).to_contain_text(text);expect(paper).not_to_contain_text('COMPANY-SECRET');page.screenshot(path=str(out/('statement-personal-'+['bank','wallet','cash'][index]+'.png')))
        page.close()

        translation=prefix+'''import Workspace from '/src/components/common/CustomerStatementWorkspace.vue';let changed;createApp({setup(){return()=>h(Workspace,{clientId:'c1',billingMonth:'2026-11',projectSelection:()=>['p1'],projectPreview:async()=>changed({orderIds:['p1']})},{'client-actions':()=>h('div',{class:'customer-statement-actions'},['查看历史对账单','合并月份','移至无需'].map(name=>h('button',name))),'customer-projects':scope=>{changed=scope.previewChanged;return h('div','演示项目列表')}})}})'''+suffix
        page=page_for(translation);page.locator('.customer-projects-panel>summary').click();toolbar=page.locator('.project-month-toolbar');expect(toolbar).to_contain_text('查看历史对账单');expect(toolbar).to_contain_text('移至无需');form=page.locator('.workspace-generation');preview=form.get_by_role('button',name='对账单预览',exact=True);generate=form.get_by_role('button',name='生成对账单',exact=True);expect(preview).to_be_visible();assert preview.bounding_box()['x']<generate.bounding_box()['x'];preview.click();expect(form.get_by_role('button',name='按预览生成',exact=True)).to_be_visible();page.screenshot(path=str(out/'statement-toolbar-placement-translation.png'));page.close()
        for module in ['interpretation','annotation','recruitment']:
            html=prefix+"import Workspace from '/src/components/common/InterpretationStatementDialog.vue';createApp({setup(){return()=>h(Workspace,{modelValue:true,embedded:true,projectId:'p1',module:"+json.dumps(module)+",initialMode:'individual',initialMonths:['2026-11']},{'client-actions':()=>h('button','移至无需对账单')})}})"+suffix
            page=page_for(html);page.locator('.oral-customer-projects>summary').click();toolbar=page.locator('.project-month-toolbar');expect(toolbar).to_contain_text('查看历史对账单');expect(toolbar).to_contain_text('合并月份');expect(toolbar).to_contain_text('移至无需对账单');form=page.locator('.oral-customer-projects form');preview=form.get_by_role('button',name='对账单预览',exact=True);generate=form.get_by_role('button',name='生成对账单',exact=True);expect(preview).to_be_visible();assert preview.bounding_box()['x']<generate.bounding_box()['x'];page.screenshot(path=str(out/f'statement-toolbar-placement-{module}.png'));page.close()
        browser.close();assert not errors,errors
    print('PASS: 四类显示选项独立及客户隔离，客户名称不显示；个人银行/截图/现金；四类工具栏位置与预览回调。')


if __name__=='__main__':run()
