import test from 'node:test'
import assert from 'node:assert/strict'
import {
  pageLabel, reviewRows, setGroupCategory, splitCertificatePayload, splitGroups, splitPriceText, validDocuments,
} from '../src/utils/pageSplitCertificates.js'
import { changeCertificateCategory, confirmCertificateReview } from '../src/utils/translationCertificate.js'
import { applyOrderCertificate } from '../src/utils/orderCertificateSync.js'
import { showCertificateField } from '../src/utils/certificatePricing.js'

const pages = [1, 2, 3, 4, 5].map(page => ({ page, characters_no_spaces:page * 50, child_no:page === 4 ? 'already' : null }))
const groups = [[1, 3]]
const items = [
  { pages:[1, 3], certificate:{ category:'身份证', documents:1, review:false } },
  { pages:[2, 5], certificate:{ category:'银行流水', documents:2, review:true, review_reasons:['流水共 2 页'] } },
]

test('按已分配页剔除，组别和剩余页顺序须与后端完全一致', () => {
  assert.equal(pageLabel([1, 2, 3, 5]), '1–3、5')
  assert.deepEqual(splitGroups(pages, groups), [[1, 3], [2, 5]])
  assert.deepEqual(splitGroups(pages, [[1], [2], [3], [5]]), [[1], [2], [3], [5]])
  const rows = reviewRows(pages, groups, items)
  assert.deepEqual(rows.map(({ label, remaining, documents, characters }) => [label, remaining, documents, characters]),
    [['1、3', false, 1, 200], ['2、5', true, 2, 350]])
  assert.throws(() => reviewRows(pages, groups, items.slice(0, 1)), /数量不符/)
  assert.throws(() => reviewRows(pages, groups, [...items].reverse()), /页码不符/)
  assert.throws(() => reviewRows(pages, groups, [{pages:[1, 3]}, items[1]]), /份数/)
})

test('暂不选流水版本不会误设单价依据，修改份数后选版和核实仍保留手工值和原因', () => {
  const rows = reviewRows(pages, groups, items)
  const row = rows[1]
  assert.equal(splitCertificatePayload(rows)[1].variant, null)
  row.documents = '3'
  setGroupCategory(row, { ...row.certificate, variant:'下载版' })
  setGroupCategory(row, confirmCertificateReview(row.certificate))
  const cert = splitCertificatePayload(rows)[1]
  assert.equal(cert.variant, '下载版')
  assert.equal(cert.documents, 3)
  assert.equal(cert.review_confirmed, true)
  assert.equal(cert.review, false)
  assert.deepEqual(cert.review_reasons, ['流水共 2 页'])
  assert.equal(items[1].certificate.review, true)
})

test('手选分类按类型确定份数，恢复识别时保留银行版本并恢复原识别份数', () => {
  const [frontBack, bank] = reviewRows(pages, groups, items)
  const change = (row, name) => setGroupCategory(row, changeCertificateCategory(row.certificate, name))
  change(frontBack, '毕业证/学位证')
  assert.equal(frontBack.documents, 2)
  change(frontBack, '身份证')
  assert.equal(frontBack.documents, 1)
  setGroupCategory(bank, { ...bank.certificate, variant:'柜台打印版' })
  change(bank, '户口簿')
  assert.equal(bank.documents, 1)
  assert.ok(!('variant' in bank.certificate))
  change(bank, '银行流水')
  assert.equal(bank.documents, 2)
  assert.equal(bank.certificate.variant, '柜台打印版')
  assert.equal(bank.certificate.review, true)
})

test('人工调整为毕业证/学位证时优先用已识别的证书份数，恢复原分类时还原原份数', () => {
  const extracted = pages.map(row => row.page === 3
    ? {...row, certificate:{category:'毕业证/学位证',documents:3}} : row)
  const [group] = reviewRows(extracted, groups, items)
  setGroupCategory(group, changeCertificateCategory(group.certificate,'毕业证/学位证'))
  assert.equal(group.documents, 3)
  setGroupCategory(group, changeCertificateCategory(group.certificate,'身份证'))
  assert.equal(group.documents, 1)
})

for (const [category, field] of [
  ['营业执照','license_count'], ['结婚证/离婚证','marriage_count'], ['出生证','birth_count'],
  ['发票','invoice_count'], ['毕业证/学位证','diploma_count'],
]) {
  test(`手选${category}仅汇总本组页的标题次数，不重复加入本页的自动份数`, () => {
    const extracted = pages.map(row => {
      if (row.page === 1) return {...row, certificate_features:{[field]:3}, certificate:{category,documents:3}}
      if (row.page === 2) return {...row, certificate_features:{[field]:5}}
      if (row.page === 3) return {...row, certificate:{category,documents:1}}
      return row
    })
    const [group] = reviewRows(extracted, groups, items)
    setGroupCategory(group, changeCertificateCategory(group.certificate, category))
    assert.equal(group.documents, 4)
    assert.equal(group.certificate.review, false)
    assert.deepEqual(splitCertificatePayload([group]), [{category,documents:4,review:false}])
  })

  test(`${category}超过两倍页数时保留识别份数与核实原因，切回原分类后仍可核实`, () => {
    const certificate = {category,documents:5,review:true,review_reasons:['共 2 页，正文中证件标题出现 5 次']}
    const [group] = reviewRows(pages, groups, [{...items[0],certificate},items[1]])
    setGroupCategory(group, changeCertificateCategory(group.certificate,'银行流水'))
    setGroupCategory(group, changeCertificateCategory(group.certificate,category))
    assert.equal(group.documents, 5)
    assert.equal(group.certificate.review, true)
    setGroupCategory(group, confirmCertificateReview(group.certificate))
    const [payload] = splitCertificatePayload([group])
    assert.equal(payload.documents, 5)
    assert.equal(payload.review_confirmed, true)
    assert.deepEqual(payload.review_reasons,certificate.review_reasons)
  })

  test(`手动改选${category}时零次命中按整组 1 份，仅缺少逐页特征时回退原份数`, () => {
    const extracted = pages.map(row => ({
      ...row, certificate:{category,documents:1},
      certificate_features:row.page === 1 ? {[field]:0} : {keywords:[]},
    }))
    const choose = input => {
      const [group] = reviewRows(input, groups, items)
      setGroupCategory(group, changeCertificateCategory(group.certificate,category))
      return group.documents
    }
    assert.equal(choose(extracted), 1)
    extracted[0].certificate_features[field] = 2
    assert.equal(choose(extracted), 2)
    assert.equal(choose(extracted.map(({certificate_features,...rest}) => rest)), 2)
    assert.equal(choose(pages), 2)
  })
}

