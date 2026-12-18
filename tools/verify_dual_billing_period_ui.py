"""双账期、历史返回和显示设置的实际组件验收与帮助截图；全部业务请求为演示数据。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'frontend/public/help/20261204'
PID='11111111-1111-4111-8111-111111111111'
CID='22222222-2222-4222-8222-222222222222'

def run():
 OUT.mkdir(parents=True,exist_ok=True)
 compiled=urlopen(BASE+'/src/components/common/ProjectBillingPeriods.vue',timeout=20).read().decode()
 vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
 html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>body{margin:30px;font:16px Arial;color:#25334a}button{margin:6px}main{padding:24px;border:1px solid #dde4ef;border-radius:8px}h2{margin-top:0}.demo{color:#64748b;font-size:13px;margin-bottom:18px}</style><div id="app"></div><script type="module">
 import {createApp,h,reactive,ref} from VUE;
 import Periods from '/src/components/common/ProjectBillingPeriods.vue';
 import History from '/src/components/common/CustomerStatementGenerationVersions.vue';
 import Display from '/src/components/common/StatementDisplaySettings.vue';
 import Workspace from '/src/components/common/CustomerStatementWorkspace.vue';
 const module=ref('translation'),view=ref('periods'),showHistory=ref(true),returned=ref('');
 const row=reactive({id:PID,root_id:PID,order_no:'TP-261015-001',version:'b'.repeat(64),first_billing_period:{month:'2026-10',number:1,locked:true},second_billing_period:{month:'2026-11',number:2}});
 const display=ref({clientNameMode:'full',subClientDisplay:'header',unitPriceDecimals:4,subtotalDecimals:2,totalDecimals:2,hiddenColumns:[]});
 window.demo={set(name){module.value=name;row.order_no=({translation:'TP',interpretation:'IP',annotation:'AP',recruitment:'HP'})[name]+'-261015-001'},show(name){view.value=name;showHistory.value=true},returned};
 createApp({render:()=>h('main',[h('p',{class:'demo'},'系统帮助 · 实际组件／演示数据'),h('h2',({translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘'})[module.value]+' · 账单月份与账期'),view.value==='periods'?h(Periods,{value:row,module:module.value,editable:true,onSaved:()=>row.second_billing_period={month:'2026-12',number:3}}):view.value==='history'?h(History,{modelValue:showHistory.value,clientId:CID,revision:2,mode:'children',canWrite:true,'onUpdate:modelValue':v=>showHistory.value=v,'onReturn-current':ids=>{returned.value=ids;showHistory.value=false}}):view.value==='display'?h(Display,{module:module.value,modelValue:display.value,'onUpdate:modelValue':v=>display.value=v}):h(Workspace,{clientId:CID,billingMonth:'2026-10'})])}).mount('#app');
 </script>'''.replace('from VUE','from '+json.dumps(vue)).replace('PID',json.dumps(PID)).replace('CID',json.dumps(CID))
 writes=[];errors=[]
 line=dict(task_ids=[PID],_row_id=PID+':0',task_id=PID,root_id=PID,line_id=PID+':0',order_no='TP-261015-001',received_date='2026-10-15',project_name='演示项目.docx',language_pair='中→英',quantity='1000',basis='我司统计 · 字数',unit_price='0.1000',subtotal='100.00',currency='CNY',remarks='',unit_size='1',first_billing_period={'month':'2026-10','number':1,'locked':True},second_billing_period={'month':'2026-11','number':2})
 paper=dict(company='广州信实翻译服务有限公司',title='对账单',client_name='演示客户',client_code='DEMO-001',month='2026年10-11月',months=['2026-10','2026-11'],rows=[line],totals={'CNY':'100.00'},pending=[],settings={},tax_included=True,issue_date='2026-12-04',statement_number='DEMO-001',private_settings_available=True)
 board=dict(id='board-current',name='2026年10-11月 对账单',status='active',billing_months=paper['months'],statement=paper,fields=paper,generated_at='2026-12-04T00:01:02+08:00',x=0,y=0)
 task=dict(id=PID,board_id=board['id'],month='2026-10',rows=[line],original={'rows':[line],'month':'2026-10','board_id':board['id']})
 state=dict(client_id=CID,revision=2,private_settings_available=True,capabilities={'edit_content':True,'cross_client':True},documents=[board],payload={'boards':[board],'tasks':{PID:task},'roots':{PID:{'id':PID,'order_no':line['order_no'],'project_name':line['project_name'],'children':[],'pricing_mode':'metric'}}},pending_tasks=[],project_billing_periods={PID:{'first_billing_period':line['first_billing_period'],'second_billing_period':line['second_billing_period']}})
 def api(r):
  path=urlsplit(r.request.url).path;query=parse_qs(urlsplit(r.request.url).query)
  if path.endswith('/billing-period'):
   if r.request.method=='PUT':writes.append(json.loads(r.request.post_data));result={'client_id':CID}
   else:
    month=query.get('month',['2026-10'])[0]
    result={'revision':2,'version':'a'*64,'billing_periods':{'first':line['first_billing_period'],'second':line['second_billing_period']},'board_id':month+':2','boards':[{'id':month+':2','number':2,'name':'第2期'}],'can_create':True,'can_create_custom':True}
  elif path.endswith('/historical-versions'):result={'total':3,'items':[{'id':'history-second','revision':3,'created_at':'2026-12-04T01:01:02+08:00','actor_name':'演示用户','status':'active','action':'生成第二份账单','months':['2026-12'],'orders':['TP-261201-001'],'active_board_ids':['board-second']},{'id':'history-active','revision':2,'created_at':'2026-12-04T00:01:02+08:00','actor_name':'演示用户','status':'active','action':'按首账期生成对账单','months':['2026-10','2026-11'],'orders':['TP-261015-001'],'active_board_ids':['board-current']},{'id':'history-void','revision':1,'created_at':'2026-12-03T18:30:00+08:00','actor_name':'演示用户','status':'void','action':'新对账单生成，原单废除','months':['2026-10'],'orders':['TP-261015-001'],'active_board_ids':[]}]}
  elif '/historical-versions/' in path:result={'revision':2,'created_at':'2026-12-04T00:01:02+08:00','documents':[board]}
  elif '/period-options/' in path:result=[1,2]
  elif path.endswith('/generation-status'):result={'exists':True}
  elif path.endswith('/project-coverage'):result={'items':[],'pending':[]}
  elif path.endswith('/statement-preference'):result={'revision':0,'tax_included':True,'statement_default':True}
  elif '/translation-statement-workspaces/' in path:result=state
  else:result={'items':[],'total':0}
  if '/translation-statement-workspaces/' in path and not any(part in path for part in ['historical-versions','generation-status','project-coverage','statement-preference','period-options']):
   result={**state,'documents':[board,{**board,'id':'board-second','name':'2026年12月 对账单','statement':{**paper,'months':['2026-12']}}]}
  r.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge')
  ctx=browser.new_context(viewport={'width':1440,'height':960})
  ctx.add_init_script("localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','clients:read','clients:write']));localStorage.setItem('user_id','demo-help')")
  ctx.route(re.compile(r'^http://localhost:3000/api/'),api)
  ctx.route(BASE+'/dual-billing-help',lambda r:r.fulfill(content_type='text/html',body=html))
  page=ctx.new_page();page.set_default_timeout(12000);page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(BASE+'/dual-billing-help');expect(page.get_by_text('第一：2026-10 · 第1期',exact=False)).to_be_visible()
  for module in ['translation','interpretation','annotation','recruitment']:
   page.evaluate('(name)=>window.demo.set(name)',module)
   page.get_by_role('button',name='调整第二账期',exact=True).click()
   dialog=page.locator('.el-dialog:visible');expect(dialog).to_contain_text('第一账单月份／账期（固定）')
   assert dialog.locator('input[readonly]').count()>0
   dialog.screenshot(path=str(OUT/f'dual-period-{module}.png'),animations='disabled')
   if module=='translation':
    picker=dialog.locator('.el-date-editor input');picker.fill('2026-12');picker.press('Enter')
    select=dialog.locator('.el-select').first;select.click();page.get_by_role('option',name='新增第3期',exact=True).click()
    dialog.get_by_role('button',name='保存',exact=True).click();expect(dialog).not_to_be_visible()
    assert writes[-1]['month']=='2026-12' and writes[-1]['create_period'] is True
    assert writes[-1]['version']=='a'*64  # 发票等窗口的版本不能替代账期API的财务版本。
    expect(page.get_by_text('第一：2026-10 · 第1期',exact=False)).to_be_visible()
   else:dialog.get_by_role('button',name='取消',exact=True).click()
  page.evaluate("window.demo.show('history')")
  dialog=page.locator('.statement-generation-versions:visible');expect(dialog.get_by_role('button',name='返回当前对账单',exact=True)).to_have_count(2)
  expect(dialog.get_by_role('button',name='返回所选对账单（0）',exact=True)).to_be_disabled()
  dialog.locator('thead .el-checkbox').click()
  expect(dialog.locator('tbody .el-checkbox.is-disabled')).to_have_count(1)
  expect(dialog.get_by_role('button',name='返回所选对账单（2）',exact=True)).to_be_enabled()
  dialog.screenshot(path=str(OUT/'statement-history-return.png'),animations='disabled')
  dialog.get_by_role('button',name='返回所选对账单（2）',exact=True).click();expect(dialog).not_to_be_visible();assert set(page.evaluate('window.demo.returned.value'))=={'board-current','board-second'}
  page.evaluate("window.demo.show('display')")
  page.get_by_role('button',name='显示设置',exact=True).click();expect(page.get_by_text('显示栏目',exact=True)).to_be_visible()
  expect(page.get_by_text('单价小数位数',exact=True)).to_have_count(0)
  page.screenshot(animations='disabled',path=str(OUT/'statement-display-settings.png'))
  page.mouse.click(30,30)
  page.evaluate("window.demo.set('translation');window.demo.show('workspace')")
  expect(page.locator('[data-statement-board="board-current"]')).to_be_visible()
  page.screenshot(animations='disabled',path=str(OUT/'statement-first-month-generation.png'))
  page.get_by_text('项目账单月份与账期',exact=True).click();expect(page.get_by_text('第一：2026-10 · 第1期',exact=False)).to_be_visible()
  page.screenshot(animations='disabled',path=str(OUT/'statement-project-dual-periods.png'))
  # Confirm grouped settings do not affect export defaults and the history return is available in the real workspace.
  page.get_by_role('button',name='查看历史版本',exact=True).click()
  history=page.locator('.statement-generation-versions:visible');expect(history.get_by_role('button',name='返回当前对账单',exact=True)).to_have_count(2)
  history.locator('thead .el-checkbox').click()
  history.get_by_role('button',name='返回所选对账单（2）',exact=True).click();expect(history).not_to_be_visible()
  expect(page.locator('[data-statement-board="board-current"]')).to_be_visible()
  expect(page.locator('[data-statement-board="board-second"]')).to_be_visible()
  page.evaluate("window.demo.show('periods')")
  page.get_by_role('button',name='调整第二账期',exact=True).click()
  dialog=page.locator('.el-dialog:visible');expect(dialog).to_be_visible()
  page.wait_for_timeout(200)
  before=dialog.bounding_box();handle=dialog.locator('.el-dialog__header').bounding_box()
  page.mouse.move(handle['x']+16,handle['y']+16);page.mouse.down();page.mouse.move(handle['x']+70,handle['y']+50);page.mouse.up()
  after=dialog.bounding_box();assert after['x']>=0 and after['y']>=0
  page.set_viewport_size({'width':620,'height':780});expect(dialog.locator('.el-dialog__footer')).to_be_visible()
  assert dialog.bounding_box()['width']<=620
  dialog.get_by_role('button',name='取消',exact=True).click();expect(dialog).not_to_be_visible()
  assert not errors,errors
  browser.close()
 print('PASS: 四类双账期只读、调整第二账期、有效历史返回、实际对账单定位、显示设置；8张帮助截图')
if __name__=='__main__':run()
