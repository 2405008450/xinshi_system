import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {buildReportTypeTree} from '../src/utils/reportTypeCatalog.js'
import {defaultTypePreferences,moveTypeSiblings,preferenceTree,orderTypeSelection,visibleTypeValues,readTypePreferences,writeTypePreferences} from '../src/utils/reportTypePreferences.js'
const options=[{value:'甲::一',path:['甲','一']},{value:'甲::二',path:['甲','二']},{value:'甲::三',path:['甲','三']},{value:'乙::一',path:['乙','一']}],tree=buildReportTypeTree(options)
test('工作报告类型选择器的搜索框和复选框均不参与全局草稿恢复',()=>{
 const source=readFileSync(new URL('../src/views/schedule/components/ReportTypeSelector.vue',import.meta.url),'utf8')
 const picker=source.match(/<section\b[^>]*class="report-type-selector"[^>]*>([\s\S]*?)<\/section>/)
 assert.ok(picker)
 assert.match(picker[0],/^<section\b[^>]*data-auto-draft="off"/)
 assert.match(picker[1],/v-model="keyword"/)
 assert.match(picker[1],/class="report-type-search-results"[\s\S]*?<el-checkbox\b/)
})
test('同级多选上移下移保持所选之间顺序，不能跨父分类',()=>{
 assert.deepEqual(moveTypeSiblings(['a','b','c','d'],['b','c'],'up'),['b','c','a','d'])
 assert.deepEqual(moveTypeSiblings(['a','b','c','d'],['b','c'],'down'),['a','d','b','c'])
 const preferences=orderTypeSelection(tree,defaultTypePreferences().all,[tree[0].children[2].key],'up')
 const result=preferenceTree(tree,preferences)
 assert.deepEqual(result[0].children.map(node=>node.label),['一','三','二'])
 assert.equal(result[1].children[0].value,'乙::一')
})
test('隐藏上级同时隐藏下级，显示隐藏时可恢复，另一页签不受影响',()=>{
 const prefs=defaultTypePreferences();prefs.all.hidden=[tree[0].key]
 assert.deepEqual(visibleTypeValues(preferenceTree(tree,prefs.all)),['乙::一'])
 const shown=preferenceTree(tree,prefs.all,true)
 assert.equal(shown[0].ownHidden,true);assert.equal(shown[0].children[0].hidden,true)
 assert.equal(visibleTypeValues(preferenceTree(tree,prefs.mine)).length,4)
 prefs.all.hidden=[];assert.equal(visibleTypeValues(preferenceTree(tree,prefs.all)).length,4)
})
test('记忆设置与窗口状态按账号隔离，取消记忆丢弃快照但保留排序隐藏设置',()=>{
 const values=new Map(),storage={getItem:key=>values.get(key),setItem:(key,value)=>values.set(key,value)}
 const prefs=defaultTypePreferences();prefs.remember=true;prefs.all.hidden=[tree[0].key];prefs.snapshot={activeGroup:'all',cascades:{all:{active:[tree[0].key]}}}
 writeTypePreferences(storage,'user-a',prefs)
 assert.deepEqual(readTypePreferences(storage,'user-a').snapshot,prefs.snapshot)
 assert.equal(readTypePreferences(storage,'user-b').remember,false)
 prefs.remember=false;writeTypePreferences(storage,'user-a',prefs)
 assert.equal(readTypePreferences(storage,'user-a').snapshot,null)
 assert.deepEqual(readTypePreferences(storage,'user-a').all.hidden,[tree[0].key])
 values.set('work-report-type-picker:broken','{');assert.equal(readTypePreferences(storage,'broken').remember,false)
})

test('显示隐藏独立于关闭状态记忆，可覆盖旧快照中的历史值',()=>{
 const values=new Map(),storage={getItem:key=>values.get(key),setItem:(key,value)=>values.set(key,value)}
 writeTypePreferences(storage,'owner',{...defaultTypePreferences(),showHidden:true})
 assert.equal(readTypePreferences(storage,'owner').showHidden,true)
 writeTypePreferences(storage,'owner',{...defaultTypePreferences(),showHidden:false,remember:true,snapshot:{showHidden:true}})
 assert.equal(readTypePreferences(storage,'owner').showHidden,false)
})
