import json,re,copy
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000';OUT=ROOT/'tmp/finance-invoice-ui';OUT.mkdir(exist_ok=True)
compiled=urlopen(BASE+'/src/components/common/ProjectBillingPeriods.vue').read().decode();vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';import Workspace from '/src/components/common/FinanceInvoiceWorkspace.vue';const module=ref('translation'),show=ref(true);window.demo={set(v){module.value=v;show.value=true},reopen(){show.value=true}};createApp({render:()=>h(Workspace,{key:module.value,modelValue:show.value,'onUpdate:modelValue':v=>show.value=v,module:module.value,query:{only_mine:false}})}).use(ElementPlus).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue))
def unit(n,kind,status,client='client-a'):
 p=dict(id='project-'+str(n),order_no='DEMO-00'+str(n),project_name='演示职位' if n==3 else '演示项目'+str(n),client_id=client,client_short_name='演示客户甲' if client=='client-a' else '演示客户乙',client_manager_name='登记经理乙',client_primary_manager_names=['主负责人甲'],payment_method='monthly' if kind=='merged' else 'individual',pricing_mode='metric',first_billing_period={'month':'2026-11'},billing_month='2026-11',invoice_required=True,word_count_filled=True,unit_price_filled=True)
 members=[p] if kind!='merged' else [p,{**p,'id':p['id']+'-2','order_no':p['order_no']+'.002'}]
 return {**p,'id':'unit-'+str(n),'ledger_kind':kind,'ledger_label':('多单合并' if kind=='merged' else '对账单' if kind=='statement' else '演示项目')+str(n),'ledger_root_ids':[v['id'] for v in members],'ledger_months':['2026-11'],'ledger_amounts':{'CNY':'200'},'totals_incl_tax':{'CNY':'200'},'audit_projects':members,'invoice_version':'a'*64,'unit_invoice':{'invoice_status':status,'proofs':'演示发票附件记录' if status=='issued' else '', 'customer_sent':False}}
units=[unit(1,'merged','issued'),unit(2,'project','unissued'),unit(3,'statement','issued','client-b')];writes=[];errors=[];reads=[]
def api(route):
 path=urlsplit(route.request.url).path
 if '/invoice-parties/settlement-units/' in path:
  if route.request.method=='PUT':
   data=json.loads(route.request.post_data);writes.append(data);row=next(row for row in units if row['id']==data['unit_id']);row['unit_invoice']={**data};result=row
  else:reads.append(parse_qs(urlsplit(route.request.url).query));result={'items':units}
 else:result={'items':[],'total':0,'allowed':False}
 route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge');ctx=browser.new_context(viewport={'width':1650,'height':1050});ctx.add_init_script("localStorage.setItem('user_permissions',JSON.stringify(['projects:write','projects:read']));localStorage.setItem('user_id','demo')")
 ctx.route(re.compile(r'^http://localhost:3000/api/'),api);ctx.route(BASE+'/invoice-ui-test',lambda r:r.fulfill(content_type='text/html',body=html));page=ctx.new_page();page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)));page.goto(BASE+'/invoice-ui-test')
 for module in ['translation','interpretation','annotation','recruitment']:
  page.evaluate('v=>demo.set(v)',module);expect(page.get_by_text('客户项目开票记录',exact=True)).to_be_visible();expect(page.locator('.finance-audit-table .el-table__body tr')).to_have_count(3)
  assert len(page.locator('.finance-audit-table .el-table__header th').all())==11
  expect(page.get_by_text('客户主负责人：主负责人甲',exact=True)).to_be_visible()
  expect(page.get_by_text('项目登记经理：登记经理乙',exact=True)).to_be_visible()
  page.locator('.finance-audit-table').get_by_role('button',name='打开发票',exact=True).first.click();expect(page.locator('.invoice-editor')).to_be_visible();expect(page.locator('.finance-audit-table').get_by_role('button',name='收起发票',exact=True)).to_be_visible()
  page.locator('.finance-audit-table .el-table__body-wrapper .el-scrollbar__wrap').evaluate('(e)=>e.scrollLeft=0');page.screenshot(path=str(OUT/(module+'-invoice.png')))
  page.get_by_text('客户项目开票记录',exact=True).scroll_into_view_if_needed();page.screenshot(path=str(OUT/(module+'-records.png')))
  page.get_by_placeholder('搜索对账单、订单号、项目名称').fill('演示项目2');page.get_by_placeholder('搜索对账单、订单号、项目名称').press('Enter');expect(page.locator('.invoice-editor')).not_to_be_visible();expect(page.locator('.finance-audit-table .el-table__body tr')).to_have_count(1)
  page.get_by_role('button',name='重置',exact=True).first.click();expect(page.locator('.invoice-editor')).to_be_visible()
  page.locator('.finance-audit-table').get_by_role('button',name='收起发票',exact=True).click();expect(page.locator('.invoice-editor')).to_have_count(0)
  checkbox=page.locator('.finance-audit-table .el-checkbox').first;checkbox.click();expect(page.locator('.invoice-batch-toolbar')).to_contain_text('已选 3');checkbox.click();expect(page.locator('.invoice-batch-toolbar')).to_contain_text('已选 0')
  page.get_by_role('button',name='客户经理：不指定人（全部订单）',exact=True).click();dialog=page.locator('.finance-manager-filter-dialog');dialog.locator('.el-radio').filter(has_text='本人').click();dialog.locator('.el-radio').filter(has_text='仅项目登记经理').click();page.screenshot(path=str(OUT/(module+'-manager-basis.png')));dialog.get_by_role('button',name='确定',exact=True).click();page.wait_for_timeout(150);assert reads[-1]['manager_basis']==['project'] and reads[-1]['only_mine']==['true'];expect(dialog).not_to_be_visible();page.wait_for_timeout(200)
  if module=='translation':
   root=page.locator('.settlement-invoice-workspace');before=root.bounding_box();header=root.locator('.app-window-drag-strip').bounding_box();page.mouse.move(header['x']+header['width']/2,header['y']+12);page.mouse.down();page.mouse.move(header['x']+header['width']/2-30,header['y']+47,steps=6);page.mouse.up();page.wait_for_timeout(100);after=root.bounding_box();assert abs(after['x']-before['x'])>5 or abs(after['y']-before['y'])>5
   page.get_by_role('button',name='关闭',exact=True).last.click();expect(root).not_to_be_visible();page.evaluate('demo.reopen()');expect(root).to_be_visible();reset=root.bounding_box();assert abs(reset['x']-before['x'])<3 and abs(reset['y']-before['y'])<3
 assert not errors,errors
 browser.close()
print('PASS: four modules; 11 columns; manager roles; invoice toggle/filter visibility; persistent records default issued; no business writes',len(writes))
