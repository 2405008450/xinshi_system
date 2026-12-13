"""共享页面及弹窗帮助入口：完整模块说明、当前页签/字段采集和目录定位。"""
import json,re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000';shots=Path('tmp/dec13-module-usage');shots.mkdir(parents=True,exist_ok=True)
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
router_url=re.search(r'from ["\']([^"\']*/vue-router\.js[^"\']*)',urlopen(BASE+'/src/components/common/ModuleHelpEntry.vue').read().decode()).group(1)
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app"></div><script type="module">import {createApp,h,ref} from VUE;import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js';import Entry from '/src/components/common/ModuleHelpEntry.vue';import Dialog from '/src/components/common/DraggableFormDialog.vue';import AppForm from '/src/components/common/AppForm.vue';import {ElButton,ElFormItem,ElInput} from '/node_modules/.vite/deps/element-plus.js';const app=createApp({setup(){const visible=ref(false);return()=>[h('header',{class:'demo-header',style:'padding:18px;display:flex;justify-content:space-between;background:#f1f5f9'},[h('strong','考勤管理（演示页面）'),h(Entry)]),h('main',{class:'main-content',style:'padding:20px'},[h(ElButton,{onClick:()=>visible.value=true},()=> '新增班次'),h(Dialog,{modelValue:visible.value,'onUpdate:modelValue':v=>visible.value=v,title:'新增班次',width:'640px'},{default:()=>h(AppForm,{model:{name:'',time:''},labelPosition:'top'},()=>[h(ElFormItem,{label:'班次名称'},()=>h(ElInput)),h(ElFormItem,{label:'时间段'},()=>h(ElInput))]),footer:()=>h(ElButton,{onClick:()=>visible.value=false},()=> '取消')})])]}});app.component('AppForm',AppForm);const router=createRouter({history:createMemoryHistory(),routes:[{path:'/hr-management/attendance',meta:{title:'考勤管理'},component:{render:()=>null}}]});app.use(router);await router.push('/hr-management/attendance');await router.isReady();app.mount('#app');</script>'''.replace('VUE',json.dumps(vue)).replace("'/node_modules/.vite/deps/vue-router.js'",json.dumps(router_url))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1500,'height':950});page.set_default_timeout(15000);errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)));page.route(re.compile(r'^http://localhost:3000/api/'),lambda r:r.fulfill(content_type='application/json',body='{"items":[]}'))
 page.route(BASE+'/module-help-check',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/module-help-check')
 page.locator('.demo-header').screenshot(path=str(shots/'module-help-entry.png'))
 page.get_by_role('button',name='当前页面帮助',exact=True).click()
 help=page.get_by_role('dialog',name='考勤管理帮助',exact=True);expect(help).to_contain_text('原始每日记录');expect(help).to_contain_text('上班打卡')
 help.get_by_role('button',name='权限、删除与结果核对',exact=True).click();page.wait_for_function("document.querySelector('.module-help-dialog .help-content').scrollTop>50")
 help.get_by_role('button',name='关闭',exact=True).click();page.get_by_role('button',name='新增班次',exact=True).click()
 form=page.get_by_role('dialog',name='新增班次',exact=True)
 expect(form.get_by_role('button',name='新增班次帮助',exact=True)).to_have_count(0)
 usage=form.locator('details.dialog-usage-instructions')
 expect(usage).to_be_visible()
 assert not usage.evaluate('node=>node.open')
 usage.locator('summary').click()
 expect(usage).to_contain_text('班次名称')
 expect(usage).to_contain_text('时间段')
 expect(usage).not_to_contain_text('原始每日记录')
 usage.screenshot(path=shots/'shift-local-usage.png',animations='disabled')
 form.get_by_role('button',name='取消',exact=True).click()
 expect(form).not_to_be_visible()
 page.get_by_role('button',name='新增班次',exact=True).click()
 expect(usage).to_be_visible()
 assert not usage.evaluate('node=>node.open')
 assert not errors,errors;browser.close()
print('PASS: HR module guide, TOC navigation, inline shift instructions and reset')
