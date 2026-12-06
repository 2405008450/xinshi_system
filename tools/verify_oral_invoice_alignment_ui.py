"""口译发票三种结算模式，使用模拟接口检查逐项目编辑与未保存保护。"""
import json,re
from copy import deepcopy
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];BASE='http://localhost:3000'
code=urlopen(BASE+'/src/views/project/ProjectWorkspace.vue').read().decode()
def dep(name):return json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',code).group(1))
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import {createRouter,createWebHistory} from ROUTER;import Dialog from '/src/components/common/InterpretationInvoiceDialog.vue';createApp({setup(){const opened=ref(true);return()=>h(Dialog,{modelValue:opened.value,'onUpdate:modelValue':value=>opened.value=value,projectId:'p1',canWrite:true})}}).use(createRouter({history:createWebHistory(),routes:[{path:'/oral-invoice-check',component:{render:()=>null}}]})).mount('#app')</script>'''.replace('from VUE','from '+dep('vue')).replace('from ROUTER','from '+dep('vue-router'))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge')
 for mode in ['individual','monthly','sub_client']:
  items=[dict(id=f'p{n}',client_id='c1',sub_client_id='s1' if mode=='sub_client' else None,order_no=f'IP-DEMO-00{n}',project_name=f'口译开票演示{n}',revision=1,required=True,totals={'CNY':str(n*100)},invoice_status='unissued',proofs='',note='开票说明',subject_key=None,invoice_type='electronic_normal',buyer_index=0,pricing={'rates':[{'direction':'中文 ↔ 英语','unit':'day','quantity':1,'currency':'CNY','tax_prices':{'unit_price_incl_tax':100}}]},history=[]) for n in range(1,3 if mode!='individual' else 2)]
  writes=[];errors=[]
  def api(route):
   path=urlsplit(route.request.url).path
   if '/invoice/project/' in path:
    target=path.rsplit('/',1)[1];item=next(row for row in items if row['id']==target)
    if route.request.method=='PUT':
     body=route.request.post_data_json;writes.append((target,deepcopy(body)));item.update(body);item['revision']+=1;data=item
    else:data=dict(mode=mode,month='2026-11',client_name='演示客户',items=[item]+[row for row in items if row['id']!=target],totals={'CNY':str(sum(int(row['totals']['CNY']) for row in items))})
   elif path.endswith('/subjects'):data={'items':[]}
   elif path.endswith('/page'):data={'items':[],'total':0}
   else:data={'items':[],'parties':[],'users':[],'total':0}
   route.fulfill(json=data)
  page=browser.new_page(viewport={'width':1400,'height':1000});page.set_default_timeout(10000)
  page.add_init_script("localStorage.setItem('user_id','invoice-demo');localStorage.setItem('user_permissions',JSON.stringify(['projects:read','projects:write','finance:read','clients:read']));")
  page.on('pageerror',lambda e:errors.append(str(e)));page.route(BASE+'/api/**',api);page.route(BASE+'/oral-invoice-check',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/oral-invoice-check')
  dialog=page.locator('.interpretation-invoice-dialog:visible');expect(dialog).to_be_visible()
  if mode!='individual':
   expect(dialog.get_by_text('合并开票金额',exact=False).first).to_be_visible();expect(dialog.locator('.invoice-merged-order')).to_have_count(2)
   dialog.locator('.invoice-merged-order>summary').first.click();editor=dialog.locator('.project-invoice-inline').first;expect(editor).to_be_visible()
  else:editor=dialog
  expect(editor.get_by_text('是否需发票',exact=True)).to_be_visible();expect(editor.get_by_text('项目计费金额',exact=True)).to_be_visible()
  status=editor.locator('.el-form-item').filter(has_text='发票状态').first.locator('.el-select')
  status.click();page.locator('.el-select-dropdown:visible').get_by_text('已开票',exact=True).click()
  dialog.locator('.el-dialog__footer').get_by_role('button',name='关闭',exact=True).click();box=page.locator('.el-message-box:visible');expect(box).to_contain_text('尚未保存');box.locator('.el-message-box__btns button').first.click();expect(dialog).to_be_visible()
  editor.get_by_role('button',name='保存发票',exact=True).click();expect(status).to_contain_text('已开票');expect(dialog.locator('.el-loading-mask:visible')).to_have_count(0);expect(dialog.locator('.el-alert--error')).to_have_count(0);expect(dialog.locator('.window-unsaved-indicator:visible')).to_have_count(0)
  assert writes and writes[-1][0]=='p1' and writes[-1][1]['invoice_status']=='issued',writes
  if len(items)>1:assert items[1]['invoice_status']=='unissued'
  page.screenshot(path=str(ROOT/f'frontend/public/help/20261206/oral-invoice-{mode}.png'),animations='disabled')
  page.set_viewport_size({'width':650,'height':850});bounds=dialog.bounding_box();assert bounds['x']>=0 and bounds['x']+bounds['width']<=651
  assert not errors,errors
  page.close()
 browser.close()
print('PASS: 口译独立、多单合并、子客户合并发票布局、逐单保存、未保存关闭保护及小屏')