test('混合组改选户口簿时使用分组户主计数，8 页 2 份不触发额外核实', () => {
  const numbers = Array.from({length:8}, (_,i) => i+1)
  const rows = numbers.map(page => ({page, characters_no_spaces:40, certificate:{category:'户口簿',documents:1}}))
  const [row] = reviewRows(rows, [numbers], [{
    pages:numbers, certificate:{category:'银行流水',documents:8,review:true,review_reasons:['流水多页']},
    household_certificate:{category:'户口簿',documents:2,review:false},
  }])
  setGroupCategory(row, changeCertificateCategory(row.certificate, '户口簿'))
  assert.deepEqual(splitCertificatePayload([row]), [{category:'户口簿',documents:2,review:false}])
  setGroupCategory(row, changeCertificateCategory(row.certificate, '银行流水'))
  assert.equal(row.documents, 8)
  assert.deepEqual(row.certificate.review_reasons, ['流水多页'])
})

test('户口簿改类时核实原因随确认提交，原始计数超过页数时自动份数封顶，保留手填调整', () => {
  for (const [length, reason] of [[2,'户主出现 3 次，超过 2 页'], [9,'9 页超过 2 份对应的 8 页']]) {
    const numbers = Array.from({length}, (_,i) => i+1)
    const rows = numbers.map(page => ({page, characters_no_spaces:10}))
    const [row] = reviewRows(rows, [numbers], [{
      pages:numbers, certificate:{category:'成绩单',documents:length,review:false},
      household_certificate:{category:'户口簿',documents:2,review:true,review_reasons:[reason]},
    }])
    setGroupCategory(row, changeCertificateCategory(row.certificate,'户口簿'))
    assert.equal(row.documents, 2)
    assert.equal(row.certificate.review, true)
    assert.deepEqual(row.certificate.review_reasons, [reason])
    row.documents = '3'
    setGroupCategory(row, confirmCertificateReview(row.certificate))
    const [payload] = splitCertificatePayload([row])
    assert.equal(payload.documents, 3)
    assert.equal(payload.review_confirmed, true)
    assert.ok(payload.review_confirmation_id)
    assert.deepEqual(payload.review_reasons, [reason])
    assert.ok(!('household_certificate' in payload))
  }
})

test('校验份数，展示单价与人民币金额时保留对应精度', () => {
  for (const value of [0, null, '', '1.2', '0x1', ' 1', '123456789', -1]) {
    assert.equal(validDocuments(value), false)
    assert.equal(splitCertificatePayload([{ documents:value, certificate:{ category:'身份证' } }]), null)
  }
  assert.equal(validDocuments(99999999), true)
  assert.equal(splitPriceText({ unit_price:'125.0000', quantity:'0.201', amount:'25.13', unit:'千字符' }),
    '125 元/千字符 × 0.201 = 25.13 元')
  assert.equal(splitPriceText({ unit_price:'18.0000', quantity:'1', amount:'18', unit:'份' }),
    '18 元/份 × 1 = 18.00 元')
})

test('拆页后按当前页组同步版本和核实状态，原文件的旧分类不能覆盖当前页组', () => {
  for (const key of ['pageSplit', 'page_split']) {
    const row = { id:'first', [key]:{role:'source', certificate:{category:'银行流水', review:true}} }
    applyOrderCertificate(row, { id:'first', certificate:{category:'银行流水', variant:'下载版', review_confirmed:true} })
    assert.deepEqual(row.certificate, {category:'银行流水', review:false, variant:'下载版'})
    assert.deepEqual(row[key].certificate, row.certificate)
    applyOrderCertificate(row, { id:'first', certificate:{category:'身份证'} })
    assert.equal(row.certificate.category, '银行流水')
    const aggregate = { id:'full', [key]:{role:'source', certificate:null} }
    applyOrderCertificate(aggregate, {id:'full', certificate:{category:'发票'}})
    assert.equal(aggregate[key].certificate, null)
    assert.equal(aggregate.certificate, undefined)
  }
})

test('财务主表原单按实际页组显示分类，全部拆完后不再沿用原证件单价', () => {
  const row = { clientShortName:'凯琛留学教育', hasChildren:true, projectName:'合并材料' }
  assert.equal(showCertificateField(row), false)
  row.pageSplit = {role:'source', certificate:{category:'银行流水'}}
  assert.equal(showCertificateField(row), true)
  row.pageSplit.certificate = null
  row.projectName = '合并材料.pdf'
  assert.equal(showCertificateField(row), false)
})
