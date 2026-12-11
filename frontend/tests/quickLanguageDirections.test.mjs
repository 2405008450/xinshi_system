import test from 'node:test'
import assert from 'node:assert/strict'
import {cleanExcelLanguageText, pastedLanguageEntries, contiguousLanguageScore, matchPastedLanguages} from '../src/utils/quickLanguageDirections.js'

test('Excel 行列、空白及重复目标语种清理，不破坏英文语种中的空格',()=>{
  assert.equal(cleanExcelLanguageText('"English (US)"\t法语\r\n\t德语\u00a0'), 'English (US)\n法语\n德语')
  assert.deepEqual(pastedLanguageEntries('法语\t德语\n法语；English (US),english(us)'),['法语','德语','English (US)'])
})
test('只认连续公共字符串，2/3 包含临界值且对双方均生效',()=>{
  assert.equal(contiguousLanguageScore('abc','abd'),2/3)
  assert.equal(contiguousLanguageScore('葡萄牙','葡萄牙语'),.75)
  assert.equal(contiguousLanguageScore('abc','axbyc'),0)
  assert.equal(contiguousLanguageScore('英语','美国英语'),0)
  assert.equal(contiguousLanguageScore('','法语'),0)
})
test('目录去重、别名匹配、歧义保留且无匹配不擅自新增',()=>{
  const catalog=[{label:'英语（美国）',aliases:['English','英文']},{label:'英语（英国）',aliases:['English','英文']},{label:'法语',nameEn:'French'},{label:'法语'}, {label:'已停用',isActive:false}]
  const result=matchPastedLanguages('English\t法语\n未知语种\n已停用',catalog)
  assert.deepEqual(result[0].candidates.map(item=>item.label).sort(),['英语（美国）','英语（英国）'].sort())
  assert.equal(result[1].candidates.length,1)
  assert.equal(result[2].candidates.length,0)
  assert.equal(result[3].candidates.length,0)
  assert.equal(catalog.length,5)
})
