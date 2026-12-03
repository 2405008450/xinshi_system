"""跨模块保留筛选、页签、页码、重置及退出清理；真实资源页面，全部API隔离。"""
import json,re
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://127.0.0.1:3000'
OUT=Path('frontend/public/help/20261203');OUT.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js',timeout=15).read().decode()).group(1)
router_module=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/router/index.js',timeout=15).read().decode()).group(1)
resource_source=urlopen(BASE+'/src/views/resource/ResourceDevelopment.vue',timeout=15).read().decode()
session_module=re.search(r'from ["\']([^"\']*/composables/useFilterSession\.js[^"\']*)',resource_source).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><style>body{margin:0;font-family:sans-serif}nav.check{display:flex;gap:12px;align-items:center;padding:16px;background:#f1f5f9}nav.check button{padding:10px 20px;border:1px solid #cbd5e1;background:white;border-radius:6px}main{padding:20px}.test-field{padding:12px;margin:10px}h2{font-size:20px}</style><div id="app"></div><script type="module">
import{createApp,h,ref,reactive,defineComponent,onMounted}from VUE;import{createRouter,createWebHistory,RouterView}from ROUTER;
import Resource from '/src/views/resource/ResourceDevelopment.vue';import{refreshIssueAccess}from '/src/composables/useResourceIssues.js';import{useFilterSession,useFilterSessionReset,installFilterSessions}from SESSION;import{rememberedModulePath,installModuleNavigationMemory}from '/src/utils/moduleNavigationMemory.js';import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
localStorage.setItem('user_id','filter-qa');localStorage.setItem('token','isolated-qa');localStorage.setItem('user_roles','["admin"]');localStorage.setItem('user_permissions','["*"]');await refreshIssueAccess(true);
const Other=defineComponent({setup(){const filters=reactive({keyword:'',manager:'self'}),page=ref(1);useFilterSession('comparison-query',{filters,page});const reset=useFilterSessionReset('comparison-query');return()=>h('section',[h('h2','笔译项目 · 筛选切换演示'),h('input',{class:'test-field','aria-label':'笔译关键词',value:filters.keyword,onInput:e=>filters.keyword=e.target.value}),h('p','客户经理范围：'+filters.manager),h('button',{onClick:()=>page.value++},'下一页'),h('p',{id:'page'},'当前页：'+page.value),h('button',{onClick:reset},'重置演示筛选')])}});
const router=createRouter({history:createWebHistory(),routes:[{path:'/resource-management/resource-development',component:Resource},{path:'/resource-management/talent-overview',redirect:'/resource-management/resource-development'},{path:'/translation-details',component:Other},{path:'/filter-session-check',redirect:'/resource-management/resource-development'}]});installFilterSessions(router);installModuleNavigationMemory(router);
createApp({render:()=>h('div',[h('nav',{class:'check'},[h('strong','跨模块筛选保留（演示数据）'),h('button',{onClick:()=>router.push(rememberedModulePath('/resource-management/talent-overview'))},'返回资源管理'),h('button',{onClick:()=>router.push('/translation-details')},'切换笔译项目'),h('button',{onClick:()=>window.dispatchEvent(new Event('auth-session-clearing'))},'模拟退出清理')]),h('main',[h(RouterView)])])}).component('AppForm',AppForm).component('DraggableFormDialog',Dialog).use(router).mount('#app');
</script>'''.replace('VUE',json.dumps(vue)).replace('ROUTER',json.dumps(router_module)).replace('SESSION',json.dumps(session_module))
rows=[dict(id=str(i),revision=1,full_name=name,owner_id='qa',owner_name='演示开拓人',platform_id='p',platform_name='BOSS',account_id='a',account_name='HR1',work_date='2026-12-03',language_ids=[],language_names='英语',actions=[],capabilities=[],progress={},can_edit=False,can_delete=False)for i,name in enumerate(['英语资源甲','日语资源乙'])]
requests=[];errors=[];writes=[]
def api(route):
 req=route.request;path=urlparse(req.url).path.removeprefix('/api');q=parse_qs(urlparse(req.url).query);requests.append((path,q))
 if req.method not in ('GET','HEAD'):writes.append((req.method,path))
 matches=[r for r in rows if all(word.lower() in r['full_name'].lower() for word in q.get('keyword',[''])[0].split())]
 result={}
 if path=='/resource-development/issues/access':result=dict(ready=True,can_resource=True,can_enter=True,can_collect=False,can_manage=False,user_id='qa')
 elif path=='/resource-development/options':result=dict(options=[dict(id='p',kind='platform',category='national',name='BOSS'),dict(id='a',kind='account',name='HR1')],users=[dict(id='qa',name='演示开拓人')],languages=[],user_id='qa',can_write=False,can_delegate=False)
 elif path=='/resource-development/days':result=dict(total=1 if matches else 0,items=[dict(date='2026-12-03',count=len(matches),people=[dict(owner_id='qa',owner_name='演示开拓人',duration_minutes=0)])]if matches else [])
 elif path=='/resource-development/records':result=dict(total=len(matches),items=matches)
 elif 'friend-daily/options' in path:result=dict(accounts=[],languages=[],overview_rows=[],can_write=False)
 elif path.endswith('/unread-count'):result=dict(count=0)
 else:result=dict(items=[],total=0,options=[],users=[],languages=[],accounts=[],rows=[],can_resource=True,can_enter=True)
 route.fulfill(json=result)
with sync_playwright()as pw:
 print('Opening isolated browser',flush=True)
 browser=pw.chromium.launch(channel='msedge',headless=True);print('Browser opened',flush=True);page=browser.new_page(viewport=dict(width=1440,height=1000),timezone_id='Asia/Hong_Kong')
 def error(e):errors.append(str(e));print('PAGE ERROR',str(e),flush=True)
 page.on('pageerror',error)
 page.on('console',lambda m:print('Console',m.type,m.text[:350],flush=True)if m.type=='error'else None)
 page.route(BASE+'/api/**',api)
 page.route(BASE+'/filter-session-check',lambda r:r.fulfill(content_type='text/html',body=html))
 for attempt in range(3):
  print('Loading page',attempt,flush=True);page.goto(BASE+'/filter-session-check',wait_until='domcontentloaded',timeout=25000)
  try:expect(page.get_by_placeholder('姓名、招呼编号、联系方式、语种/方言、开拓平台')).to_be_visible(timeout=20000);break
  except AssertionError:
   print('Not ready',errors,requests[-5:],flush=True)
   page.screenshot(path='tmp/filter-session-debug.png')
   if attempt==2:raise
 keyword=page.get_by_placeholder('姓名、招呼编号、联系方式、语种/方言、开拓平台');keyword.fill('英语')
 expect(page.locator('.resource-development-page .el-table')).to_contain_text('英语资源甲');expect(page.locator('.resource-development-page .el-table')).not_to_contain_text('日语资源乙')
 page.screenshot(path=str(OUT/'filter-session-resource-before.png'),animations='disabled')
 page.get_by_role('button',name='切换笔译项目',exact=True).click();page.get_by_label('笔译关键词').fill('订单样例');page.get_by_role('button',name='下一页',exact=True).click()
 page.screenshot(path=str(OUT/'filter-session-other-module.png'),animations='disabled')
 page.get_by_role('button',name='返回资源管理',exact=True).click();expect(keyword).to_have_value('英语')
 expect(page.locator('.resource-development-page .el-table')).to_contain_text('英语资源甲');expect(page.locator('.resource-development-page .el-table')).not_to_contain_text('日语资源乙')
 page.screenshot(path=str(OUT/'filter-session-resource-return.png'),animations='disabled')
 page.get_by_role('button',name='切换笔译项目',exact=True).click();expect(page.get_by_label('笔译关键词')).to_have_value('订单样例');expect(page.locator('#page')).to_have_text('当前页：2')
 page.get_by_role('button',name='重置演示筛选',exact=True).click();expect(page.get_by_label('笔译关键词')).to_have_value('');expect(page.locator('#page')).to_have_text('当前页：1');expect(page.get_by_text('客户经理范围：self')).to_be_visible()
 page.get_by_role('button',name='返回资源管理',exact=True).click();page.get_by_role('button',name='重置',exact=True).first.click();expect(keyword).to_have_value('');expect(page.locator('.resource-development-page .el-table')).to_contain_text('日语资源乙')
 page.screenshot(path=str(OUT/'filter-session-reset.png'),animations='disabled')
 keyword.fill('英语');page.get_by_role('button',name='查询',exact=True).first.click();page.get_by_role('button',name='模拟退出清理',exact=True).click();page.get_by_role('button',name='切换笔译项目',exact=True).click();expect(page.get_by_label('笔译关键词')).to_be_visible();page.get_by_role('button',name='返回资源管理',exact=True).click();expect(keyword).to_have_value('')
 assert not writes,writes
 assert not errors,errors
 assert any(path.endswith('/days')and q.get('keyword')==['英语']for path,q in requests)
 browser.close()
 print('PASS: 资源真实页面跨模块筛选保留、模块入口、独立条件与页码、重置默认范围、退出清理；4张帮助截图；无真实写请求')
