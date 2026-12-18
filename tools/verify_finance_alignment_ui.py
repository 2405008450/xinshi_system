"""财务显示隔离、账单预览及导出、内嵌客户项目状态筛选。所有接口模拟。"""
import json,re,sys
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1]

def run(display_only=False):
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

        paper_source=urlopen(BASE+'/src/components/common/CustomerStatementPaper.vue',timeout=30).read().decode()
        amounts=re.search(r'from ["\']([^"\']*/financeAmountDisplay\.js[^"\']*)',paper_source).group(1)
        display=prefix+'''import Settings from '/src/components/common/StatementDisplaySettings.vue';import {useStatementDisplayOptions} from '/src/composables/useStatementDisplayOptions.js';
import Paper from '/src/components/common/CustomerStatementPaper.vue';
import EditableCell from '/src/components/common/StatementEditableCell.vue';
import {saveClientAmountSettings} from '/src/utils/financeAmountDisplay.js';
const module=ref('translation');window.module=module;window.saveClient=saveClientAmountSettings;
const oldKey='statement-display:finance-alignment:translation:client:A';
if(!localStorage.getItem(oldKey))localStorage.setItem(oldKey,JSON.stringify({amountDigits:{subtotal:4}}));
const statement={rows:[{order_no:'demo',currency:'CNY',unit_price:'1.5',subtotal:'9.65'}],totals:{CNY:'9.65'},pending:[],settings:{},month:'2026-12'};
const Demo=defineComponent({props:['client'],setup(props){
 const options=useStatementDisplayOptions(()=>module.value,()=>props.client);
 return ()=>h('section',{'data-client':props.client},[
  h('h3','客户 '+props.client),
  h(Settings,{modelValue:options,module:module.value,'onUpdate:modelValue':value=>Object.assign(options,value)}),
  h('pre',JSON.stringify(options)),
  h(Paper,{clientId:props.client,statement:{...statement,module:module.value}}),
  h(EditableCell,{digits:0,label:'单价试填',modelValue:'1.50001','onUpdate:modelValue':v=>window.edited=v})
 ])
}});
createApp({setup(){return ()=>h('main',[h(Demo,{client:'A'}),h(Demo,{client:'B'})])}})'''+mount
        page=new_page(display.replace('/src/utils/financeAmountDisplay.js',amounts));page.goto(BASE+'/finance-alignment-test')
        for module in ['translation','interpretation','annotation','recruitment']:
            page.evaluate('value=>window.module.value=value',module)
            a=page.locator('[data-client=A]');b=page.locator('[data-client=B]')
            a.get_by_role('button',name='显示设置',exact=True).click()
            pop=page.locator('.statement-display-settings:visible')
            pop.get_by_text('备注',exact=True).click()
            expect(pop.get_by_role('combobox',name='小计小数位数',exact=True)).to_have_count(0)
            expect(a.locator('pre')).to_contain_text('"hiddenColumns":["remarks"]')
            expect(b.locator('pre')).to_contain_text('"hiddenColumns":[]')
            expect(a.locator('tbody')).to_contain_text('CNY 9.6500')
            expect(b.locator('tbody')).not_to_contain_text('CNY 9.6500')
            a.get_by_role('heading',name='客户 A',exact=True).click()
            expect(pop).to_have_count(0)
        assert page.evaluate("JSON.parse(localStorage.getItem('statement-display:finance-alignment:translation:client:A')).amountDigits") == {'subtotal':4}
        page.evaluate("saveClient('A',{unit_price:0,subtotal:6,total:1})")
        expect(a.locator('tbody')).to_contain_text('CNY 2')
        expect(a.locator('tbody')).to_contain_text('CNY 9.650000')
        expect(a.locator('tfoot')).to_contain_text('CNY 9.7')
        expect(b.locator('tfoot')).to_contain_text('CNY 9.65')
        cell=a.get_by_role('textbox',name='单价试填',exact=True)
        expect(cell).to_have_value('2')
        cell.focus();expect(cell).to_have_value('1.50001')
        cell.blur();expect(cell).to_have_value('2')
        assert page.evaluate('window.edited===undefined')
        page.reload();expect(a.locator('tbody')).to_contain_text('CNY 9.650000')
        page.screenshot(path=str(out/'client-display-isolation.png'));page.close()

        # 在实际工作区核对预览、拖出文件及修改位数后旧文件失效。所有导出请求由模拟接口接收。
        for module in ['translation','interpretation','annotation','recruitment']:
            exports=[]
            row=dict(root_id='p1',line_id='l1',order_no='demo',currency='CNY',unit_price='1.50',
                     subtotal='9.65',task_ids=['p1'],project_name='演示项目',language_pair='中译英')
            paper=dict(module=module,client_name='客户 A',month='2026-12',months=['2026-12'],
                       rows=[row],totals={'CNY':'9.65'},pending=[],settings={},total_decimals=2)
            board=dict(id='demo',name='测试账单',status='active',months=paper['months'],
                       billing_months=paper['months'],statement=paper,removed_projects=[])
            state=dict(client_id='A',client_name='客户 A',revision=1,candidates=[],documents=[board],
                       pending=[],history=[],pending_tasks=[],payload={'boards':[board],'tasks':{},'roots':{}})
            def workspace_api(route):
                url=urlsplit(route.request.url)
                if url.path.endswith(('/excel','/pdf','/export/demo')):
                    exports.append(parse_qs(url.query))
                    return route.fulfill(body=b'file',content_type='application/octet-stream')
                if url.path.endswith(('/translation-statement-workspaces/A','/statement-workspace/project/p1')):
                    return route.fulfill(json=state)
                route.fulfill(json={'items':[],'total':0,'exists':False,'documents':[],'pending':[]})
            component='CustomerStatementWorkspace' if module=='translation' else 'InterpretationStatementDialog'
            props=({'clientId':'A','billingMonth':'2026-12'} if module=='translation' else
                   {'module':module,'modelValue':True,'embedded':True,'projectId':'p1','initialMonths':['2026-12']})
            html=(prefix+f"import Workspace from '/src/components/common/{component}.vue';"
                  +f"import {{saveClientAmountSettings}} from {json.dumps(amounts)};"
                  +"window.saveClient=saveClientAmountSettings;saveClientAmountSettings('A',{unit_price:0,subtotal:6,total:1});"
                  +"createApp({render:()=>h(Workspace,"+json.dumps(props)+")})"+mount)
            page=new_page(html,workspace_api);page.goto(BASE+'/finance-alignment-test')
            if module!='translation':
                page.locator('.oral-customer-projects > summary').click()
            assert not errors,(module,errors)
            canvas=page.locator('[data-statement-board="demo"]')
            expect(canvas.locator('.statement-paper tbody')).to_contain_text('CNY 9.650000')
            expect(canvas.locator('.statement-paper tfoot')).to_contain_text('CNY 9.7')
            for filetype in ('Excel','PDF'):
                if filetype=='PDF':
                    canvas.locator('.statement-file-export .el-select__wrapper').click()
                    page.get_by_role('option',name='PDF',exact=True).click()
                    expect(canvas.locator('.statement-file')).to_have_count(0)
                canvas.get_by_role('button',name='准备拖出文件',exact=True).click()
                expect(canvas.locator('.statement-file')).to_be_visible()
                expect(canvas.locator('.statement-file')).to_contain_text('.pdf' if filetype=='PDF' else '.xlsx')
                for key,digits in [('unit_price',0),('subtotal',6),('total',1),('amount',1)]:
                    assert exports[-1][key+'_decimals']==[str(digits)],(module,exports)
            page.evaluate("saveClient('B',{total:3})")
            expect(canvas.locator('.statement-file')).to_be_visible()
            page.evaluate("saveClient('A',{total:3})")
            expect(canvas.locator('.statement-file')).to_have_count(0)
            expect(canvas.locator('.statement-paper tfoot')).to_contain_text('CNY 9.650')
            page.close()
        if display_only:
            browser.close()
            assert not errors,errors
            print('PASS: four-module client display isolation, legacy preferences, statement exports and file invalidation')
            return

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
                    candidates=[row]
                    if module=='interpretation' and uid=='p1':
                        candidates.append(project('p3','c1','cancelled'))
                    result={'client_id':row['client_id'],'client_name':row['client_name'],'revision':0,'candidates':candidates,'documents':[],'history':[],'pending':[]}
                else:result={'items':[],'total':0}
                route.fulfill(json=result)
            html=prefix+"import Workspace from '/src/components/common/BusinessStatementWorkspace.vue';createApp({setup(){return ()=>h(Workspace,{modelValue:true,query:{month:'2026-12'},module:"+json.dumps(module)+"})}})"+mount
            page=new_page(html,api);page.goto(BASE+'/finance-alignment-test')
            expect(page.get_by_text(re.compile('客户列表已加载，账单生成进度暂未核对'))).to_be_visible()
            expect(page.locator('.statement-client-title')).to_have_count(2)
            progress_failure[0]=False
            page.get_by_role('button',name='重新核对账单进度',exact=True).click()
            expect(page.get_by_role('button',name='重新核对账单进度',exact=True)).to_have_count(0)
            page.locator('.statement-client-title').first.click()
            embedded=page.locator('.statement-inline-scope .statement-embedded').first
            expect(embedded).to_be_visible()
            embedded.locator('.oral-customer-projects summary').click()
            table=embedded.locator('.statement-project-finance')
            expect(table).to_contain_text('客户单价');expect(table).to_contain_text('总价／项目计费金额')
            if module=='interpretation':
                expect(table).to_contain_text('项目p1')
                expect(table).to_contain_text('项目p3')
                combo=embedded.get_by_role('combobox',name='客户项目状态',exact=True)
                combo.locator('xpath=ancestor::div[contains(@class,"el-select__wrapper")][1]').click()
                page.get_by_role('option',name='已取消',exact=True).click()
                page.keyboard.press('Escape')
                expect(table).not_to_contain_text('项目p1')
                expect(table).to_contain_text('项目p3')
                embedded.get_by_role('button',name='重置',exact=True).click()
                expect(table).to_contain_text('项目p1')
                expect(table).to_contain_text('项目p3')
            else:
                expect(table).to_contain_text('子订单／子编号')
            assert page.locator('.el-overlay-dialog:visible').count()==1,'客户工作区应在原窗口内展开'
            page.screenshot(path=str(out/f'{module}-statement-inline.png'))
            page.close()
        browser.close()
        assert not errors,errors
    print('PASS: four-module client display isolation and exports; three inline workspaces; client project status filter and reset; progress failure recovery')

if __name__=='__main__':run('--display-only' in sys.argv)
