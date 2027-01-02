"""隔离验证窗口延迟创建、草稿保留和命令式编辑器；不访问业务数据。"""
import json,re,sys
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

sys.stdout.reconfigure(encoding='utf-8')
BASE='http://localhost:3000'
source=urlopen(BASE+'/src/components/common/searchableControls.js',timeout=30).read().decode()
vue=json.dumps(re.search(r'from [\"\']([^\"\']*/vue\.js[^\"\']*)',source).group(1))
element=json.dumps(re.search(r'from [\"\']([^\"\']*/element-plus\.js[^\"\']*)',source).group(1))
html='''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/common.css">
<style>body{font:16px sans-serif;padding:24px}.el-dialog input{padding:12px;width:80%}button{margin:8px}</style><div id="app"></div><script type="module">
import {createApp,defineComponent,h,ref} from VUE;
import {ElLoading} from ELEMENT;window.ElLoading=ElLoading;
import DeferredWindow from '/src/components/common/DeferredWindow.js';
import Dialog from '/src/components/common/DraggableFormDialog.vue';
import Popover from '/src/components/common/WindowPopover.vue';
import {deferredPublicComponent} from '/src/components/common/deferredPublicComponent.js';
window.loads=0;window.mounts=0;
const Editor=deferredPublicComponent(async()=>{window.loads++;return {default:defineComponent({setup(_,{expose}){const text=ref('');expose({openForForm(value){text.value=value;return 'opened'},persistForForm(){return text.value}});return()=>h('input',{id:'imperative-input',value:text.value,onInput:e=>text.value=e.target.value})}})}},['openForForm','persistForForm'],['persistForForm']);
const Body=defineComponent({setup(){window.mounts++;const text=ref('');return()=>h('input',{id:'draft',placeholder:'填写说明，关闭后重新打开继续编辑',value:text.value,onInput:e=>text.value=e.target.value})}});
createApp({setup(){const open=ref(false),editor=ref();window.editor=editor;return()=>h('main',[
h('h2','窗口按需加载与草稿保留'),h('button',{id:'open',onClick:()=>open.value=true},'打开编辑窗口'),
h(DeferredWindow,{active:open.value},{default:()=>h(Dialog,{modelValue:open.value,'onUpdate:modelValue':v=>open.value=v,title:'编辑窗口（公共组件演示）',helpScope:'none',width:'760px'},{default:()=>h(Body),footer:()=>h('button',{id:'close',onClick:()=>open.value=false},'关闭')})}),
h(Popover,{title:'高级条件演示',draftFilter:false,trigger:'click'},{reference:()=>h('button',{id:'filter'},'高级条件'),default:()=>h('input',{id:'filter-draft',placeholder:'条件输入后，关闭再打开仍保留'})}),
h(Editor,{ref:editor})])}}).mount('#app');
</script>'''.replace('from VUE','from '+vue).replace('from ELEMENT','from '+element)
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge');page=browser.new_page(viewport={'width':1100,'height':800});errors=[]
 page.on('pageerror',lambda error:errors.append(str(error)))
 page.route(BASE+'/deferred-window-test',lambda route:route.fulfill(content_type='text/html',body=html))
 page.goto(BASE+'/deferred-window-test');expect(page.locator('#open')).to_be_visible()
 assert page.evaluate('window.mounts')==0
 assert page.locator('#filter-draft').count()==0
 page.evaluate('window.editor.value.persistForForm()');assert page.evaluate('window.loads')==0
 page.locator('#open').click();expect(page.locator('#draft')).to_be_visible();page.locator('#draft').fill('已填写内容：关闭窗口后继续保留')
 output=Path('frontend/public/help/window-performance');output.mkdir(parents=True,exist_ok=True)
 page.screenshot(path=str(output/'opened-editor.png'))
 page.locator('#close').click();expect(page.locator('#draft')).not_to_be_visible()
 page.locator('#open').click();expect(page.locator('#draft')).to_have_value('已填写内容：关闭窗口后继续保留');assert page.evaluate('window.mounts')==1
 page.locator('#close').click();page.locator('#filter').click();expect(page.locator('#filter-draft')).to_be_visible();page.locator('#filter-draft').fill('测试条件')
 page.screenshot(path=str(output/'opened-filter.png'))
 page.get_by_role('button',name='关闭窗口',exact=True).filter(visible=True).click()
 page.locator('#filter').click();expect(page.locator('#filter-draft')).to_have_value('测试条件')
 assert page.evaluate("window.editor.value.openForForm('编辑器内容')")=='opened'
 expect(page.locator('#imperative-input')).to_have_value('编辑器内容')
 page.locator('#imperative-input').fill('修改后内容');assert page.evaluate('window.editor.value.persistForForm()')=='修改后内容'
 assert page.evaluate('window.loads')==1
 page.evaluate('''()=>{const zone=document.createElement('div');zone.id='loading-zone';zone.style.cssText='position:relative;height:100px';zone.innerHTML='<button id="loading-ready" onclick="window.loadingClicks=1">就绪后可操作</button>';document.body.append(zone);window.testLoading=window.ElLoading.service({target:zone})}''')
 expect(page.locator('#loading-zone .el-loading-mask')).to_be_visible()
 assert page.locator('#loading-zone .el-loading-mask').evaluate("el=>getComputedStyle(el).pointerEvents")!='none'
 page.evaluate('window.testLoading.close()')
 page.wait_for_function("!document.querySelector('#loading-zone .el-loading-mask')||getComputedStyle(document.querySelector('#loading-zone .el-loading-mask')).pointerEvents==='none'")
 page.locator('#loading-ready').click();assert page.evaluate('window.loadingClicks')==1
 assert not errors,errors
 browser.close()
print('PASS 延迟创建、关闭保留草稿、浮层输入保留、命令式编辑器首次加载与保存')
