import test from 'node:test'
import assert from 'node:assert/strict'
import {createLazyFormSections,registerLazySection,materializeFormSections,settleFormComponents} from '../src/utils/lazyFormSections.js'

test('校验时补齐嵌套分区，已加载分区不重复初始化',async()=>{
 const sections=createLazyFormSections();let outer=false,inner=false,calls=0
 sections.register(()=>{if(outer)return false;outer=true;calls++;sections.register(()=>{if(inner)return false;inner=true;calls++;return true});return true})
 assert.equal(calls,0);await sections.ensureAll();assert.equal(calls,2);await sections.ensureAll();assert.equal(calls,2)
})
test('校验等待已揭示的异步字段组件，加载失败时不允许跳过字段保存',async()=>{
 let loaded=false
 assert.equal(await settleFormComponents({type:{__asyncLoader:async()=>{loaded=true}}}),true)
 assert.equal(loaded,true)
 await assert.rejects(settleFormComponents({type:{__asyncLoader:async()=>{throw new Error('区块加载失败')}}}),/区块加载失败/)
})
test('字段搜索只创建当前窗口的隐藏页签，不触碰其他窗口',async()=>{
 let own=false,other=false;const local={},foreign={},root={contains:element=>element===local}
 const stop=registerLazySection(()=>local,()=>{if(own)return false;own=true;return true})
 const stopOther=registerLazySection(()=>foreign,()=>{other=true;return false})
 await materializeFormSections(root);assert.equal(own,true);assert.equal(other,false);stop();stopOther()
})
