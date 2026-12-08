"""实际编译的统一折叠机制：请求计数、缓存、编辑、表单校验与未展开导出。"""
import json
import re
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect

BASE='http://127.0.0.1:3000'
ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/'frontend/tmp/lazy-disclosure-fixture.vue'
SOURCE='''<template>
<main><h2>客户项目与单据</h2><p>标题与汇总先显示，展开后查看明细；收起后再次展开保留内容。</p>
<details id="orders"><summary>项目明细 · 3 个项目 · CNY {{summaryAmount}} · 已生成 2 份</summary><RemoteDetail id="orders" @saved="saved"/><details id="attachments"><summary>附件 · 2 个文件</summary><RemoteDetail id="attachments"/></details></details>
<component :is="dynamicExpanded?'section':'details'" id="dynamic"><summary v-if="!dynamicExpanded">历史记录 · 2 次</summary><RemoteDetail id="history"/></component>
<el-collapse v-model="opened"><el-collapse-item name="customer" title="演示客户 · 3 个项目 · CNY 636.00"><RemoteDetail id="customer" @saved="saved"/></el-collapse-item></el-collapse>
<el-table ref="table" :data="tableRows" row-key="id" border><el-table-column type="expand"><template #default="{row}"><RemoteDetail :id="row.id"/></template></el-table-column><el-table-column prop="name" label="项目名称"/></el-table>
<el-button id="export" @click="exportAll">导出全部（含未展开项目）</el-button><span id="export-result">{{exportCount?`已导出 ${exportCount} 个项目`:''}}</span>
<p id="save-result">{{lastSaved}}</p>
<section id="validation"><h3>录入校验</h3><Form ref="form" :model="draft" :rules="rules"><details id="form-details"><summary>客户资料（折叠不影响必填校验）</summary><el-form-item label="客户名称" prop="name"><el-input v-model="draft.name"/></el-form-item></details><el-collapse><el-collapse-item name="notes" title="项目资料"><el-form-item label="项目名称" prop="project"><el-input v-model="draft.project"/></el-form-item></el-collapse-item></el-collapse></Form><el-button id="validate" @click="validate">检查必填</el-button><span id="validation-result">{{validationErrors}}</span></section>
</main></template>
<script setup>
import {defineComponent,h,onMounted,reactive,ref} from 'vue'
import {ElForm as Form} from 'element-plus'
const lastSaved=ref(''),summaryAmount=ref('636.00'),exportCount=ref(0),opened=ref([]),dynamicExpanded=ref(false),table=ref(),form=ref(),validationErrors=ref(0)
const tableRows=[{id:'row-one',name:'项目一'},{id:'row-two',name:'项目二'}],draft=reactive({name:'',project:''}),rules={name:[{required:true,message:'请填写客户名称'}],project:[{required:true,message:'请填写项目名称'}]}
function saved(value){if(value.id==='orders')summaryAmount.value=value.amount;lastSaved.value=`已更新项目明细 · CNY ${value.amount}`}
async function exportAll(){const data=await(await fetch('/api/lazy-disclosure/export-all')).json();exportCount.value=data.count}
async function validate(){try{await form.value.validate()}catch(errors){validationErrors.value=Object.keys(errors).length}}
const RemoteDetail=defineComponent({props:{id:String},emits:['saved'],setup(props,{emit}){const data=ref(null),note=ref('');onMounted(async()=>data.value=await(await fetch(`/api/lazy-disclosure/detail/${props.id}`)).json());return()=>h('section',{class:'remote-detail','data-resource':props.id},[h('p',{},data.value?`${data.value.name} · CNY ${data.value.amount}`:'加载中…'),h('input',{'aria-label':props.id+'说明',value:note.value,onInput:event=>note.value=event.target.value}),h('button',{type:'button',onClick:async()=>{data.value=await(await fetch(`/api/lazy-disclosure/detail/${props.id}`,{method:'POST'})).json();emit('saved',{id:props.id,...data.value})}},'保存该项')])}})
onMounted(()=>{window.fixture={toggleRow:index=>table.value.toggleRowExpansion(tableRows[index]),showDynamic:()=>dynamicExpanded.value=true}})
</script>
<style scoped>main{max-width:1000px;margin:20px auto;color:#334155;font:14px Arial}details{border:1px solid #cbd5e1;border-radius:8px;padding:12px;margin:12px 0}summary{cursor:pointer;font-weight:600}h2{font-size:22px}.remote-detail{padding:12px;background:#f8fafc}.remote-detail input{margin-right:12px;padding:5px;border:1px solid #cbd5e1;border-radius:4px}#validation{margin-top:20px;border-top:1px solid #e2e8f0}#save-result{color:#15803d}</style>
'''

