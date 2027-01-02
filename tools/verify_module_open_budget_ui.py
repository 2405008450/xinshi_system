"""隔离遍历路由模块：分别记录代码加载、可见内容和数据就绪耗时；禁止业务网络写入。"""
import argparse,json,re,sys,time
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
from window_performance_responses import ResponseFixtures
FIXTURES=ResponseFixtures()

sys.stdout.reconfigure(encoding='utf-8')
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'
EXCLUDED={'../views/project/AnnotationOfficePage.vue':'需要实际文档样本','../views/chat/ChatDesktopWindow.vue':'需要实际会话上下文','../views/project/translation/CustomerStatementPage.vue':'需要账单样本','../views/project/translation/SubOrderManagement.vue':'需要母订单样本','../layout/index.vue':'公共布局由真实模块入口覆盖'}

def mock_data(path,method='GET',query=None):
 if path=='/api/change-history':return {'items':[],'total':0,'resources':[],'ready':True,'content_search_available':True}
 if path=='/api/mail-settings/status':return {'configured':True,'mode':'test','detail':'隔离测试：仅模拟状态，不连接 SMTP'}
 if re.fullmatch(r'/api/business-finance/(annotation|recruitment|development)/page',path):return {'items':[],'total':0}
 if path=='/api/clients/project-manager-options':return []
 if path=='/api/departments':return {'items':[],'ready':True,'canManage':True}
 if path in ['/api/ai-subscriptions/api-endpoints','/api/ai-subscriptions/api-usage','/api/technical-development/tasks','/api/resource-development/days']:return {'items':[],'total':0,'enabled':True}
 if path.endswith('/technical-development/people'):return {'arrangers':[],'executors':[]}
 if path.endswith('/technical-development/incentives'):return {'people':[],'tasks':[],'totals':{},'enabled':True}
 if path.endswith('/talents/duplicate-review/groups'):return {'items':[],'total':0,'counts':{},'ready':True}
 if path.endswith('/data-analysis/customer-sources'):return {'total':0,'client_count':0,'sources':[],'periods':[],'undated_count':0}
 if path.endswith('/data-analysis/customer-sources/records'):return {'items':[],'total':0,'page':1}
 if path.endswith('/work-items/project-tasks'):return {'items':[],'total':0,'ready':True,'project_types':[]}
 if path.endswith('/meetings/my-tasks'):return {'items':[],'total':0}
 if path.endswith('/resource-development/options'):return {'options':[],'users':[],'languages':[],'user_id':'','is_admin':False,'can_write':False}
 if path.endswith('/monthly-shifts/weekly'):return {'week_start':(query or {}).get('week',['2026-12-07'])[0],'week_end':'2026-12-13','ready':True,'assignments':[],'departments':[],'shifts':[],'people':[],'revision':0,'sync_ready':False}
 if path.endswith('/business-numbers/reserve'):return {'token':'00000000-0000-4000-8000-000000000002','number':'PERF-261201-001'}
 if '/development-feedback' in path:return {'groups':[],'enabled':True,'access':{},'assignees':[]}
 if path.endswith('/auth/session'):return {'user_id':'00000000-0000-4000-8000-000000000001','username':'perf','full_name':'性能验收','roles':['admin'],'permissions':['*'],'can_manage_hr':True,'can_receive_incoming':True}
 if path.endswith('/access'):return {'can_enter':True,'can_resource':True,'can_manage':True}
 if path.endswith('/editor-context'):return {'work_categories':{},'common_types':[],'departments':[]}
 if path.endswith('/editor-drafts'):return {'payload':None,'revision':0}
 matched,value=FIXTURES.response(path,method)
 if matched:return value
 if re.search(r'/(page|list-page|search|versions)$',path):return {'items':[],'total':0} if not path.endswith('/versions') else []
 if re.search(r'(statistics|summary|settings|overview|unread|status|my-day|personal|shift-day|capabilities|/stats)',path):return {'items':[],'total':0,'count':0}
 return []

