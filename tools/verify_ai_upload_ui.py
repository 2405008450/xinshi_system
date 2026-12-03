"""普通与富文本编辑器的AI上传及下载显示；API全部隔离。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlparse
from uuid import uuid4
from playwright.sync_api import sync_playwright,expect
BASE='http://127.0.0.1:3000';OUT=Path('frontend/public/help/20261203');OUT.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/main.js',timeout=15).read().decode()).group(1)
html='''<meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><style>body{font-family:sans-serif;background:#f1f5f9;padding:24px}.sample{max-width:1100px;background:white;padding:24px;margin:auto}h2{font-size:20px}section{padding:20px;border:1px solid #dbe3ee;margin:20px 0;border-radius:8px}</style><div id="app"></div><script type="module">
import{createApp,h,ref}from VUE;import Input from '/src/components/common/ScreenshotInput.vue';import Rich from '/src/components/RichTextComposer.vue';import Content from '/src/components/RichTextContent.vue';import AppForm from '/src/components/common/AppForm.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';
localStorage.setItem('token','ai-upload-qa');localStorage.setItem('user_id','ai-upload-qa');const text=ref('包装设计说明：请按附件中的画稿调整。'),document=ref(null);window.aiDemo={text,document};createApp({render:()=>h('main',{class:'sample'},[h('h2','AI设计文件上传（演示）'),h('section',{id:'plain'},[h('h3','普通编辑框'),h(Input,{type:'textarea',modelValue:text.value,'onUpdate:modelValue':v=>text.value=v})]),h('section',{id:'rich'},[h('h3','富文本编辑框'),h(Rich,{modelValue:document.value,'onUpdate:modelValue':v=>document.value=v,formatColors:true})]),document.value?h('section',{id:'readonly'},[h('h3','保存后的只读显示'),h(Content,{document:document.value})]):null])}).component('AppForm',AppForm).component('DraggableFormDialog',Dialog).mount('#app');</script>'''.replace('VUE',json.dumps(vue))
CONTENT=b'%PDF-1.7\nIllustrator compatible design\n%%EOF';uploads=[];errors=[]
def api(route):
 req=route.request;p=urlparse(req.url).path.removeprefix('/api')
 if p=='/editor-screenshots/design-file':
  uploads.append(req.post_data_buffer);uid=str(uuid4());route.fulfill(json=dict(id=uid,reference='screenshot://'+uid+'#'+'a'*64,contentType='application/postscript',size=len(CONTENT)))
 elif p.startswith('/editor-screenshots/')and req.method=='GET':route.fulfill(content_type='application/postscript',body=CONTENT,headers={'Content-Disposition':'attachment; filename="design.ai"'})
 else:route.fulfill(json=dict(items=[],total=0))
with sync_playwright()as pw:
 browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport=dict(width=1440,height=1100))
 page.on('pageerror',lambda e:errors.append(str(e)));page.route(BASE+'/api/**',api);page.route(BASE+'/ai-upload-check',lambda r:r.fulfill(content_type='text/html',body=html))
 page.goto(BASE+'/ai-upload-check',wait_until='domcontentloaded')
 plain=page.locator('#plain');rich=page.locator('#rich');file=dict(name='包装画稿.AI',mimeType='application/octet-stream',buffer=CONTENT)
 plain.locator('input[type=file][accept=".ai"]').set_input_files(file)
 expect(plain.get_by_role('link',name='下载 AI设计文件',exact=True)).to_be_visible(timeout=20000)
 assert plain.locator('img').count()==0
 with page.expect_download()as pending:plain.get_by_role('link',name='下载 AI设计文件',exact=True).click()
 assert pending.value.suggested_filename.endswith('.ai')
 page.screenshot(path=str(OUT/'ai-file-plain-editor.png'),animations='disabled')
 rich.locator('input[type=file][accept=".ai"]').set_input_files(file)
 expect(rich.get_by_role('link',name='下载 AI设计文件 · 包装画稿.AI',exact=True)).to_be_visible(timeout=20000)
 expect(page.locator('#readonly').get_by_role('link',name='下载 AI设计文件 · 包装画稿.AI',exact=True)).to_be_visible()
 assert rich.locator('figure img:visible').count()==0
 page.screenshot(path=str(OUT/'ai-file-rich-editor.png'),animations='disabled')
 assert len(uploads)==2 and not errors,(len(uploads),errors)
 browser.close();print('PASS: .AI大小写、普通编辑上传、富文本上传、只读附件渲染、下载链接；2张帮助截图；无真实API写入')