def run():
    FIXTURE.parent.mkdir(exist_ok=True)
    FIXTURE.write_text(SOURCE,encoding='utf-8')
    module=urlopen(BASE+'/tmp/lazy-disclosure-fixture.vue',timeout=30).read().decode()
    vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',module).group(1)
    html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><div id="app"></div><script type="module">import {createApp} from VUE;import Fixture from '/tmp/lazy-disclosure-fixture.vue';createApp(Fixture).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue))
    calls=[];versions={}
    def api(route):
        path=route.request.url.split('/api/lazy-disclosure/')[1];calls.append((route.request.method,path))
        if path=='export-all':data={'count':3}
        else:
            key=path.rsplit('/',1)[-1]
            if route.request.method=='POST':versions[key]=versions.get(key,0)+1
            data={'name':'项目明细' if key!='history' else '历史记录','amount':'700.00' if versions.get(key) else '636.00'}
        route.fulfill(content_type='application/json',body=json.dumps(data,ensure_ascii=False))
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True)
            page=browser.new_page(viewport={'width':1280,'height':1100});errors=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.route(BASE+'/api/lazy-disclosure/**',api)
            page.route(BASE+'/lazy-disclosure-test',lambda route:route.fulfill(content_type='text/html',body=html))
            page.goto(BASE+'/lazy-disclosure-test');expect(page.get_by_role('heading',name='客户项目与单据')).to_be_visible()
            page.wait_for_timeout(200);assert calls==[],calls
            output=ROOT/'frontend/public/help/20261208';output.mkdir(parents=True,exist_ok=True)
            page.locator('main').screenshot(path=str(output/'disclosures-summary-first.png'))
            page.locator('#export').click();expect(page.locator('#export-result')).to_have_text('已导出 3 个项目');assert calls==[('GET','export-all')]
            page.locator('#orders>summary').click();expect(page.locator('[data-resource=orders]')).to_contain_text('636.00')
            assert ('GET','detail/attachments') not in calls
            page.get_by_role('textbox',name='orders说明').fill('保留本次填写')
            page.locator('#orders>summary').click();page.locator('#orders>summary').click()
            expect(page.get_by_role('textbox',name='orders说明')).to_have_value('保留本次填写');assert calls.count(('GET','detail/orders'))==1,calls
            page.locator('[data-resource=orders]').get_by_role('button',name='保存该项').click();expect(page.locator('#save-result')).to_contain_text('700.00')
            expect(page.locator('#orders>summary')).to_contain_text('700.00')
            assert not any('customer' in path or 'history' in path for _,path in calls)
            page.locator('#attachments>summary').click();expect(page.locator('[data-resource=attachments]')).to_contain_text('636.00')
            header=page.locator('.el-collapse-item__header',has_text='演示客户').first;header.click();expect(page.locator('[data-resource=customer]')).to_contain_text('636.00');header.click();header.click();assert calls.count(('GET','detail/customer'))==1,calls
            page.evaluate('fixture.toggleRow(0)');expect(page.locator('[data-resource=row-one]')).to_contain_text('636.00');page.evaluate('fixture.toggleRow(0)');page.evaluate('fixture.toggleRow(0)');assert calls.count(('GET','detail/row-one'))==1,calls
            assert ('GET','detail/row-two') not in calls
            page.locator('#validate').click();expect(page.locator('#validation-result')).to_have_text('2')
            page.locator('#dynamic>summary').click();expect(page.locator('[data-resource=history]')).to_contain_text('636.00')
            page.wait_for_timeout(200);page.locator('main').screenshot(path=str(output/'disclosures-details-cached.png'))
            assert not errors,errors
            print(json.dumps({'initial_detail_requests':0,'cache_reopen':'passed','isolated_edit':'passed','native_and_dynamic_and_collapse_and_table':'passed','hidden_form_validation':2,'export_without_expand':3,'errors':errors},ensure_ascii=False))
            browser.close()
    finally:FIXTURE.unlink(missing_ok=True)

if __name__=='__main__':run()
