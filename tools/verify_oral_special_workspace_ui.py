"""口译特殊结算真实窗口联调；业务接口全部使用演示数据。"""
import json,re
from copy import deepcopy
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'
code=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',code).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;import Dialog from '/src/components/common/InterpretationStatementDialog.vue';createApp({setup(){const opened=ref(true);return()=>h('div',[h('button',{onClick:()=>opened.value=true},'重新打开演示窗口'),h(Dialog,{modelValue:opened.value,'onUpdate:modelValue':value=>opened.value=value,projectId:'p1',initialMode:'special',initialMonths:['2026-11'],query:{only_mine:false},projects:[{id:'p1',client_id:'c1',order_no:'IP-DEMO-001',billing_month:'2026-11',settlement_mode:'special'}]})])}}).use(createRouter({history:createWebHistory(),routes:[{path:'/oral-special-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
project=dict(id='p1',client_id='c1',order_no='IP-DEMO-001',project_name='口译特殊结算演示',billing_month='2026-11',settlement_mode='special',project_status='ended',ready=True,revision=1,directions=[],pricing_mode='fixed',payload={'settlement':{'payment_method':'special','tax_basis':'incl_tax','pricing_mode':'fixed','invoice_required':True},'rates':[]},billing_totals={'CNY':'100.00'},totals_incl_tax={'CNY':'100.00'},totals_excl_tax={},received_totals={},payment_difference={})
line=dict(line_id='l1',root_id='p1',order_no='IP-DEMO-001',project_name='口译特殊结算演示',received_date='2026-11-20',language_pair='中文 ↔ 英语',basis='天',quantity='1',unit_size='1',unit_price='100',unit_label='含税',currency='CNY',subtotal='100.00',remarks='演示备注')
board=dict(id='b1',name='2026-11 特殊结算演示',number='IB-DEMO-001',status='active',mode='special',months=['2026-11'],removed_projects=[],statement=dict(module='interpretation',company='演示公司',title='口译对账单',client_name='演示客户',month='2026-11',months=['2026-11'],statement_number='IB-DEMO-001',issue_date='2026-12-06',tax_included=True,private_settings_available=False,collection_company_choices=True,settings={},rows=[line],totals={'CNY':'100.00'},pending=[]))
state=dict(client_id='c1',client_name='演示客户',revision=1,mode='special',documents=[board],candidates=[project],pending=[],history=[],private_settings_editable=False)
errors=[];writes=[]
def api(route):
 path=urlsplit(route.request.url).path
 if path.endswith('/statement-workspace/project/p1'):
  if route.request.method=='POST':
   body=route.request.post_data_json;writes.append(body)
   if body['action']=='edit_document':
    for item in body['data'].get('rows',[]):line.update(item['fields'])
    fields=body['data'].get('fields',{});board['name']=fields.get('name',board['name'])
   elif body['action']=='set_special_invoice':board['invoice']=body['data']
   state['revision']+=1
  data=state
 elif path.endswith('/special-invoice-documents'):data={'items':[dict(client_id='c1',project_id='p1',board_id='b1',revision=state['revision'],name=board['name'],statement=board['statement'],project_ids=['p1'],totals={'CNY':'100.00'},subject_key='guangzhou',invoice_required=True,invoice=board.get('invoice',{}))]}
 elif '/special-invoice-originals/' in path:data={'items':[]}
 elif '/statement-payments/' in path:data={'revision':1,'totals':{'CNY':'100.00'},'registration':{'confirmation':{'is_paid':False},'payments':[]}}
 elif path.endswith('/project/p1'):data=project
 elif path.endswith('/page'):data={'items':[project],'total':1}
 else:data={'items':[],'total':0,'users':[],'documents':[]}
 route.fulfill(json=data)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1600,'height':1100});page.set_default_timeout(15000)
 page.add_init_script("localStorage.setItem('user_id','special-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:read','finance:write']));")
 page.route(BASE+'/api/**',api);page.route(BASE+'/oral-special-check',lambda r:r.fulfill(content_type='text/html',body=html));page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/oral-special-check')
 dialog=page.locator('.business-special-settlement-dialog:visible')
 expect(dialog).to_be_visible();original=dialog.bounding_box();header=dialog.locator('.el-dialog__header').first.bounding_box()
 page.mouse.move(header['x']+650,header['y']+24);page.mouse.down();page.mouse.move(header['x']+680,header['y']+40,steps=8);page.mouse.up()
 moved=dialog.bounding_box();assert abs(moved['x']-original['x'])>10
 page.mouse.move(header['x']+680,header['y']+40);page.mouse.down();page.mouse.move(-800,-600,steps=8);page.mouse.up()
 limited=dialog.bounding_box();assert limited['x']>=-1 and limited['y']>=-1
 dialog.get_by_role('button',name='关闭',exact=True).click();expect(dialog).not_to_be_visible();page.get_by_role('button',name='重新打开演示窗口',exact=True).click();expect(dialog).to_be_visible();restored=dialog.bounding_box();assert abs(restored['x']-original['x'])<2 and abs(restored['y']-original['y'])<2

 expect(dialog.get_by_role('tab',name='特殊结算',exact=True)).to_be_visible();expect(dialog.get_by_role('tab',name='特殊结算发票',exact=True)).to_be_visible()
 dialog.get_by_role('button',name='导出 / 打印 ▾',exact=True).click();expect(page.get_by_role('menuitem',name='全部下载 PDF',exact=True)).to_be_visible();expect(page.get_by_role('menuitem',name='全部打印',exact=True)).to_be_visible();dialog.locator('.special-heading strong').click()
 page.screenshot(path=str(ROOT/'frontend/public/help/20261206/oral-special-workspace.png'),animations='disabled')
 dialog.get_by_role('button',name='放大编辑',exact=True).click();editor=page.locator('.statement-inline-editor:visible');expect(editor).to_be_visible()
 page.screenshot(path=str(ROOT/'frontend/public/help/20261206/oral-special-inline-editor.png'),animations='disabled')
 editor.get_by_role('textbox',name='IP-DEMO-001 项目名称',exact=True).fill('演示单内名称修改')
 editor.get_by_role('button',name='保存修改并记录…',exact=True).click();page.locator('.el-message-box:visible').get_by_role('button',name='确认并记录',exact=True).click();expect(editor).not_to_be_visible();assert writes[-1]['action']=='edit_document'
 dialog.get_by_role('tab',name='特殊结算发票',exact=True).click();expect(dialog.get_by_role('columnheader',name='对账单金额',exact=True)).to_be_visible()
 page.screenshot(path=str(ROOT/'frontend/public/help/20261206/oral-special-invoices.png'),animations='disabled')
 dialog.get_by_role('button',name='开具',exact=True).click();invoice=page.locator('.special-statement-invoice-editor:visible');expect(invoice).to_be_visible()
 page.screenshot(path=str(ROOT/'frontend/public/help/20261206/oral-special-invoice-editor.png'),animations='disabled')
 invoice.get_by_role('button',name='保存发票',exact=True).click();expect(invoice).not_to_be_visible();assert writes[-1]['action']=='set_special_invoice' and writes[-1]['board_id']=='b1'
 dialog.get_by_role('button',name=re.compile('客户经理：')).click();manager=page.get_by_role('dialog',name='客户经理筛选',exact=True);expect(manager.get_by_text('不指定人（全部订单）',exact=True)).to_be_visible();manager.get_by_role('button',name='取消',exact=True).click()
 assert not errors,errors
 browser.close()
print('PASS: 特殊结算双页签、共用放大编辑保存、单据级发票保存、批量导出与经理筛选；全部模拟接口')
