"""刚发送截图的临时消息编号、失败重试和真实过期提示回归；全部接口模拟。"""
import base64,json,re
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://localhost:3000'
source=urlopen(BASE+'/src/components/common/ProjectBillingPeriods.vue',timeout=20).read().decode()
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',source).group(1)
ids=['11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222','33333333-3333-4333-8333-333333333333']
reference=lambda id:'![截图](screenshot://'+id+'#'+'a'*64+')'
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">
import {createApp,h,reactive} from VUE;import ElementPlus from '/node_modules/.vite/deps/element-plus.js';
import Formatted from '/src/components/chat/ChatFormattedText.vue';import Screenshot from '/src/components/common/ScreenshotText.vue';
const message=reactive({id:'optimistic:demo',senderUserId:'demo',content:REF,optimisticStatus:'sending'});window.message=message;
createApp({render:()=>h('main',[h('section',{id:'sent'},[h(Formatted,{key:message.id,message,kind:'discussion'})]),h('section',{id:'retry'},[h(Screenshot,{text:RETRY})]),h('section',{id:'expired'},[h(Screenshot,{text:EXPIRED})])])}).use(ElementPlus).mount('#app');
</script>'''.replace('from VUE','from '+json.dumps(vue)).replace('content:REF','content:'+json.dumps(reference(ids[0]))).replace('text:RETRY','text:'+json.dumps(reference(ids[1]))).replace('text:EXPIRED','text:'+json.dumps(reference(ids[2])))
png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
requests=[];retry_count=0
def api(route):
    global retry_count
    url=urlparse(route.request.url);query=parse_qs(url.query);requests.append((url.path,query))
    id=url.path.rsplit('/',1)[-1]
    if id==ids[1]:
        retry_count+=1
        if retry_count==1:route.fulfill(status=404,json={'detail':'会话消息不存在'});return
    if id==ids[2]:route.fulfill(status=410,json={'detail':'聊天截图已超过30天保留期，文字记录仍保留'});return
    if id in ids:route.fulfill(content_type='image/png',body=png);return
    route.fulfill(json=[])

with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1200,'height':900});page.set_default_timeout(18000)
    page.add_init_script("localStorage.setItem('user_id','demo')")
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(BASE+'/api/**',api)
    page.route(BASE+'/screenshot-send-check',lambda r:r.fulfill(content_type='text/html',body=html))
    page.goto(BASE+'/screenshot-send-check')
    expect(page.locator('#sent img')).to_be_visible()
    expect(page.locator('#retry')).to_contain_text('消息暂未同步，请重试')
    expect(page.locator('#retry')).not_to_contain_text('已过期')
    shots=Path(__file__).resolve().parents[1]/'frontend/public/help/20261212';shots.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(shots/'chat-screenshot-retry.png'))
    page.locator('#retry').get_by_role('button',name='重新加载',exact=True).click()
    expect(page.locator('#retry img')).to_be_visible()
    expect(page.locator('#expired')).to_contain_text('已超过30天保留期')
    page.evaluate("message.id='321';delete message.optimisticStatus")
    expect(page.locator('#sent img')).to_be_visible()
    page.wait_for_function("document.querySelector('#sent img')?.complete")
    sent=[query for path,query in requests if path.endswith(ids[0])]
    assert sent and not any(query.get('chat_message_id',[''])[0].startswith('optimistic:') for query in sent),sent
    assert any(query.get('chat_message_id')==['321'] and query.get('chat_kind')==['discussion'] for query in sent),sent
    assert retry_count==2,retry_count
    assert not errors,errors
    browser.close()
    print('PASS: optimistic screenshot uses upload access, persisted message uses real ID, retry recovers, 410 stays expired')