def main():
 global BASE
 parser=argparse.ArgumentParser();parser.add_argument('--limit',type=int);parser.add_argument('--filter',default='');parser.add_argument('--assert-budget',action='store_true');parser.add_argument('--production',action='store_true');parser.add_argument('--preload',action='store_true');parser.add_argument('--intent-ms',type=int);parser.add_argument('--open-create',action='store_true');parser.add_argument('--direct-mock-server',action='store_true');parser.add_argument('--base',default=BASE);parser.add_argument('--output',default='module-open-budget');args=parser.parse_args()
 BASE=args.base.rstrip('/')
 if args.direct_mock_server:
  if not args.production or urlparse(BASE).hostname not in ['localhost','127.0.0.1']:parser.error('仅允许本机隔离生产构建服务')
  health=json.loads(urlopen(BASE+'/api/__window_performance_fixture__',timeout=5).read())
  if health!={'isolated':True,'version':1}:parser.error('目标不是隔离模拟服务，拒绝访问业务接口')
 if args.preload and not args.production:parser.error('--preload 需配合 --production 使用生产验收入口')
 inventory=json.loads((ROOT/'tmp/window-performance-inventory.json').read_text(encoding='utf-8'))
 cases=[]
 for item in inventory['modules']:
  if item in EXCLUDED:continue
  path='/src/'+item.removeprefix('../').removeprefix('@/')
  if item.endswith('ProjectWorkspace.vue'):
   cases.extend((label,path,{'module':label},'/'+label+'-details') for label in ['translation','interpretation','recruitment'])
  elif item.endswith('FinanceWorkspace.vue'):
   cases.extend(('finance-'+label,path,{},'/finance-management/'+label) for label in ['translation','interpretation','annotation','recruitment','development'])
  else:cases.append((Path(item).stem,path,{}, {'AnnotationWorkspace':'/annotation-details','WorkDashboard':'/workbench'}.get(Path(item).stem,'/perf-module')))
 cases=[row for row in cases if args.filter.lower() in row[0].lower()]
 if args.limit:cases=cases[:args.limit]
 source=urlopen('http://localhost:3000/src/views/project/ProjectWorkspace.vue',timeout=30).read().decode() if not args.production else None
 dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1))
 html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app"></div><script type="module">
