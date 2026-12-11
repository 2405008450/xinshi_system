"""Invoice lifecycle UI with mock APIs only; captures reusable help screenshots."""
import json,re
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,quote
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000';OUT=ROOT/'frontend/public/help/20261211'
FILE_ID='11111111-1111-4111-8111-111111111111'
FILE_REF='screenshot://'+FILE_ID+'#'+'a'*64
AT='2026-12-11T10:30:00+08:00'


def fixtures(module):
    operator={'id':'receiver','name':'演示开票人','at':AT}
    cycles=[{'number':1,'invoice_status':'voided','request_number':'IR-261210-001','proofs':'第一轮原发票.pdf','adjustment':'void','adjustment_number':'IV-261211-001','adjustment_by':operator,'issued_by':operator,'issued_at':'2026-11-30T09:00:00+08:00'},
        {'number':2,'invoice_status':'red_credited','request_number':'IR-261211-001','proofs':'第二轮原发票.pdf','red_proofs':'第二轮红冲发票.pdf','adjustment':'red','adjustment_number':'RI-261211-001','adjustment_by':operator,'issued_by':operator,'issued_at':AT},
        {'number':3,'invoice_status':'reissued_red:2','request_number':'IR-261211-002','proofs':'第三轮原发票.pdf','issued_by':operator,'issued_at':AT}]
    events=[{'id':str(i),'kind':kind,'name':operator['name'],'at':AT,'request_number':number} for i,(kind,number) in enumerate([('issue_requested','IR-261210-001'),('invoice_issued','IR-261210-001'),('invoice_voided','IV-261211-001'),('issue_requested','IR-261211-001'),('invoice_red_credited','RI-261211-001'),('issue_requested','IR-261211-002'),('invoice_issued','IR-261211-002')])]
    units=[]
    for i,status in enumerate(('issued','voided','reissued_red:2')):
        project={'id':f'p{i}','order_no':f'DEMO-{i+1}','client_id':f'c{i}','client_short_name':f'演示客户{i+1}','project_name':'演示项目','pricing_mode':'metric','payment_method':'individual'}
        invoice={'invoice_status':status,'proofs':'演示原发票.pdf','request_number':f'IR-261211-00{i+1}','cycles':deepcopy(cycles if i==2 else cycles[:1]),'events':deepcopy(events),'customer_sent':False}
        units.append({'id':f'u{i}','client_id':f'c{i}','client_short_name':project['client_short_name'],'ledger_kind':'project','ledger_label':project['project_name'],'ledger_root_ids':[project['id']],'audit_projects':[project],'ledger_amounts':{'CNY':'840.00'},'invoice_required':True,'invoice_version':'a'*64,'unit_invoice':invoice})
    scope={'module':module,'client_id':'c0','unit_id':'u0','project_ids':['p0'],'label':'演示结算单元','amounts':{'CNY':'840.00'}}
    selected={'scope':scope,'cycle':1,'client_name':'演示客户','invoice_status':'issued','issued_at':'2026-11-30T09:00:00+08:00','invoice':{'proofs':'演示原发票.pdf'},'issuer_snapshot':{'subject':{'name':'演示深圳公司','party':{'title':'演示开票公司','tax_number':'DEMO-TAX'}},'invoice_type':'电子专用发票','tax_rate':3,'note':'本轮开票说明（演示）','project':{'client_party':{'title':'演示客户公司','tax_number':'DEMO-BUYER'}}},'recipients':[{'id':'receiver','name':'演示开票人'}]}
    snapshot={'module':module,'kind':'void','units':[selected],'recipients':selected['recipients'],'confirm_required':True}
    request={'id':'adjustment-demo','request_number':'RI-261211-003','kind':'red','revision':1,'sender':'演示发送人','created_at':AT,'recipients':['receiver'],'snapshot':deepcopy(snapshot),'note':'红冲需求说明','receipts':{},'completed':None,'is_recipient':True,'is_sender':False}
    return units,snapshot,request


