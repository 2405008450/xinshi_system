import json
import re
from urllib.request import urlopen
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BASE='http://localhost:3000'
source=urlopen(BASE+'/src/components/common/searchableControls.js', timeout=20).read().decode()
dep=lambda name:json.dumps(re.search(r'from ["\']([^"\']*/'+name+r'\.js[^"\']*)',source).group(1))
html='''<!doctype html><meta charset="UTF-8"><link rel="stylesheet" href="/node_modules/element-plus/dist/index.css">
<style>main{padding:30px;display:grid;gap:24px;font:16px sans-serif}.test-row{display:flex;gap:20px}</style>
<div id="app"></div><script type="module">
import {createApp,h,reactive} from VUE;import {ElOption} from ELEMENT;
import {SearchSelect,SearchSelectV2,SearchCascader} from '/src/components/common/searchableControls.js';
import HeaderFilter from '/src/components/common/ConfiguredColumnHeaderFilter.vue';
const options=[{value:0,label:'甲'},{value:1,label:'乙'},{value:2,label:'丙'},{value:3,label:'丁'},{value:4,label:'戊'},{value:5,label:'己'}];
const state=window.state=reactive({single:0,multiple:[],virtual:[],virtualSingle:0,cascade:[],cascadeSingle:[],remote:[],filter:[],saves:0});
const field=(key,component,extra={})=>h('div',{class:'test-row'},[h('label',key),h(component,{id:key,ref:c=>window[key+'Control']=c,modelValue:state[key],popperClass:'test-'+key,'onUpdate:modelValue':v=>state[key]=v,onChange:()=>state.saves++,filterable:true,style:'width:300px',...extra},{default:()=>component===SearchSelect?options.map(o=>h(ElOption,o)):null})]);
createApp({render:()=>h('main',[
h('h2','下拉选好后按 Enter 确认'),field('single',SearchSelect),field('multiple',SearchSelect,{multiple:true}),
field('virtual',SearchSelectV2,{multiple:true,options}),field('virtualSingle',SearchSelectV2,{options}),
field('cascade',SearchCascader,{props:{multiple:true,emitPath:false},options:[{value:'root',label:'部门',children:options}]}),
field('cascadeSingle',SearchCascader,{props:{emitPath:false},options:[{value:'root',label:'部门',children:options}]}),
field('remote',SearchSelect,{multiple:true,remote:true,remoteMethod:()=>{}}),
h(HeaderFilter,{definition:{key:'person',label:'人员',type:'select',options},modelValue:state.filter,'onUpdate:modelValue':v=>state.filter=v}),
h('button',{id:'outside'},'其他操作')])}).mount('#app');
</script>'''.replace('from VUE','from '+dep('vue')).replace('from ELEMENT','from '+dep('element-plus'))
with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge')
 page=browser.new_page(viewport={'width':1250,'height':950})
 page.route('**/select-enter-test',lambda route:route.fulfill(content_type='text/html',body=html))
 page.on('pageerror',lambda error:print('PAGEERROR',str(error),flush=True))
 page.goto(BASE+'/select-enter-test')
 def select_root(key):
  return page.locator('.el-select').filter(has=page.locator('#'+key))
 def open_select(key):
  print('OPEN',key,flush=True)
  select_root(key).click()
  pop=page.locator('.el-popper.test-'+key+':visible')
  expect(pop).to_be_visible()
  return pop
 pop=open_select('single')
 pop.get_by_text('乙',exact=True).click()
 assert page.evaluate('state.single')==0, '单选鼠标点选不应提交'
 expect(pop).to_be_visible()
 page.keyboard.press('Enter')
 page.wait_for_function('state.single===1')
 expect(pop).not_to_be_visible()
 for key in ['multiple','virtual','remote']:
  pop=open_select(key)
  pop.get_by_text('甲',exact=True).first.click()
  pop.get_by_text('乙',exact=True).first.click()
  assert page.evaluate('(key)=>state[key]',key)==[],key
  page.keyboard.press('Enter')
  page.wait_for_function('(key)=>JSON.stringify(state[key])==="[0,1]"',arg=key)
  expect(pop).not_to_be_visible()
 pop=open_select('virtualSingle')
 pop.get_by_text('丙',exact=True).click()
 assert page.evaluate('state.virtualSingle')==0
 page.keyboard.press('Enter')
 page.wait_for_function('state.virtualSingle===2')
 for key in ['cascade','cascadeSingle']:
  page.locator('.el-cascader').nth(0 if key=='cascade' else 1).click()
  pop=page.locator('.el-popper.test-'+key+':visible')
  pop.get_by_text('部门',exact=True).click()
  if key=='cascade':pop.get_by_text('乙',exact=True).locator('..').locator('.el-checkbox').click()
  else:pop.get_by_text('乙',exact=True).click()
  assert page.evaluate('(key)=>state[key]',key)==[],key
  page.keyboard.press('Enter')
  page.wait_for_function('(key)=>JSON.stringify(state[key])===(key==="cascade"?"[1]":"1")',arg=key)
  expect(pop).not_to_be_visible()
 pop=open_select('multiple');pop.get_by_text('丙',exact=True).first.click();page.keyboard.press('Escape')
 assert page.evaluate('state.multiple')==[0,1]
 pop=open_select('single');pop.get_by_text('丁',exact=True).click();page.locator('#outside').click()
 assert page.evaluate('state.single')==1
 pop=open_select('single');page.keyboard.press('ArrowDown');page.keyboard.press('Enter');expect(pop).not_to_be_visible()
 # 表头复选浮窗不依赖鼠标点确认，Enter 直接应用全部暂选。
 page.get_by_role('button',name='人员筛选',exact=True).click()
 header=page.locator('.column-header-filter-popover:visible')
 header.get_by_text('甲',exact=True).click()
 header.get_by_text('乙',exact=True).click()
 assert page.evaluate('state.filter')==[]
 page.keyboard.press('Enter')
 page.wait_for_function('JSON.stringify(state.filter)==="[0,1]"')
 expect(header).not_to_be_visible()
 pop=open_select('multiple');pop.get_by_text('丙',exact=True).first.click()
 select_root('multiple').locator('input').first.dispatch_event('compositionstart')
 select_root('multiple').locator('input').first.dispatch_event('keydown',{'key':'Enter','code':'Enter','isComposing':True,'keyCode':229})
 assert page.evaluate('state.multiple')==[0,1]
 expect(pop).to_be_visible()
 select_root('multiple').locator('input').first.dispatch_event('compositionend',{'data':''})
 page.keyboard.press('Escape')
 output=Path('frontend/public/help/keyboard-select');output.mkdir(parents=True,exist_ok=True)
 pop=open_select('multiple');pop.get_by_text('丙',exact=True).first.click()
 page.screenshot(path=str(output/'enter-confirm.png'))
 page.keyboard.press('Enter')
 browser.close()
print('PASS 单选、多选、远程、虚拟、级联、取消及键盘确认')
