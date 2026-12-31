import test from 'node:test'
import assert from 'node:assert/strict'
import { h, Fragment } from 'vue'
import { ElOption, ElOptionGroup } from 'element-plus'
import { filterSearchOptions, filterSearchData, SearchSelect, SearchCascader, SearchTransfer, countDataOptions } from '../src/components/common/searchableControls.js'

function renderControl(component, attrs = {}, slots = {}) {
  return component.setup({}, { attrs, slots, expose() {} })
}

test('可搜索多选默认清空关键词，兼容显式的两种属性写法', () => {
  const attrs = { multiple: true, filterable: true }
  assert.equal(renderControl(SearchSelect, attrs)().props.reserveKeyword, false)
  for (const key of ['reserveKeyword', 'reserve-keyword']) {
    for (const value of [true, false, '']) {
      const props = renderControl(SearchSelect, { ...attrs, [key]: value })().props
      assert.equal(props[key], value)
      const otherKey = key === 'reserveKeyword' ? 'reserve-keyword' : 'reserveKeyword'
      assert.equal(Object.hasOwn(props, otherKey), false)
    }
  }
})

test('底层清空查询时恢复全部候选项，保留选中值和事件', () => {
  const selected = ['严韵']
  let changed
  const onChange = value => { changed = value }
  const render = renderControl(SearchSelect, { multiple: true, filterable: true, modelValue: selected, onChange }, {
    default: () => ['严韵', '刘峰'].map(value => h(ElOption, { value, label: value, key: value })),
  })
  render().props.filterMethod('严')
  assert.deepEqual(render().children.default().map(node => node.props.value), ['严韵'])
  render().props.filterMethod('')
  const restored = render()
  assert.deepEqual(restored.children.default().map(node => node.props.value), ['严韵', '刘峰'])
  assert.equal(restored.props.modelValue, selected)
  restored.props.onChange(['刘峰'])
  assert.deepEqual(changed, ['刘峰'])
})

test('远程和自定义过滤仍由调用方负责，其他控件不注入多选配置', () => {
  const filterMethod = () => {}
  const remoteMethod = () => {}
  const remote = renderControl(SearchSelect, { multiple: true, filterable: true, remote: true, remoteMethod })()
  assert.equal(remote.props.reserveKeyword, false)
  assert.equal(remote.props.remoteMethod, remoteMethod)
  assert.equal(remote.props.filterMethod, undefined)
  assert.equal(renderControl(SearchSelect, { filterable: true, filterMethod })().props.filterMethod, filterMethod)
  assert.equal(renderControl(SearchSelect, { filterable: true, 'filter-method': filterMethod })().props['filter-method'], filterMethod)
  for (const component of [SearchCascader, SearchTransfer]) {
    assert.equal(Object.hasOwn(renderControl(component, { filterable: true })().props, 'reserveKeyword'), false)
  }
})

test('虚拟下拉也支持分组、多关键词、顺序不限和普通通配符',()=>{
 const source=[{label:'分组',options:[{value:1,label:'BB-AA'},{value:2,label:'AA only'},{value:3,label:'100%_X'}]}]
 assert.deepEqual(filterSearchData(source,'aa bb')[0].options.map(row=>row.value),[1])
 assert.deepEqual(filterSearchData(source,'% _')[0].options.map(row=>row.value),[3])
 assert.equal(source[0].options.length,3)
})

test('下拉分组和 v-for Fragment 过滤选项，保留顺序、键和值', () => {
  const options = ['AABB', 'AAA BBB', 'only AA'].map(value => h(ElOption, { value, label: value, key: value }))
  const input = [h(ElOptionGroup, { label: '组' }, { default: () => [h(Fragment, null, options)] })]
  const filtered = filterSearchOptions(input, 'AA BB')[0].children.default()[0].children
  assert.deepEqual(filtered.map(node => node.props.value), ['AABB', 'AAA BBB'])
  assert.deepEqual(filtered.map(node => node.key), ['AABB', 'AAA BBB'])
  assert.equal(input[0].children.default()[0].children.length, 3)
  assert.equal(filterSearchOptions(options, '% _').length, 0)
  assert.equal(filterSearchOptions(options, '').length, 3)
})