def run():
    OUT.mkdir(parents=True,exist_ok=True)
    source=urlopen(BASE+'/src/components/common/FinanceInvoiceWorkspace.vue',timeout=20).read().decode()
    vue=json.dumps(re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1))
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge')
        for module in ('translation','interpretation','annotation','recruitment'):
            units,snapshot,request=fixtures(module);writes=[];errors=[]
            def api(route):
                path=urlsplit(route.request.url).path;method=route.request.method;params=parse_qs(urlsplit(route.request.url).query)
                if path.endswith('/settlement-units/'+module):value={'items':units}
                elif path.endswith('/request-number'):value={'request_number':params.get('prefix',['IR'])[0]+'-261211-003'}
                elif path.endswith('/invoice-lifecycle/preview'):
                    value=deepcopy(snapshot);value['kind']=route.request.post_data_json['kind'];value['confirm_required']=value['kind']=='void'
                elif path.endswith('/invoice-lifecycle/requests'):
                    body=route.request.post_data_json;writes.append(body);assert body['cross_month_confirmed']
                    value={**deepcopy(request),'kind':body['kind'],'request_number':body['request_number'],'is_recipient':False,'is_sender':True,'snapshot':deepcopy(snapshot)}
                elif path.endswith('/invoice-lifecycle/requests/adjustment-demo'):
                    if method=='POST':
                        body=route.request.post_data_json;writes.append(body);request['revision']+=1
                        if body['action']=='receive':request['receipts']={'receiver':{'name':'演示开票人','at':AT}}
                        else:request.update(completed={'name':'演示开票人','at':AT},result_files={'u0':'演示原发票.pdf\n'+body['proofs']['u0']})
                    value=deepcopy(request)
                elif path.endswith('/editor-screenshots/invoice-pdf'):value={'reference':FILE_REF}
                elif '/editor-screenshots/'+FILE_ID in path:
                    route.fulfill(body=b'%PDF-1.4\n%demo',content_type='application/pdf',headers={'x-editor-attachment-name':quote('演示红冲发票.pdf')});return
                else:value={'items':[],'allowed':False,'ready':True}
                route.fulfill(json=value)
            ctx=browser.new_context(viewport={'width':2200,'height':1200})
            ctx.add_init_script("localStorage.setItem('user_id','receiver');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write']))")
            ctx.route(BASE+'/api/**',api)
            def show(component,props):
                html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';import Component from COMPONENT;createApp({render:()=>h(Component,PROPS)}).use(ElementPlus).mount('#app')</script>'''.replace('from VUE','from '+vue).replace('from COMPONENT','from '+json.dumps('/src/components/common/'+component+'.vue')).replace('Component,PROPS','Component,'+json.dumps(props))
                ctx.route(BASE+'/invoice-life-ui',lambda route:route.fulfill(content_type='text/html',body=html))
                page=ctx.new_page();page.on('pageerror',lambda error:errors.append(str(error)));page.goto(BASE+'/invoice-life-ui');return page
            page=show('FinanceInvoiceWorkspace',{'modelValue':True,'module':module})
            table=page.locator('.finance-audit-table');expect(table).to_be_visible()
            expect(table).to_contain_text('开票需求编号');expect(table).to_contain_text('IR-261211-003')
            page.locator('.invoice-status-select').click();page.get_by_role('option',name='红冲后再开',exact=True).click()
            expect(table.locator('tbody tr')).to_have_count(1)
            table.get_by_role('button',name='红冲后再开（2）',exact=True).click()
            history=page.locator('.invoice-lifecycle-dialog');expect(history).to_contain_text('IV-261211-001');expect(history).to_contain_text('RI-261211-001')
            if module=='translation':
                initial=history.bounding_box();handle=history.locator('.app-window-drag-strip').bounding_box()
                page.mouse.move(handle['x']+40,handle['y']+4);page.mouse.down();page.mouse.move(handle['x']+140,handle['y']+44,steps=8);page.mouse.up()
                assert history.bounding_box()['x']>initial['x']+50
                page.mouse.move(handle['x']+140,handle['y']+44);page.mouse.down();page.mouse.move(-2000,-2000,steps=8);page.mouse.up()
                assert history.bounding_box()['x']>=-1 and history.bounding_box()['y']>=-1
                history.get_by_role('button',name='关闭',exact=True).click();table.get_by_role('button',name='红冲后再开（2）',exact=True).click()
                assert abs(history.bounding_box()['x']-initial['x'])<3
            page.screenshot(path=str(OUT/f'invoice-{module}-timeline.png'),animations='disabled')
            history.get_by_role('button',name='查看发票存储框',exact=True).click()
            expect(history.locator('.invoice-cycle')).to_have_count(3);expect(history.locator('.invoice-cycle').nth(1)).to_contain_text('第二轮红冲发票.pdf')
            page.screenshot(path=str(OUT/f'invoice-{module}-cycles.png'),animations='disabled')
            history.get_by_role('button',name='关闭',exact=True).click();page.get_by_role('button',name='重置',exact=True).first.click()
            table.locator('tbody .el-checkbox').first.click()
            page.get_by_role('button',name='作废与红冲',exact=True).click()
            dialog=page.locator('.invoice-adjustment-dialog');expect(dialog).to_contain_text('IV-261211-003')
            assert dialog.locator('details[open]').count()==0
            dialog.get_by_text('开票主体资料',exact=True).click();expect(dialog).to_contain_text('演示深圳公司')
            page.screenshot(path=str(OUT/f'invoice-{module}-void-request.png'),animations='disabled')
            dialog.get_by_role('button',name='发送作废需求',exact=True).click()
            expect(page.get_by_role('dialog',name='跨月作废确认')).to_be_visible()
            page.get_by_role('button',name='确认发送',exact=True).click()
            expect(dialog).to_contain_text('发送人：演示发送人')
            assert writes[-1]['request_number'].startswith('IV-') and writes[-1]['cross_month_confirmed']
            page.close()
            request['snapshot']['kind']='red';request['snapshot']['confirm_required']=False
            page=show('InvoiceAdjustmentDialog',{'requestId':'adjustment-demo','module':module})
            dialog=page.locator('.invoice-adjustment-dialog');expect(dialog).to_contain_text('RI-261211-003')
            dialog.get_by_role('button',name='需求收到回执',exact=True).click()
            expect(dialog.get_by_role('button',name='确认已红冲',exact=True)).to_be_visible()
            dialog.locator('input[type=file]').first.set_input_files({'name':'演示红冲发票.pdf','mimeType':'application/pdf','buffer':b'%PDF-1.4\n%demo'})
            expect(dialog.get_by_role('button',name='确认已红冲',exact=True)).to_be_enabled()
            page.screenshot(path=str(OUT/f'invoice-{module}-red-upload.png'),animations='disabled')
            dialog.get_by_role('button',name='确认已红冲',exact=True).click()
            expect(dialog).to_contain_text('执行人：演示开票人')
            assert FILE_REF in writes[-1]['proofs']['u0']
            page.set_viewport_size({'width':800,'height':650})
            expect(dialog.locator('.el-dialog__footer')).to_be_in_viewport()
            bounds=dialog.bounding_box()
            assert bounds['x']>=-1 and bounds['x']+bounds['width']<=801
            assert bounds['y']+bounds['height']<=651
            assert not errors,errors
            ctx.close()
        browser.close()
    print('四类发票：编号列、重开次数筛选、流程弹窗、多轮存储框、跨月确认、回执及红冲PDF上传通过；16张界面截图')


if __name__=='__main__':run()
