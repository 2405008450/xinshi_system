import test from 'node:test'
import assert from 'node:assert/strict'
import { talentLanguageContext, languageContextSegments } from '../src/utils/talentLanguageContext.js'

test('证书命中展示原文和来源，没有语言能力也能解释筛选结果',()=>{
  const rows=talentLanguageContext({languageSkills:[],certificates:[{name:'大学英语六级',languageLabel:'英语',issuer:'考试委员会'}]},'英语')
  assert.equal(rows[0].source,'证书信息');assert.equal(rows[0].matched,true)
  assert.equal(rows[0].context,'大学英语六级；证书语言：英语；颁发机构：考试委员会')
})
test('外语按登记顺序标示，未登记顺序不推定第一外语，母语单独标示',()=>{
  const rows=talentLanguageContext({languageSkills:[{languageLabel:'韩语',role:'foreign',priority:1},{languageLabel:'英语',role:'foreign',priority:2},{languageLabel:'法语',role:'foreign',priority:0},{languageLabel:'中文',role:'native'}]},'英语')
  assert.equal(rows[0].source,'语言情况 · 第2外语');assert.equal(rows[0].matched,true)
  assert.ok(rows.some(row=>row.source==='语言情况 · 第1外语'))
  assert.ok(rows.some(row=>row.source==='语言情况 · 外语（顺序未明确）'))
  assert.ok(rows.some(row=>row.source==='语言情况 · 母语'))
})
test('多关键词分别命中、包含匹配、特殊字符只按纯文本高亮',()=>{
  const rows=talentLanguageContext({certificates:[{name:'英语六级',issuer:'委员会'}]},'英语 委员会')
  assert.equal(rows[0].matched,true)
  const text='English [A+] <b>ENGLISH</b>'
  const segments=languageContextSegments(text,'english [A+] <b>')
  assert.equal(segments.map(item=>item.text).join(''),text)
  assert.equal(segments.filter(item=>item.matched).map(item=>item.text).join('|'),'English|[A+]|<b>ENGLISH')
})
