"""所有会话类型的唯一工具栏、报告入口和带入确认；所有 API 模拟。"""
import json,re
from urllib.request import urlopen
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
compiled=urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
errors=[]
with sync_playwright() as pw:
 browser=pw.chromium.launch(channel='msedge',headless=True)
 for kind,project_kind,blank in [('annotation','annotation',False),('translation','translation',False),('discussion','interpretation',False),('discussion',None,False),('direct',None,False),('annotation','annotation',True)]:
  context=browser.new_context(viewport={'width':1800,'height':1100},service_workers='block')
  context.add_init_script("localStorage.setItem('user_id','chat-report-qa');localStorage.setItem('user_permissions',JSON.stringify(['reports:read','projects:read']));")
  session={'key':kind+':test','projectId':'test','projectType':kind,'kind':kind,'title':'测试会话名称','subtitle':'AP-261129-001','starred':False,'pinned':False,'unread':1}
  html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>html,body,#app{height:100%;margin:0}</style><div id="app"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js';import Workspace from '/src/components/chat/ChatWorkspace.vue';const s=SESSION;const app=createApp({render:()=>h(Workspace,{active:true,maximized:true,narrow:false,sessions:[s],searchSessions:[s],projectId:s.projectId,projectType:s.kind,title:s.title,subtitle:s.subtitle,activeKey:s.key})});app.use(createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{render:()=>null}}]}));app.mount('#app');</script>'''.replace('VUE',json.dumps(vue)).replace('SESSION',json.dumps(session))
  def api(route):
   url=urlparse(route.request.url);params=parse_qs(url.query)
   if url.path.endswith('/work-report-context'):
    data={'project':{'id':'canonical','type':project_kind,'name':'真实关联项目','order_no':'IP-261129-001' if project_kind=='interpretation' else 'AP-261129-001','client_name':'真实客户名称'} if project_kind else None}
   elif url.path.endswith('/personal-folders'):data={'nodes':[],'revision':0}
   elif url.path.endswith('/chat/sessions'):data={'items':[session],'total':0}
   elif url.path.endswith('/daily-reports/preview'):data={'report_date':params['report_date'][0],'status':'draft','items':[]}
   elif url.path.endswith('/editor-context'):data={'user_name':'测试','departments':[]}
   elif url.path.endswith('/editor-drafts'):data={'payload':None,'revision':0}
   elif url.path.endswith('/editor-drafts/batch'):data=[{**entry,'revision':1} for entry in route.request.post_data_json['drafts']]
   else:data={'items':[],'total':0,'people':[],'departments':[]}
   route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))
  context.route(re.compile(r'^http://localhost:3000/api/'),api)
  context.route(BASE+'/chat-report-entry-check',lambda route:route.fulfill(content_type='text/html',body=html))
  page=context.new_page();page.on('pageerror',lambda err:errors.append(str(err)+'\n'+err.stack))
  page.goto(BASE+'/chat-report-entry-check')
  expect(page.locator('.chat-session-quick-actions:visible')).to_have_count(1)
  expect(page.get_by_role('button',name='置顶会话',exact=True)).to_have_count(1)
  expect(page.get_by_role('button',name='标为已读',exact=True)).to_have_count(1)
  expect(page.get_by_role('button',name='填写工作报告',exact=True)).to_have_count(1)
  page.get_by_role('button',name='填写工作报告',exact=True).click()
  prompt=page.get_by_role('dialog',name='工作报告填写方式',exact=True)
  expect(prompt).to_contain_text('订单号、项目名称和客户名称' if project_kind else '本会话名称')
  prompt.get_by_role('button',name='空白填写' if blank else '自动带入',exact=True).click()
  report=page.locator('.work-report-dialog:visible')
  expect(report).to_be_visible()
  if blank:expect(report.locator('[data-report-row]')).to_have_count(0)
  elif project_kind:
   expect(report.get_by_role('textbox',name='第1行客户名',exact=True)).to_have_value('真实客户名称')
   expect(report.locator('[data-report-row="0"] td').nth(3).locator('input')).to_have_value('真实关联项目')
  else:expect(report.get_by_role('textbox',name='第1行具体任务',exact=True)).to_have_value('测试会话名称')
  expect(report.locator('.report-project-picker:visible')).to_have_count(0)
  context.close()
 assert not errors,errors
 browser.close()
print('PASS: native projects, canonical discussion projects, ordinary discussion/direct, blank option, one tool group and one report button')
