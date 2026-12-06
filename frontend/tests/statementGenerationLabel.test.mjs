import test from 'node:test'
import assert from 'node:assert/strict'
import {statementGenerationLabel as label} from '../src/utils/statementGenerationLabel.js'
test('preview and direct generation follow four requested states',()=>{
  assert.equal(label(),'生成对账单')
  assert.equal(label({previewReady:true}),'按预览生成')
  assert.equal(label({previewReady:true,previewGenerated:true}),'再次生成对账单')
  assert.equal(label({directGenerated:true}),'再次生成对账单')
  assert.equal(label({previewReady:true,previewGenerated:true,directGenerated:true}),'再次生成对账单')
  assert.equal(label({previewGenerated:true}),'再次生成对账单')
})
