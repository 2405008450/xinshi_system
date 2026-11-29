"""新增行、展开下拉及控件内部回填不得触发项目窗口；主动选择仍触发。"""
import json,re
from urllib.request import urlopen
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect
BASE='http://localhost:3000'
vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',urlopen(BASE+'/src/components/common/AppForm.vue').read().decode()).group(1)
row={'source_type':'manual','task_type':'开发工作','task_name':'已有开发任务','progress_content':'已有任务内容','duration_minutes':10,'display_metadata':{'report_types':['开发工作'],'technical_task_id':'11111111-1111-4111-8111-111111111111','quantity':1,'quantity_unit':'次'}}
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><link rel="stylesheet" href="/src/styles/common.css"><div id="app" style="padding:16px"></div><script type="module">import {createApp,h,ref} from VUE;import {createRouter,createMemoryHistory} from '/node_modules/.vite/deps/vue-router.js';import Editor from '/src/views/schedule/components/DailyReportEditor.vue';import AppForm from '/src/components/common/AppForm.vue';const app=createApp({setup(){const editor=ref();window.rows=()=>editor.value.getRows();return()=>h(Editor,{ref:editor,editable:true,rows:[ROW]})}});app.component('AppForm',AppForm);app.use(createRouter({history:createMemoryHistory(),routes:[{path:'/',component:{render:()=>null}}]}));app.mount('#app')</script>'''.replace('VUE',json.dumps(vue)).replace('ROW',json.dumps(row,ensure_ascii=False))
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1800,'height':1100});page.set_default_timeout(15000);errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^http://localhost:3000/api/'),lambda r:r.fulfill(content_type='application/json',body='{"items":[],"total":0,"enabled":true}'))
    page.route(BASE+'/report-intent-check',lambda r:r.fulfill(content_type='text/html',body=html));page.goto(BASE+'/report-intent-check')
    page.evaluate("""() => {let instance=document.querySelector('.el-cascader').__vueParentComponent;while(instance&&instance.type.name!=='ElCascader')instance=instance.parent;window.originalOptions=instance.props.options;}""")
    page.get_by_role('button',name='新增多行',exact=True).click()
    assert len(page.evaluate('window.rows()'))==6
    assert all(not row['display_metadata']['report_types'] for row in page.evaluate('window.rows()')[1:])
    expect(page.get_by_role('dialog')).to_have_count(0)
    assert page.evaluate("""() => {let instance=document.querySelector('.el-cascader').__vueParentComponent;while(instance&&instance.type.name!=='ElCascader')instance=instance.parent;return instance.props.options===window.originalOptions;}""")
    control=page.locator('.el-cascader').nth(1);control.click()
    # 模拟选项重建时由控件发出的值回填；刚打开下拉不应获得选择授权。
    control.evaluate("""element=>{let instance=element.__vueParentComponent;while(instance&&instance.type.name!=='ElCascader')instance=instance.parent;instance.emit('update:modelValue',['开发工作']);}""")
    page.wait_for_timeout(150);expect(page.get_by_role('dialog')).to_have_count(0)
    assert page.evaluate('window.rows()')[1]['display_metadata']['report_types']==[]
    control.locator('.el-cascader__search-input').fill('开发工作')
    page.locator('.el-cascader__suggestion-item').filter(has_text=re.compile('^开发工作$')).click()
    picker=page.get_by_role('dialog',name='开发工作 · 搜索技术开发任务',exact=True);expect(picker).to_be_visible()
    picker.get_by_role('button',name='关闭',exact=True).click();expect(picker).not_to_be_visible()
    # 上一次真实选择只能消费一次，随后同一控件的内部更新也不能冒充选择。
    control.evaluate("""element=>{let instance=element.__vueParentComponent;while(instance&&instance.type.name!=='ElCascader')instance=instance.parent;instance.emit('update:modelValue',['笔译项目']);}""")
    expect(page.get_by_role('dialog')).to_have_count(0)
    assert page.evaluate('window.rows()')[1]['display_metadata']['report_types']==['开发工作']
    page.get_by_role('button',name='＋ 新增一行',exact=True).click();expect(page.get_by_role('dialog')).to_have_count(0)
    assert len(page.evaluate('window.rows()'))==7 and page.evaluate('window.rows()')[-1]['display_metadata']['report_types']==[]
    assert not errors,errors;browser.close()
print('PASS: blank single/bulk rows, stable options, passive internal updates rejected, explicit development selection, one-shot selection intent')
