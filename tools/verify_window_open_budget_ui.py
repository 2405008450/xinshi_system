"""隔离测量真实公共窗口：包括绘制与可操作控件，不向业务接口写入数据。"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.stdout.reconfigure(encoding='utf-8')
BASE='http://localhost:3000'
FIXTURE=ROOT/'frontend/tmp/window-budget-fixture.vue'
SOURCE='''<template><main>
<button id="open" @click="start">打开窗口</button>
<DraggableFormDialog v-model="visible" title="性能验收窗口" :invoice-opening-notice="invoice" help-scope="none" width="900px" destroy-on-close>
 <AppForm v-if="form" ref="formRef" :model="model" :saved-sync-enabled="false">
  <el-form-item label="首屏名称"><el-input v-model="model.name" aria-label="首屏名称" /></el-form-item>
  <details id="closed"><summary>低频字段（展开再加载）</summary>
   <el-form-item v-for="index in count" :key="index" :label="'低频字段'+index" :prop="'field'+index" :rules="[{required:true,message:'必填',trigger:'blur'}]">
    <el-input v-model="model['field'+index]" />
   </el-form-item>
  </details>
 </AppForm>
 <el-table v-else-if="table" :data="rows" height="400" border><el-table-column v-for="index in 12" :key="index" :label="'列'+index" :prop="'field'+index" /></el-table>
 <input v-else aria-label="首屏名称" value="可操作内容" />
 <template #footer><button id="validate" @click="validate">保存</button><button @click="visible=false">关闭</button></template>
</DraggableFormDialog></main></template>
<script setup>
import {computed,ref,reactive,nextTick} from 'vue'
import DraggableFormDialog from '/src/components/common/DraggableFormDialog.vue'
import AppForm from '/src/components/common/AppForm.vue'
const query=new URLSearchParams(location.search),form=query.has('form'),table=query.has('table'),invoice=query.has('invoice'),count=Number(query.get('count')||150)
const visible=ref(false),model=reactive({name:'首屏业务内容'}),formRef=ref()
const rows=Array.from({length:100},(_,i)=>Object.fromEntries(Array.from({length:12},(_,j)=>['field'+(j+1),'内容'+i])))
function start(){window.openStarted=performance.now();visible.value=true}
async function validate(){try{await formRef.value.validate()}catch{}window.validatedFields=document.querySelector('.el-dialog').querySelectorAll('.el-form-item').length}
window.fixture={model,visible,formRef}
</script>'''

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--label',default='baseline');parser.add_argument('--assert-budget',action='store_true');parser.add_argument('--original',action='store_true');parser.add_argument('--help-shots',action='store_true');parser.add_argument('--repeats',type=int,default=3);args=parser.parse_args()
 FIXTURE.parent.mkdir(exist_ok=True)
 source=SOURCE;originals=[]
 if args.original:
  for component in ['DraggableFormDialog','AppForm']:
   original=subprocess.check_output(['git','show','HEAD:frontend/src/components/common/'+component+'.vue'],cwd=ROOT).decode('utf-8')
   original=original.replace("'./","'/src/components/common/").replace('"./','"/src/components/common/')
   original=original.replace("'../../utils/","'/src/utils/").replace('"../../utils/','"/src/utils/')
   path=FIXTURE.parent/('window-original-'+component+'.vue');path.write_text(original,encoding='utf-8');originals.append(path)
   source=source.replace('/src/components/common/'+component+'.vue','/tmp/'+path.name)
 FIXTURE.write_text(source,encoding='utf-8')
 try:
  module=urlopen(BASE+'/tmp/window-budget-fixture.vue',timeout=40).read().decode()
  vue=re.search(r'from ["\']([^"\']*/vue\.js[^"\']*)',module).group(1)
  html='''<meta charset="utf-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css"><link rel="stylesheet" href="/src/styles/theme.css"><div id="app"></div><script type="module">import {createApp} from VUE;import Fixture from '/tmp/window-budget-fixture.vue';createApp(Fixture).mount('#app')</script>'''.replace('from VUE','from '+json.dumps(vue))
  results=[]
  with sync_playwright() as p:
   browser=p.chromium.launch(channel='msedge')
   for name,query in [('plain',''),('invoice','?invoice=1'),('folded-form','?form=1&count=150'),('list-100x12','?table=1')]:
    print('MEASURE '+name,flush=True)
    samples=[]
    for _ in range(args.repeats):
     page=browser.new_page(viewport={'width':1440,'height':960})
     page.on('pageerror',lambda error:print('PAGEERROR '+str(error),flush=True))
     page.add_init_script("localStorage.setItem('user_id','');sessionStorage.clear();localStorage.removeItem('finance-opening-notice:invoice')")
     page.route(BASE+'/api/**',lambda route:route.fulfill(json={'items':[],'total':0}))
     page.route(BASE+'/window-budget-test*',lambda route:route.fulfill(content_type='text/html',body=html))
     page.goto(BASE+'/window-budget-test'+query)
     page.locator('#open').click()
     try:page.wait_for_function("!![...document.querySelectorAll('.el-dialog input,.el-dialog .el-table__body td')].find(el=>el.getClientRects().length)",timeout=15000)
     except Exception:
      print(page.locator('body').inner_text()[:1500],flush=True)
      (ROOT/'tmp/window-budget-error.html').write_text(page.content(),encoding='utf-8')
      page.screenshot(path=str(ROOT/'tmp/window-budget-error.png'))
      raise
     await_paint='''async()=>{await new Promise(requestAnimationFrame);await new Promise(requestAnimationFrame);const root=document.querySelector('.el-dialog');const input=[...root.querySelectorAll('input')].find(el=>el.getClientRects().length);input?.focus();return {ms:performance.now()-window.openStarted,fields:root.querySelectorAll('.el-form-item').length,controls:root.querySelectorAll('input').length}}'''
     result=page.evaluate(await_paint);samples.append(result)
     if name=='folded-form':
      shots=ROOT/'frontend/public/help/window-performance'
      if args.help_shots and len(samples)==1:
       shots.mkdir(parents=True,exist_ok=True);page.screenshot(path=str(shots/'folded-fields.png'))
      page.locator('#validate').click();page.wait_for_function('window.validatedFields>0',timeout=10000)
      assert page.evaluate('window.validatedFields')==151
      if args.help_shots and len(samples)==1:
       page.locator('#closed').evaluate('el=>el.open=true');page.locator('#closed input').first.wait_for(state='visible');page.screenshot(path=str(shots/'expanded-fields.png'))
     page.close()
    results.append({'case':name,'samples':samples,'max_ms':round(max(item['ms'] for item in samples),1)})
   browser.close()
  out=ROOT/'tmp'/('window-budget-'+args.label+'.json');out.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
  print(json.dumps(results,ensure_ascii=False),flush=True)
  if args.assert_budget:assert all(row['max_ms']<1000 for row in results),results
 finally:
  FIXTURE.unlink(missing_ok=True)
  for path in originals:path.unlink(missing_ok=True)
if __name__=='__main__':main()
