import test from 'node:test'
import assert from 'node:assert/strict'
import { buildModuleHelp } from '../src/utils/moduleHelpContent.js'
import { financeWorkflowSections } from '../src/utils/financeWorkflowHelp.js'
import { certificateTypes } from '../src/utils/translationCertificate.js'
import { certificateRulesHelp } from '../src/utils/translationCertificateHelp.js'
import { certificateRecheckHelp } from '../src/utils/dec17OperationsHelp.js'
import { matchesSearchFields } from '../src/utils/searchMatching.js'

test('凯琛帮助区分整份和逐页识别，说明规范化、按组计价与补选版本', () => {
  assert.match(certificateRulesHelp.summary, /全角与半角.*成　绩·单.*计费字符数不变/)
  assert.match(certificateRulesHelp.paragraphs.join(''), /逐页字数.*本页正文.*原文件名.*整组.*剩余页/)
  const split = buildModuleHelp('/translation-details', '笔译项目管理').find(section => section.id === 'translation-page-split')
  assert.match(split.steps.join(''), /逐页识别文件类型二级.*含税单价.*补选版本/)
  assert.doesNotMatch(certificateRecheckHelp.steps.join(''), /不会自动给每页分类/)
})

test('凯琛帮助按识别优先级列全下拉类型，包含份数和人工核实的例外', () => {
  const { headers, rows } = certificateRulesHelp
  const types = rows.map(row => row[0])
  assert.deepEqual(types, ['身份证','成绩单','毕业证/学位证','获奖证书','户口簿','营业执照','结婚证/离婚证','出生证','银行流水','发票','其余各类证明文件'])
  assert.deepEqual([...types].sort(), [...certificateTypes].sort())
  assert.ok(rows.every(row => row.length === headers.length && row.every(Boolean)))
  assert.match(rows[0][1], /同页.*公民身份号码.*出生.*或 18 位身份证号码.*免核实.*身份证.*居民身份证.*不能判定/)
  assert.match(rows[0][2], /公民身份号码.*同页.*出生.*或 18 位.*才计 1 份.*两项都有也只计 1 份.*暂按 1 份.*人工核实/)
  assert.match(certificateRulesHelp.paragraphs.join(''), /两处都配上就计 2 份.*只有一处配上就计 1 份.*整组暂计 1 份/)
  assert.match(rows[0][3], /原页码.*正反面.*合计 1 份.*无需因页数核实/)
  assert.match(rows[1][1], /文件名或正文含“四级”或“六级”.*其余各类证明文件/)
  assert.match(rows[1][3], /“成绩”.*每页正文.*成绩表.*免去多页核实/)
  assert.match(certificateRulesHelp.paragraphs.join(''), /身份证混合文件.*每个类型生成一个下一级子订单.*文件名含“身份证”.*仍归为身份证.*暂按 1 份.*按正文分类.*提示核实/)
  assert.match(rows[2][2], /正文.*毕业证.*学位证.*次数相加.*不重复计/)
  assert.match(rows[2][3], /超过原文件页数的 2 倍.*1 页 2 份无需核实.*1 页 3 份需核实/)
  assert.match(rows[6][2], /正文.*婚证.*2 份/)
  for (const index of [5, 6, 7, 9]) assert.match(rows[index][3], /超过原文件页数的 2 倍/)
  assert.match(rows[9][2], /发票号码.*按页计费/)
  assert.match(rows[3][1], /文件名或正文.*荣誉证书.*聘书/)
  assert.match(certificateRulesHelp.paragraphs.join(''), /成绩表.*聘书.*下一级子订单.*拆分无需核实.*页数超过累计份数/)
  assert.match(rows[3][3], /正文含“奖”/)
  assert.match(rows[4][1], /公民身份号码.*归户口簿/)
  assert.match(rows[4][2], /户主或与户主关系.*右侧.*至少 1 份/)
  assert.match(rows[4][3], /超过份数的 4 倍.*户主数超过页数/)
  assert.match(rows[8][3], /柜台打印版.*下载版/)
  assert.match(rows.at(-1)[3], /普通文件需核对.*身份证.*成绩单.*混合文件.*免去/)
})

test('笔译、子订单、财务和客户管理均可检索同一套规则和核实流程', () => {
  for (const sections of [
    buildModuleHelp('/translation-details', '笔译项目管理'),
    buildModuleHelp('/translation-details', '子订单管理'),
    buildModuleHelp('/finance-management/translation', '笔译财务'),
    buildModuleHelp('/clients', '客户管理'),
    financeWorkflowSections,
  ]) {
    for (const section of [certificateRulesHelp, certificateRecheckHelp]) {
      assert.equal(sections.filter(row => row.id === section.id).length, 1)
    }
    const rules = sections.find(row => row.id === certificateRulesHelp.id)
    assert.ok(matchesSearchFields([rules.title, rules.summary, ...rules.paragraphs, ...rules.rows.flat()], '凯琛 成绩单 需人工核实'))
    const review = sections.find(row => row.id === certificateRecheckHelp.id)
    assert.ok(matchesSearchFields([...review.steps, ...review.paragraphs], '流水号 核实记录 确认更新'))
    assert.match(review.steps.join(''), /核实人和时间.*历史记录未保存触发原因/)
  }
  assert.deepEqual(financeWorkflowSections.find(row => row.id === certificateRulesHelp.id).table.rows, certificateRulesHelp.rows)
  assert.equal(buildModuleHelp('/interpretation-details', '口译项目').some(row => row.id === certificateRulesHelp.id), false)
})
