"""客户管理列表滚动与分页可达性；全部 API 模拟。"""
import json,re
from urllib.request import urlopen
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
compiled=urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',compiled).group(1)
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><style>html,body{height:100%;margin:0}#app{height:100%;box-sizing:border-box;padding:12px;overflow:auto}</style><div id="app"></div><script type="module">import {createApp,h} from VUE;import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js';import Clients from '/src/views/client/Clients.vue';import AppForm from '/src/components/common/AppForm.vue';import '/src/styles/common.css';const app=createApp({render:()=>h(Clients)});app.component('AppForm',AppForm);app.use(createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{render:()=>null}}]}));app.mount('#app');</script>'''.replace('VUE',json.dumps(vue))
clients=[dict(id=f'c{i}',client_name=f'测试客户{i:03d}',client_short_name=f'客户{i:03d}',client_code=f'C{i:03d}',client_status='active',sub_clients=[]) for i in range(50)]
def api(route):
 url=urlparse(route.request.url);params=parse_qs(url.query)
 if url.path.endswith('/clients/page'):
  skip=int(params.get('skip',['0'])[0]);limit=int(params.get('limit',['20'])[0]);data={'items':clients[skip:skip+limit],'total':50}
 else:data=[]
 route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))
with sync_playwright() as pw:
 browser=pw.chromium.launch(channel='msedge',headless=True)
 page=browser.new_page(viewport={'width':1440,'height':900});errors=[]
 page.on('pageerror',lambda err:errors.append(str(err)))
 page.add_init_script("localStorage.setItem('user_id','qa');localStorage.setItem('user_roles',JSON.stringify(['超级管理员']));")
 page.route(re.compile(r'^http://localhost:3000/api/'),api)
 page.route(BASE+'/clients-scroll-check',lambda route:route.fulfill(content_type='text/html',body=html))
 page.goto(BASE+'/clients-scroll-check')
 expect(page.locator('.clients-list-table-area .el-table__row')).to_have_count(10)
 page.locator('.clients-list-layout > .el-pagination .el-select__wrapper').click()
 page.get_by_role('option',name=re.compile(r'^50\D')).click()
 expect(page.locator('.clients-list-table-area .el-table__row')).to_have_count(50)
 for width,height in [(1440,900),(1000,600),(800,500)]:
  page.set_viewport_size({'width':width,'height':height})
  page.wait_for_timeout(150)
  footer=page.locator('.clients-list-layout > .el-pagination').bounding_box()
  assert footer['y']>=0 and footer['y']+footer['height']<=height,footer
  scroll=page.locator('.clients-list-table-area .el-table__body-wrapper .el-scrollbar__wrap').first
  assert scroll.evaluate('el=>el.scrollHeight>el.clientHeight')
  expect(page.locator('.clients-list-table-area .el-scrollbar__bar.is-vertical').first).to_be_visible()
  scroll.evaluate('el=>el.scrollTop=el.scrollHeight')
  expect(page.locator('.clients-list-table-area .el-table__row').last).to_be_in_viewport()
 assert not errors,errors
 browser.close()
print('PASS: 50 client rows, visible pagination, vertical scrollbar and last row accessible at three viewports')
