"""真实 AppForm 的延迟字段、标签页、搜索定位和保存校验隔离回归。"""
import json,re,sys
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
BASE='http://localhost:3000';ROOT=Path(__file__).resolve().parents[1];FIXTURE=ROOT/'frontend/tmp/lazy-form-navigation.vue'
SOURCE='''<template><main ref="body"><AppForm ref="form" :model="model" :saved-sync-enabled="false"><el-form-item label="名称"><el-input v-model="model.name"/></el-form-item><details id="fold"><summary>低频资料</summary><el-form-item label="联系说明" prop="note" :rules="[{required:true,message:'请填写联系说明'}]"><el-input v-model="model.note" aria-label="联系说明"/></el-form-item></details><el-tabs v-model="tab"><el-tab-pane label="基础" name="basic"><p>首屏内容</p></el-tab-pane><el-tab-pane label="扩展" name="extra"><el-form-item label="扩展资料" prop="extra" :rules="[{required:true,message:'请填写扩展资料'}]"><el-input v-model="model.extra" aria-label="扩展资料"/></el-form-item></el-tab-pane></el-tabs></AppForm><button id="search" @click="search">搜索折叠字段</button><button id="validate" @click="validate">保存</button><output>{{result}}</output></main></template><script setup>
import {reactive,ref} from 'vue';import AppForm from '/src/components/common/AppForm.vue';import {useDialogFieldSearch} from '/src/composables/useDialogFieldSearch.js';const body=ref(),form=ref(),model=reactive({name:'演示',note:'',extra:''}),tab=ref('basic'),result=ref('');const fields=useDialogFieldSearch(body);async function search(){await fields.locateDialogFieldByLabel('联系说明')}async function validate(){try{await form.value.validate();result.value='通过'}catch(e){result.value=Object.keys(e).join(',')}}
</script>'''
NESTED=FIXTURE.with_name('lazy-nested-form.vue')
SOURCE=SOURCE.replace('</AppForm><button id="search"','</AppForm><details><summary>完整表单</summary><NestedForm label="嵌套表单字段" /></details><el-collapse><el-collapse-item title="折叠完整表单" name="nested"><NestedForm label="面板表单字段" /></el-collapse-item></el-collapse><button id="nested-search" @click="fields.locateDialogFieldByLabel(\'嵌套表单字段\')">定位嵌套表单</button><button id="collapse-search" @click="fields.locateDialogFieldByLabel(\'面板表单字段\')">定位面板表单</button><button id="search"')
SOURCE=SOURCE.replace("import {reactive,ref}","import NestedForm from '/tmp/lazy-nested-form.vue';import {reactive,ref}")
def main():
 FIXTURE.parent.mkdir(exist_ok=True);FIXTURE.write_text(SOURCE,encoding='utf-8')
 NESTED.write_text('''<template><AppForm :model="model" :saved-sync-enabled="false"><el-form-item :label="label"><el-input v-model="model.text" :aria-label="label" /></el-form-item></AppForm></template><script setup>import {reactive} from 'vue';import AppForm from '/src/components/common/AppForm.vue';defineProps({label:String});const model=reactive({text:''})</script>''',encoding='utf-8')
 try:
  module=urlopen(BASE+'/tmp/'+FIXTURE.name,timeout=30).read().decode();vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',module).group(1)
  html='<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp} from VUE;import Fixture from "/tmp/lazy-form-navigation.vue";createApp(Fixture).mount("#app")</script>'.replace('from VUE','from '+json.dumps(vue))
  with sync_playwright() as p:
   browser=p.chromium.launch(channel='msedge');page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.route(BASE+'/lazy-form-test',lambda r:r.fulfill(content_type='text/html',body=html));page.route(BASE+'/api/**',lambda r:r.fulfill(json=[]))
   page.goto(BASE+'/lazy-form-test')
   try:expect(page.get_by_text('首屏内容')).to_be_visible()
   except Exception:
    print('页面异常：',errors);print(page.locator('body').inner_text()[:1000]);raise
   expect(page.get_by_role('textbox',name='联系说明')).to_have_count(0)
   expect(page.get_by_role('textbox',name='扩展资料')).to_have_count(0)
   expect(page.get_by_role('textbox',name='嵌套表单字段')).to_have_count(0)
   expect(page.get_by_role('textbox',name='面板表单字段')).to_have_count(0)
   page.locator('#search').click();expect(page.get_by_role('textbox',name='联系说明')).to_be_focused()
   page.get_by_role('textbox',name='联系说明').fill('保留原输入')
   page.locator('#fold summary').click();page.locator('#fold summary').click();expect(page.get_by_role('textbox',name='联系说明')).to_have_value('保留原输入')
   page.locator('#validate').click();expect(page.locator('output')).to_contain_text('extra');expect(page.get_by_role('tab',name='扩展',exact=True)).to_have_attribute('aria-selected','true')
   expect(page.get_by_role('textbox',name='扩展资料')).to_be_focused();page.get_by_role('textbox',name='扩展资料').fill('完整资料');page.locator('#validate').click();expect(page.locator('output')).to_have_text('通过')
   page.locator('#nested-search').click();expect(page.get_by_role('textbox',name='嵌套表单字段')).to_be_focused()
   page.locator('#collapse-search').click();expect(page.get_by_role('textbox',name='面板表单字段')).to_be_focused()
   assert not errors,errors;browser.close()
  print('PASS 首屏不挂载隐藏字段；搜索自动展开；保留输入；保存补齐并校验隐藏页签')
 finally:FIXTURE.unlink(missing_ok=True);NESTED.unlink(missing_ok=True)
if __name__=='__main__':main()
