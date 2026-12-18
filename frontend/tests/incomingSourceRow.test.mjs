import assert from 'node:assert/strict'
import test from 'node:test'
import { sourceRowFields, sourceTableRequest, searchSourceTable } from '../src/utils/incomingSourceRow.js'

const cells = (...texts) => texts.map(text => ({ text }))
const fields = (table, row) => sourceRowFields(table, row).map(({ label, value }) => [label, value])

const bank = {
  layout: 'bank_columns',
  rows: [
    cells('交易时间', '收入', '支出', '对方户名', '自定义列', '备注', '备注'),
    cells('2026-12-15 09:08:07', '+1,230.5000', '', '甲公司', '自定义值', '第一行\n第二行', '补充说明'),
    cells('2026-12-16 10:11:12', '88.00', '', '乙公司', '另一笔', '乙备注', ''),
  ],
}

test('还原表按行跨列搜索且保留表头和原行号，金额可省略千分符', () => {
  const result = searchSourceTable(bank, '乙备注 88 12-16 乙公司')
  assert.deepEqual(result.map(row=>row.number), [1,3])
  assert.equal(result[0].header,true)
  assert.deepEqual(result[1].cells.filter(c=>c.hit).map(c=>c.text),
    ['2026-12-16 10:11:12','88.00','乙公司','乙备注'])
  assert.deepEqual(searchSourceTable(bank,'1230.5 甲公司').map(row=>row.number),[1,2])
  assert.deepEqual(searchSourceTable(bank,'甲公司 乙备注'),[])
  assert.deepEqual(searchSourceTable(bank,'  ').map(row=>row.cells),bank.rows)
})

test('复读前后的文字均可查，忽略识别空格和英文大小写，符号按原文匹配', () => {
  const table = {layout:'aligned',rows:[
    [{text:'Acme 广 州',ocr_original:'初读',ocr_candidates:['新读']},{text:'10%_.*'}],
    cells('ACME 公司','100元'),
  ]}
  for (const kw of ['acme 广州','初读','新读','%_.*']) {
    assert.deepEqual(searchSourceTable(table,kw).map(row=>row.number),[1])
  }
  assert.deepEqual(searchSourceTable(table,'a.*e'),[])
})

test('过滤合并格的首行后保留共享日期、跨列宽度，清空搜索不改变原表', () => {
  const table = {layout:'grid',rows:[
    cells('交易时间','对方户名','收入'),
    [{text:'12月17日',rowspan:3},{text:'甲',colspan:2},{text:'1.00'}],
    [{text:'乙',colspan:2},{text:'2.00'}],
    [{text:'乙',colspan:2},{text:'3.00'}],
  ]}
  const result=searchSourceTable(table,'乙 12月17')
  assert.deepEqual(result.map(row=>row.number),[1,3,4])
  assert.equal(result[1].cells[0].text,'12月17日')
  assert.equal(result[1].cells[0].rowspan,2)
  assert.equal(result[1].cells[1].colspan,2)
  assert.deepEqual(result[2].cells.map(c=>c.text),['乙','3.00'])
  assert.deepEqual(table.rows[1][0],{text:'12月17日',rowspan:3})
})

test('原表按表头顺序展示所有列，保留金额原文、换行、空值和同名列', () => {
  assert.deepEqual(fields(bank, { account: 'gz_gf', line: 2 }), [
    ['交易时间', '2026-12-15 09:08:07'],
    ['收入', '+1,230.5000'],
    ['支出', '-'],
    ['对方户名', '甲公司'],
    ['自定义列', '自定义值'],
    ['备注', '第一行\n第二行'],
    ['备注', '补充说明'],
  ])
})

test('历史行按从 1 开始的 source_line 定位，未指定原行时按 line 定位', () => {
  const row = { account: 'gz_gf', line: 2, source_line: 3 }
  assert.deepEqual(fields(bank, row), [
    ['交易时间', '2026-12-16 10:11:12'],
    ['收入', '88.00'],
    ['支出', '-'],
    ['对方户名', '乙公司'],
    ['自定义列', '另一笔'],
    ['备注', '乙备注'],
    ['备注', '-'],
  ])
  assert.deepEqual(fields(bank, { account: 'gz_gf', line: 0 }), [])
})

test('旧版记录没有整张表时，使用原行单元格并保留空值位置', () => {
  const row = { account: 'gz_gf', line: 2, original_cells: ['原文', ''] }
  assert.deepEqual(fields(null, row).map(([, value]) => value), ['原文', '-'])
})

test('覆盖记录必须读取原版本，包括序号为零的提取记录', () => {
  const row = { account:'gz_gf', receipt:'old-receipt', image:'old-file', line:3 }
  assert.deepEqual(sourceTableRequest(row).params, { line:3 })
  assert.equal(sourceTableRequest({ ...row, archived_override:true }), null)
  assert.equal(sourceTableRequest({ ...row, line:-1, source_line:3 }), null)
  assert.deepEqual(sourceTableRequest({ ...row, archived_override:true, source_event:0 }), {
    url:'/finance-payment-screenshots/gz_gf/old-receipt/source/old-file',
    params:{ line:3, event_index:0 },
  })
})

test('单笔手机原表包含全部行，多笔图按本笔取值', () => {
  const single = { rows:[cells('收支详情'), cells('+2,030.00'), cells('交易渠道','网银')] }
  assert.deepEqual(fields(single,{ account:'zzf_icbc', line:2 }).map(([,v])=>v), ['收支详情','+2,030.00','网银'])
  const multi = { rows:[cells('12月16日'), cells('*甲','￥70.00'), cells('12:34:56'), cells('*乙','￥60.00')] }
  assert.deepEqual(fields(multi,{ account:'lulu', line:2 }).map(([,v])=>v), ['12月16日','*甲  ￥70.00','12:34:56'])
  const mobile = { layout:'pingan_mobile', rows:[cells('对方户名','对方账号'), cells('客户甲','1234')] }
  mobile.rows[1][0].ocr_lines = [['客户甲'],['尾号 1234','跨行转账']]
  assert.deepEqual(fields(mobile,{ account:'sz_pa_mobile', line:2 }).at(-1), ['本笔原文','客户甲\n尾号 1234  跨行转账'])
})

test('合并单元格继承上一笔共享的交易日期，户名和收入仍只取本笔', () => {
  const table = {
    layout: 'grid',
    columns: 4,
    rows: [
      [{ text: '交易日期' }, { text: '对方户名', colspan: 2 }, { text: '收入' }],
      [{ text: '2026-12-15', rowspan: 2 }, { text: '上一笔客户', colspan: 2 }, { text: '75.00' }],
      [{ text: '本笔客户', colspan: 2 }, { text: '2,000.00' }],
    ],
  }
  const result = fields(table, { account: 'gz_gf', line: 3 })
  assert.deepEqual(result, [
    ['交易日期', '2026-12-15'],
    ['对方户名', '本笔客户'],
    ['收入', '2,000.00'],
  ])
})
