export const certificateTypes = [
  '发票', '成绩单', '身份证', '户口簿', '获奖证书', '营业执照', '出生证', '银行流水',
  '毕业证/学位证', '结婚证/离婚证', '其余各类证明文件',
]
export const isCertificateClient = project => project?.clientShortName?.trim() === '凯琛留学教育'
// 只合并显示与证件计价口径，保留原方向值供语种目录、拆单及历史单价关联使用。
export const certificateEnglishDirection = '中文（简体）→英语（美国）'
const chineseEnglish = /^(?:中|中文|汉语|漢語|简中|繁中|简体中文|繁体中文|简体|繁体|普通话|Chinese|zh(?:-(?:CN|TW|HK|Hans|Hant))?)(?:[(（][^()（）]*[)）])?(?:译为|翻译成|译|到|至|→|⇒|->|=>|[-—–－]+)(?:英|英语|英文|美英|英英|(?:美国|英国|美式|英式|澳大利亚|加拿大|澳洲|新西兰)英[语文]|English|en(?:-[A-Za-z]{2})?)(?:[(（][^()（）]*[)）])?$/i
export const isChineseEnglish = value => chineseEnglish.test(String(value || '').replace(/\s+/g, ''))
export function certificateDirection(value, enabled) {
  if (!enabled || !value) return value
  const pairs = value.split(/[；;,，、\n]+/)
  if (!pairs.some(isChineseEnglish)) return value
  return [...new Set(pairs.map(pair => isChineseEnglish(pair) ? certificateEnglishDirection : pair.trim()))].join('；')
}
export const certificateType = name => ({ '户口本':'户口簿', '出生证明':'出生证' })[name] || name
export const bankVariants = ['柜台打印版', '下载版']

// 识别结果另含份数等统计值，订单只保存分类、复核标记及流水版本。
export function certificateSelection(value) {
  if (!value?.category) return null
  const result = { category: certificateType(value.category), review: !!value.review }
  if (result.category === '银行流水') result.variant = bankVariants.includes(value.variant) ? value.variant : null
  return result
}

// 再次统计只提交用户手动改选的版本。旧版本为空时也要校验，避免覆盖另一窗口刚选的值。
export function bankVariantChange(certificate, variant, projectFileId) {
  if (certificate?.category !== '银行流水' || (certificate.variant || null) === variant) return null
  return {
    certificate: certificateSelection({ ...certificate, variant }),
    expected_category: certificate.category,
    expected_variant: certificate.variant || null,
    ...(projectFileId ? { project_file_id: projectFileId } : {}),
  }
}