for(const remote of [false,true])test(`ElSelect 延后收集选项时不执行父插槽（${remote?'远程':'本地'}搜索）`,()=>{
  let rendering=false,calls=0
  const render=SearchSelect.setup({}, {attrs:{filterable:true,remote},slots:{default:()=>{
    assert.equal(rendering,true,'父插槽只能在渲染期间求值')
    calls++
    return [h(ElOption,{value:'A',label:'A'})]
  }},expose:()=>{}})
  rendering=true
  const select=render()
  rendering=false
  assert.equal(select.children.default().length,1)
  assert.equal(select.children.default().length,1)
  assert.equal(calls,1)
})

test('按可选项总数计数，分组标题不算选项，严格级联允许选择父节点',()=>{
  const options=Array.from({length:5},(_,value)=>({value,label:String(value)}))
  assert.equal(countDataOptions([{label:'分组',options}]),5)
  assert.equal(countDataOptions([{value:'部门',children:options}],{},true),5)
  assert.equal(countDataOptions([{value:'部门',children:options}],{checkStrictly:true},true),6)
  assert.equal(countDataOptions([{id:'部门',items:options.map(item=>({id:item.value}))}],{value:'id',children:'items'},true),5)
})


test('选中内容提供完整文字提示，零值、对象值和调用方标题均保留',()=>{
 const slots={default:()=>[h(ElOption,{value:0,label:'未开票'}),h(ElOption,{value:{id:1},label:'完整客户名称'})]}
 assert.equal(renderControl(SearchSelect,{modelValue:0},slots)().props.title,'未开票')
 assert.equal(renderControl(SearchSelect,{modelValue:{id:1},valueKey:'id'},slots)().props.title,'完整客户名称')
 assert.equal(renderControl(SearchSelect,{modelValue:0,title:'业务说明'},slots)().props.title,'业务说明')
 assert.equal(renderControl(SearchSelect,{modelValue:''},slots)().props.title,undefined)
 const options=[{value:'a',label:'部门甲',children:[{value:'b',label:'人员乙'}]}]
 assert.equal(renderControl(SearchCascader,{modelValue:['a','b'],options})().props.title,'部门甲 / 人员乙')
})

test('显式即时多选直接更新表单，关闭下拉框保留选择且无需二次确认',()=>{
  const events = []
  const attrs = { multiple: true, modelValue: [], 'onUpdate:modelValue': ids => events.push(ids) }
  const render = SearchSelect.setup({ immediateSelection: true }, {
    attrs, slots: { default: () => [h(ElOption, { value: 'a', label: '甲' })] }, expose: () => {},
  })
  const select = render()
  assert.equal(select.children.footer, undefined)
  select.props.onVisibleChange?.(true)
  select.props['onUpdate:modelValue'](['a'])
  select.props.onVisibleChange?.(false)
  assert.deepEqual(events, [['a']])
})

test('单选下拉框点击选项直接更新业务值，仅多选启用确认拦截',()=>{
 const events=[]
 const attrs={modelValue:'',filterable:true,'onUpdate:modelValue':value=>events.push(['update',value]),onChange:value=>events.push(['change',value])}
 const single=renderControl(SearchSelect,attrs,{default:()=>[h(ElOption,{value:'个',label:'个'})]})()
 const footer=single.children.footer().filter(Boolean)
 assert.equal(footer.length,1)
 assert.equal(footer[0].props.class,'select-enter-hint')
 assert.match(footer[0].children,/左键点击.*Enter/)
 single.props['onUpdate:modelValue']('个')
 single.props.onChange('个')
 assert.deepEqual(events,[['update','个'],['change','个']])

 const multiEvents=[]
 const multiAttrs={multiple:true,modelValue:['个'],'onUpdate:modelValue':value=>multiEvents.push(['update',value]),onChange:value=>multiEvents.push(['change',value])}
 const renderMulti=renderControl(SearchSelect,multiAttrs,{default:()=>[h(ElOption,{value:'个',label:'个'}),h(ElOption,{value:'份',label:'份'})]})
 const multi=renderMulti()
 assert.equal(typeof multi.children.footer,'function')
 multi.props.onVisibleChange(true)
 multi.props['onUpdate:modelValue'](['个','份'])
 multi.props.onChange(['个','份'])
 assert.deepEqual(multiEvents,[])
})
