"""会话补充 @ 点选即时生效及发送回归；业务接口全部拦截。"""
import json,re
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'

def run():
 source=urlopen(BASE+'/src/main.js').read().decode()
 vue=json.dumps(re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1))
 html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
 import {createApp,h,ref,watch} from VUE;
 import Picker from '/src/components/common/ConversationAudiencePicker.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
 import {useProjectDelivery} from '/src/composables/useProjectDelivery.js';import {installAutoDrafts} from '/src/utils/autoDrafts.js';
 localStorage.setItem('user_id','audience-test');localStorage.setItem('token','mock-token');
 const app=createApp({setup(){const visible=ref(false),delivery=useProjectDelivery('interpretation');window.deliveryCase=delivery;watch(visible,v=>{if(v)delivery.chatAudience.value=[]});return()=>h('main',{},[
 h('button',{onClick:()=>visible.value=true},'打开项目'),h(Dialog,{modelValue:visible.value,'onUpdate:modelValue':v=>visible.value=v,title:'编辑口译项目 · IP-TEST',width:'900px'}, {default:()=>h('p',{},'表单正文'),footer:()=>[
 h('button',{onClick:()=>{visible.value=false;delivery.prepareDelivery(false,false);void delivery.sendConversation('test-project',false,'revision')}},'保存并发送会话'),h(Picker,{modelValue:delivery.chatAudience.value,'onUpdate:modelValue':v=>delivery.chatAudience.value=v})]})])}});installAutoDrafts(app);app.mount('#app');</script>'''.replace('from VUE','from '+vue)
 catalog=[{'value':'all','label':'全体'},{'value':'department:test','label':'口译项目部'},{'value':'user:one','label':'测试人员一'},{'value':'user:two','label':'测试人员二'}]
 writes=[];errors=[];fail=[False]
 def api(route):
  path=route.request.url.split('?')[0]
  if path.endswith('/project-delivery/audience'):
   if fail[0]:route.fulfill(status=503,content_type='application/json',body='{"detail":"名单暂时不可用"}');return
   result={'audience':catalog}
  elif path.endswith('/project-delivery/interpretation/test-project/chat'):
   writes.append(route.request.post_data_json);result={}
  else:result={'payload':None,'revision':0}
  route.fulfill(content_type='application/json',body=json.dumps(result,ensure_ascii=False))
 with sync_playwright() as pw:
  browser=pw.chromium.launch(channel='msedge',headless=True)
  context=browser.new_context(viewport={'width':1400,'height':1000},service_workers='block')
  context.route(re.compile(r'^http://localhost:3000/api/'),api)
  context.route(BASE+'/conversation-audience-test',lambda r:r.fulfill(content_type='text/html',body=html))
  page=context.new_page();page.set_default_timeout(12000);page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(BASE+'/conversation-audience-test');page.get_by_role('button',name='打开项目',exact=True).click()
  picker=page.get_by_role('button',name=re.compile('^会话补充 @'))
  def open_picker(expect_enabled=True):
   picker.click();expect(page.locator('.el-select:visible')).to_be_visible()
   if expect_enabled:expect(page.locator('.el-select:visible').get_by_role('combobox')).to_be_enabled()
  def choose(label):
   combo=page.locator('.el-select:visible').get_by_role('combobox')
   if combo.get_attribute('aria-expanded')!='true':page.locator('.el-select:visible .el-select__wrapper').click()
   page.get_by_role('option',name=label,exact=True).click()
  open_picker();choose('测试人员一')
  expect(picker).to_contain_text('（1）')
  assert page.evaluate('deliveryCase.chatAudience.value')==['user:one']
  page.get_by_text('表单正文',exact=True).click();expect(page.locator('.el-select:visible')).to_have_count(0)
  expect(picker).to_contain_text('（1）')
  open_picker();choose('测试人员二');choose('口译项目部');choose('全体')
  expect(picker).to_contain_text('（4）')
  page.get_by_text('表单正文',exact=True).click();expect(page.locator('.el-select:visible')).to_have_count(0)
  # Reopening reloads the catalog but keeps all chosen recipients.
  open_picker();expect(page.locator('.el-select:visible')).to_contain_text('测试人员一')
  expect(picker).to_contain_text('（4）')
  fail[0]=True;page.get_by_text('表单正文',exact=True).click();expect(page.locator('.el-select:visible')).to_have_count(0);open_picker(False)
  expect(page.get_by_text(re.compile('会话补充 @ 名单加载失败'))).to_be_visible()
  expect(picker).to_contain_text('（4）')
  fail[0]=False;page.get_by_role('button',name='重新加载',exact=True).click()
  expect(page.get_by_text(re.compile('会话补充 @ 名单加载失败'))).not_to_be_visible()
  page.get_by_text('表单正文',exact=True).click();expect(page.locator('.el-select:visible')).to_have_count(0)
  page.get_by_role('button',name='保存并发送会话',exact=True).click()
  expect(page.get_by_role('button',name='打开项目',exact=True)).to_be_visible()
  assert len(writes)==1 and writes[0]['audience']==['user:one','user:two','department:test','all'],writes
  assert page.evaluate('deliveryCase.mailChatAudience.value')==writes[0]['audience']
  page.get_by_role('button',name='打开项目',exact=True).click()
  expect(picker).to_have_text('会话补充 @')
  page.set_viewport_size({'width':500,'height':800});open_picker();choose('测试人员一')
  expect(picker).to_contain_text('（1）')
  page.screenshot(path='scratch/conversation-audience-mobile.png')
  assert not errors,errors
  browser.close()
 print('PASS: immediate selection, outside/reopen retains, multiple users/department/all, failed catalog preserves, final chat/mail audience payload, new editor resets, mobile; auto-draft enabled')

if __name__=='__main__':run()
