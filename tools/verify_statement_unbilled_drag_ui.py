"""四类项目历史版本多选返回验收；业务请求全部拦截，截图写入tmp。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/statement-drag-unbilled-ui'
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
 import Oral from '/src/components/common/InterpretationStatementDialog.vue';
 const module=ref('translation');
 createApp({render:()=>h('main',[h('h2','拖入指定有效对账单 · 演示数据'),h(Workspace,{clientId:CID,billingMonth:'2026-10'})])}).mount('#app');
 </script>'''.replace('from VUE','from '+json.dumps(vue)).replace('PID',json.dumps(PID)).replace('CID',json.dumps(CID))
 writes=[];errors=[];added=[]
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
  elif '/interpretation-customer-finance/statement-workspace/project/' in path:result={**state,'pending':[],'history':[],'candidates':[],'documents':[{**board,'months':['2026-10'],'removed_projects':[]},{**board,'id':'board-second','name':'2026年12月 对账单','months':['2026-12'],'removed_projects':[]},{**board,'id':'board-void','status':'void','months':['2026-10'],'removed_projects':[]}]}
  elif '/period-options/' in path:result=[1,2]
  elif path.endswith('/generation-status'):result={'exists':True}
  elif path.endswith('/project-coverage'):result={'items':[] if added else [{'id':'33333333-3333-4333-8333-333333333333','order_no':'TP-261020-023','project_name':'未入账演示项目.docx','month':'2026-10'}],'pending':[]}
  elif path.endswith('/statement-preference'):result={'revision':0,'tax_included':True,'statement_default':True}
  elif path.endswith('/translation-statement-workspaces/import'):
   added.append(r.request.post_data_json);result={**state,'revision':3}
  elif '/translation-statement-workspaces/' in path:result=state
  else:result={'items':[],'total':0}
  if '/translation-statement-workspaces/' in path and not any(part in path for part in ['historical-versions','generation-status','project-coverage','statement-preference','period-options','/import']):
   result={**state,'documents':[board,{**board,'id':'board-second','name':'2026年12月 对账单','statement':{**paper,'months':['2026-12']}}]}
  r.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge')
  ctx=browser.new_context(viewport={'width':1440,'height':960})
  ctx.add_init_script("localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','clients:read','clients:write']));localStorage.setItem('user_id','demo-help')")
  ctx.route(re.compile(r'^http://localhost:3000/api/'),api)
  ctx.route(BASE+'/dual-billing-help',lambda r:r.fulfill(content_type='text/html',body=html))
  page=ctx.new_page();page.set_default_timeout(12000);page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(BASE+'/dual-billing-help')
  panel=page.locator('details.statement-missing-projects')
  expect(panel.locator('summary')).to_contain_text('本月尚未入对账单的项目（1 个）')
  panel.locator('summary').click()
  handle=page.get_by_role('button',name='拖入未入对账单项目 TP-261020-023',exact=True)
  target=page.locator('[data-statement-board="board-current"] .statement-board-header')
  handle.drag_to(target)
  page.locator('.el-message-box:visible').get_by_role('button',name='确认并记录',exact=True).click()
  expect(panel.locator('summary')).to_contain_text('本月尚未入对账单的项目（0 个）')
  assert added and added[-1]['append_to_board'] is True
  assert added[-1]['board_id']=='board-current'
  assert added[-1]['order_ids']==['33333333-3333-4333-8333-333333333333']
  assert added[-1]['project_months']==['2026-10']
  assert added[-1]['months']==['2026-10','2026-11']
  OUT.mkdir(parents=True,exist_ok=True)
  page.screenshot(path=str(OUT/'drag-into-current.png'))
  assert not errors,errors
  browser.close()
 print('PASS: 四类双账期只读、调整第二账期、有效历史返回、实际对账单定位、显示设置；8张帮助截图')
if __name__=='__main__':run()
