import base64,json,re
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from reportlab.pdfgen.canvas import Canvas
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1]
b=BytesIO();c=Canvas(b);c.drawString(40,750,'Invoice preview test');c.showPage();c.drawString(40,750,'Invoice page two');c.showPage();c.save();payload=base64.b64encode(b.getvalue()).decode()
src=urlopen('http://localhost:3000/src/components/common/FilePdfPreview.vue').read().decode();vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',src).group(1)
html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app" style="height:700px"></div><script type="module">import {createApp,h,ref} from VUE;import Pdf from '/src/components/common/FilePdfPreview.vue';const make=()=>new Blob([Uint8Array.from(atob(DATA),x=>x.charCodeAt(0))],{type:'application/pdf'}),blob=ref(make());window.pdfDemo={swap(){blob.value=make()}};createApp({render:()=>h(Pdf,{blob:blob.value})}).mount('#app');</script>'''.replace('from VUE','from '+json.dumps(vue)).replace('DATA',json.dumps(payload))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1200,'height':850});messages=[];page.on('console',lambda msg:messages.append(msg.type+':'+msg.text));page.on('pageerror',lambda error:messages.append('error:'+str(error)));page.route('http://localhost:3000/pdf-test',lambda r:r.fulfill(content_type='text/html',body=html));page.route('**/api/**',lambda r:r.fulfill(json={'items':[]}));page.goto('http://localhost:3000/pdf-test');page.wait_for_timeout(1800);print(messages);print(page.locator('body').inner_text());expect(page.get_by_text('共 2 页',exact=True)).to_be_visible();
 for i in range(8):
  page.set_viewport_size({'width':950+i*30,'height':850});page.evaluate('pdfDemo.swap()')
 expect(page.get_by_text('共 2 页',exact=True)).to_be_visible();page.wait_for_timeout(500);expect(page.locator('.el-alert--error')).to_have_count(0);assert page.locator('canvas').evaluate('(c)=>c.width>0&&c.height>0');page.screenshot(path=str(root/'tmp/pdf-preview-check.png'));print('\n'.join(messages));print(page.locator('body').inner_text());browser.close()