import {createApp,h,nextTick} from VUE;import {createRouter,createMemoryHistory} from ROUTER;
import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';import Action from '/src/components/common/TableActionButton.vue';
const p=new URLSearchParams(location.search),path=p.get('view'),props=JSON.parse(p.get('props')),route=p.get('route');
window.metrics={};window.openModule=async()=>{const started=performance.now();window.started=started;const {default:View}=await import(path);window.metrics.code_ms=performance.now()-started;
const router=createRouter({history:createMemoryHistory(),routes:[{path:route.startsWith('/finance-management/')?'/finance-management/:module':route,component:View}]});await router.push(route);await router.isReady();
window.perfApp=createApp({render:()=>h(View,props)}).use(router).component('AppForm',AppForm).component('DraggableFormDialog',Dialog).component('TableActionButton',Action);window.perfApp.mount('#app');
await nextTick();await new Promise(requestAnimationFrame);await new Promise(requestAnimationFrame);window.metrics.visible_ms=performance.now()-started;window.metrics.controls=document.querySelectorAll('#app input,#app button,#app th').length;window.metrics.ready=true;};
</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router')) if not args.production else ''
 results=[];output=ROOT/'tmp'/(args.output+'.json')
 def write_results(completed=False):
  output.write_text(json.dumps({'samples':results,'expected_samples':len(cases),'completed':completed,'excluded':EXCLUDED,'fixture':'native-http' if args.direct_mock_server else 'browser-routing','base':BASE},ensure_ascii=False,indent=2),encoding='utf-8')
 with sync_playwright() as p:
  browser=p.chromium.launch(channel='msedge')
  for label,view,props,route_path in cases:
   page=browser.new_page(viewport={'width':1440,'height':960});errors=[];calls=[];http_errors=[]
   page.set_default_timeout(10000)
   print('BEGIN '+label,flush=True)
   page.on('pageerror',lambda error:errors.append(str(error)))
   page.on('response',lambda response:http_errors.append(f'{response.status} {urlparse(response.url).path}') if response.url.startswith(BASE+'/api/') and response.status>=400 else None)
   def console(message):
    if message.type!='error':return
    if re.search(r'(TypeError|ReferenceError|RangeError|SyntaxError)',message.text):errors.append(message.text[:500])
    print('CONSOLE '+message.text[:400],flush=True)
   page.on('console',console)
   def failed(request):
    print('FAILED '+request.url+' '+str(request.failure),flush=True)
    if '/api/' in urlparse(request.url).path and 'ABORTED' not in str(request.failure).upper():http_errors.append(str(request.failure)+' '+urlparse(request.url).path)
   page.on('requestfailed',failed)
   page.add_init_script("localStorage.setItem('user_id','00000000-0000-4000-8000-000000000001');localStorage.setItem('user_roles','[\"admin\"]');localStorage.setItem('token','isolated-performance-token');localStorage.setItem('user_permissions','[\"*\"]')")
   page.add_init_script('''window.WebSocket=class extends EventTarget {
    static CONNECTING=0;static OPEN=1;static CLOSING=2;static CLOSED=3;readyState=0;
    constructor(url){super();this.url=String(url);queueMicrotask(()=>{if(this.readyState!==0)return;this.readyState=1;const event=new Event('open');this.dispatchEvent(event);this.onopen?.(event)})}
    send(){} close(){this.readyState=3;const event=new Event('close');this.dispatchEvent(event);this.onclose?.(event)}
   }''')
   page.add_init_script('''window.__apiPending=0;
    const tracked=url=>{try{const u=new URL(url,location.href);return u.origin===location.origin&&u.pathname.startsWith('/api/')}catch{return false}};
    const originalFetch=window.fetch;window.fetch=function(input,...args){const active=tracked(typeof input==='string'?input:input?.url||input?.href||String(input));if(active)window.__apiPending++;return originalFetch.call(this,input,...args).finally(()=>{if(active)window.__apiPending--})};
    const originalOpen=XMLHttpRequest.prototype.open,originalSend=XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open=function(method,url,...args){this.__tracked=tracked(url);return originalOpen.call(this,method,url,...args)};
    XMLHttpRequest.prototype.send=function(...args){let counted=!!this.__tracked;const done=()=>{if(counted){counted=false;window.__apiPending--}};if(counted){window.__apiPending++;this.addEventListener('loadend',done,{once:true})}try{return originalSend.apply(this,args)}catch(error){done();this.removeEventListener('loadend',done);throw error}};
   ''')
   def respond(request):
    url=urlparse(request.request.url);path=url.path;calls.append((request.request.method,path));request.fulfill(json=mock_data(path,request.request.method,parse_qs(url.query)))
   if args.direct_mock_server:
    page.on('request',lambda request:calls.append((request.method,urlparse(request.url).path)) if request.url.startswith(BASE+'/api/') else None)
   else:
    page.route(BASE+'/api/**',respond)
    page.route('**/ws/**',lambda request:request.abort())
   if not args.production:page.route(BASE+'/module-budget-test*',lambda request:request.fulfill(content_type='text/html',body=html))
   from urllib.parse import urlencode
   try:
    page.goto(BASE+('/tmp/window-performance.html?' if args.production else '/module-budget-test?')+urlencode({'view':view,'props':json.dumps(props),'route':route_path}),timeout=30000)
    page.wait_for_function('typeof window.openModule==="function"',timeout=15000)
    page.add_style_tag(content='html,body,#app{height:100%;margin:0}#app{display:flex;flex-direction:column;min-width:0;overflow:auto}#app>.project-workspace{flex:1;min-height:0}')
    page.evaluate("document.getElementById('app').classList.add('main-content')")
    preload_ms=None
    if args.preload:
     if args.intent_ms is None:preload_ms=page.evaluate('async()=>{const start=performance.now();await window.preloadModule();return performance.now()-start}')
    preload_requests=len(calls)
    page.evaluate('performance.clearResourceTimings()')
    request_started=time.perf_counter()
    scheduled=args.preload and args.intent_ms is not None
    if scheduled:
     page.evaluate('''delay=>{window.preloadStarted=performance.now();window.intentDeadline=window.preloadStarted+delay;window.preloadModule().then(()=>window.preloadDuration=performance.now()-window.preloadStarted);setTimeout(()=>void window.openModule(),delay)}''',max(0,args.intent_ms))
    else:page.evaluate('void window.openModule()')
    page.wait_for_function('window.metrics.ready',timeout=30000)
    print('VISIBLE '+label,flush=True)
    # 数据就绪单独计时，不能把仍被 loading 覆盖的空窗口算作完成。
    settled=page.evaluate('''async()=>{function pending(vnode){if(!vnode)return false;if(vnode.type?.__asyncLoader&&!vnode.type.__asyncResolved)return true;if(vnode.component&&pending(vnode.component.subTree))return true;return Array.isArray(vnode.children)&&vnode.children.some(pending)}const start=performance.now();const loading=()=>window.__apiPending>0||pending(window.perfApp._instance?.subTree||document.getElementById('app')._vnode?.component?.subTree)||[...document.querySelectorAll('#app .el-loading-mask')].some(el=>{const style=getComputedStyle(el);return el.getClientRects().length&&style.display!=='none'&&style.pointerEvents!=='none'});while(performance.now()-start<12000){await new Promise(r=>setTimeout(r,20));if(loading())continue;await new Promise(requestAnimationFrame);await new Promise(requestAnimationFrame);if(!loading())break}return {ready_ms:performance.now()-(window.intentDeadline??window.started),queue_delay_ms:Math.max(0,window.started-(window.intentDeadline??window.started)),loading:loading(),ready_controls:document.querySelectorAll('#app input,#app button,#app th').length}}''')
    request_to_ready_ms=max(0,(time.perf_counter()-request_started)*1000-(max(0,args.intent_ms) if scheduled else 0))
    if args.preload and args.intent_ms is not None:preload_ms=page.evaluate('window.preloadDuration??null')
    metric=page.evaluate('window.metrics');sample={'module':label,**metric,**settled,'request_to_ready_ms':request_to_ready_ms,'preloaded':args.preload,'intent_ms':args.intent_ms,'preload_ms':preload_ms,'preload_requests':preload_requests,'errors':errors,'requests':len(calls),'api_paths':sorted(set(path for _,path in calls))}
    sample['http_errors']=http_errors
    sample['data_errors']=page.evaluate("[...document.querySelectorAll('#app .el-alert--error')].filter(el=>el.getClientRects().length).map(el=>el.textContent.trim().slice(0,200))")
    sample['last_assets']=page.evaluate("performance.getEntriesByType('resource').filter(r=>r.name.includes('/assets/')&&r.responseEnd>=window.started).sort((a,b)=>b.responseEnd-a.responseEnd).slice(0,12).map(r=>({name:r.name.split('/').pop(),start_ms:r.startTime-window.started,duration_ms:r.duration,ended_ms:r.responseEnd-window.started}))")
    if args.open_create and not errors and not settled['loading']:
     launch=page.get_by_role('button',name=re.compile(r'^新增(?:.*)?(?:项目|客户|咨询|人才|译员|需求|设备|办公室|部门|岗位)$')).filter(visible=True)
     if launch.count() and launch.first.is_enabled():
      print('CREATE '+label,flush=True)
      try:
       launch.first.hover();page.wait_for_timeout(120)
       page.evaluate("document.addEventListener('click',()=>window.windowClickStarted=performance.now(),{once:true,capture:true})")
       launch.first.click()
       page.wait_for_function("[...document.querySelectorAll('.el-dialog')].some(el=>el.getClientRects().length&&[...el.querySelectorAll('.el-dialog__body input,.el-dialog__body textarea,.el-dialog__body select')].some(input=>input.getClientRects().length))",timeout=10000)
       sample['create_ms']=page.evaluate('''async()=>{function pending(vnode){if(!vnode)return false;if(vnode.type?.__asyncLoader&&!vnode.type.__asyncResolved)return true;if(vnode.component&&pending(vnode.component.subTree))return true;return Array.isArray(vnode.children)&&vnode.children.some(pending)}const start=performance.now();let busy=true;while(performance.now()-start<10000){busy=window.__apiPending>0||pending(window.perfApp._instance?.subTree||document.getElementById('app')._vnode?.component?.subTree)||[...document.querySelectorAll('.el-dialog .el-loading-mask')].some(el=>{const style=getComputedStyle(el);return el.getClientRects().length&&style.display!=='none'&&style.pointerEvents!=='none'});if(!busy)break;await new Promise(r=>setTimeout(r,20))}if(busy)throw new Error('新增表单仍在加载');await new Promise(requestAnimationFrame);await new Promise(requestAnimationFrame);return performance.now()-window.windowClickStarted}''')
      except Exception as error:sample['create_failure']=str(error)[:200]
      if label=='interpretation' and 'create_ms' in sample:
       try:
        price=page.get_by_role('button',name='价格与付款',exact=True).filter(visible=True).first
        price.hover();page.wait_for_timeout(120)
        page.evaluate("document.addEventListener('click',()=>window.pricingClickStarted=performance.now(),{once:true,capture:true})")
        price.click()
        page.locator('.interpretation-finance-dialog').filter(visible=True).wait_for()
        page.wait_for_function("[...document.querySelectorAll('.interpretation-finance-dialog .el-form')].some(el=>el.getClientRects().length)&&[...document.querySelectorAll('.interpretation-finance-dialog .el-dialog__body button,.interpretation-finance-dialog .el-dialog__body summary')].some(el=>el.getClientRects().length)")
        page.wait_for_function("![...document.querySelectorAll('.interpretation-finance-dialog .el-loading-mask')].some(el=>el.getClientRects().length&&getComputedStyle(el).pointerEvents!=='none')")
        sample['pricing_ms']=page.evaluate('''async()=>{function pending(v){return !!v&&(!!(v.type?.__asyncLoader&&!v.type.__asyncResolved)||pending(v.component?.subTree)||Array.isArray(v.children)&&v.children.some(pending))}const start=performance.now();while((window.__apiPending>0||pending(window.perfApp._instance?.subTree))&&performance.now()-start<10000)await new Promise(r=>setTimeout(r,20));if(window.__apiPending>0||pending(window.perfApp._instance?.subTree))throw new Error('价格窗口仍在加载');await new Promise(requestAnimationFrame);await new Promise(requestAnimationFrame);return performance.now()-window.pricingClickStarted}''')
        summary=page.locator('.interpretation-finance-dialog details summary').filter(visible=True)
        if summary.count():summary.first.click()
        page.screenshot(path=str(ROOT/'frontend/public/help/window-performance/interpretation-pricing.png'))
       except Exception as error:sample['pricing_failure']=str(error)[:200]
    if args.open_create and ('create_ms' in sample or 'pricing_ms' in sample):
     sample['form_errors']=page.evaluate("[...document.querySelectorAll('.el-dialog .el-alert--error')].filter(el=>el.getClientRects().length).map(el=>el.textContent.trim().slice(0,200))")
    results.append(sample)
   except Exception as error:results.append({'module':label,'failure':str(error)[:350],'errors':errors})
   print(json.dumps(results[-1],ensure_ascii=False),flush=True)
   write_results();page.close()
  browser.close()
 write_results(completed=True)
 if args.assert_budget:assert results and all(not r.get('errors') and not r.get('http_errors') and not r.get('data_errors') and not r.get('form_errors') and not r.get('failure') and not r.get('loading') and not r.get('create_failure') and not r.get('pricing_failure') and r['ready_ms']<1000 and r.get('create_ms',0)<1000 and r.get('pricing_ms',0)<1000 for r in results)
if __name__=='__main__':main()
