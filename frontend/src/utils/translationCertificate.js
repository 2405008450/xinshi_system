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

// 与后端标题计数规则对应。仅使用统计任务已返回的次数和分组，不在浏览器内二次识别正文。
export const certificateTitleRules = {
  '毕业证/学位证': { field:'diploma_count', titles:['毕业证', '学位证'] },
  '营业执照': { field:'license_count', titles:['营业执照'] },
  '结婚证/离婚证': { field:'marriage_count', titles:['婚证'] },
  '出生证': { field:'birth_count', titles:['出生证', '出生医学证明'] },
  '发票': { field:'invoice_count', titles:['发票'] },
}
const splitCategories = new Set(['身份证', '成绩单', ...Object.keys(certificateTitleRules)])

// 子订单接口转为驼峰命名，工作量接口保留下划线命名。
export function certificateReviewReasons(value) {
  const reasons = value?.review_reasons ?? value?.reviewReasons
  if (!Array.isArray(reasons)) return []
  return [...new Set(reasons.filter(item => typeof item === 'string').map(item => item.trim()).filter(Boolean))]
}

// 拆页依据只在本轮提取和保存之间有效。禁止通过文件名、序号推测统计任务或拆页范围。
export function identitySplit(value) {
  if (!splitCategories.has(value?.category)) return null
  const split = value.identity_split ?? value.identitySplit
  if (!split?.groups?.length) return null
  return {
    job_id: split.job_id ?? split.jobId,
    file_index: split.file_index ?? split.fileIndex,
    file_name: split.file_name ?? split.fileName,
    groups: split.groups,
  }
}

export function withoutIdentitySplit(value) {
  if (!value?.identity_split && !value?.identitySplit) return value
  const certificate = {...value}
  delete certificate.identity_split
  delete certificate.identitySplit
  return certificate
}

// 只提交证件相关字段，保留本次核实的依据，份数仍由工作量统计保存。
export function certificateSelection(value) {
  if (!value?.category) return null
  const confirmed = (value.review_confirmed ?? value.reviewConfirmed) === true
  const result = { category: certificateType(value.category), review: !confirmed && !!value.review }
  const split = identitySplit(value)
  if (split) result.identity_split = split
  const reasons = certificateReviewReasons(value)
  if (reasons.length && (result.review || confirmed)) result.review_reasons = reasons
  if (confirmed) {
    result.review_confirmed = true
    const id = value.review_confirmation_id ?? value.reviewConfirmationId
    if (id) result.review_confirmation_id = id
  }
  if (result.category === '银行流水') result.variant = bankVariants.includes(value.variant) ? value.variant : null
  return result
}

// 只有按下“已核实”才发起核实。更改类型或重新识别时不复用上一次的确认动作。
export function confirmCertificateReview(value) {
  if (!value?.review) return certificateSelection(value)
  return certificateSelection({
    ...value, review:false, review_confirmed:true,
    review_confirmation_id:globalThis.crypto?.randomUUID?.(),
  })
}

// 重新选择同一项不能抹掉确认动作。已确认但未保存时改选其他类型，需对新类型重新核实。
export function changeCertificateCategory(value, category) {
  const current = certificateSelection(value)
  if (current?.category === category) return current
  return certificateSelection({
    category, variant:current?.variant,
    review:!!current?.review_confirmed, review_reasons:current?.review_reasons,
  })
}

// 核实动作只提交一次。保存后原因从核实记录中查看，跨窗口同步不再带上动作。
export function savedCertificate(value) {
  const selected = certificateSelection(withoutIdentitySplit(value))
  if (selected?.review_confirmed) {
    delete selected.review_confirmed
    delete selected.review_confirmation_id
    delete selected.review_reasons
  }
  return selected
}

export function sameCertificate(left, right) {
  return JSON.stringify(certificateSelection(left)) === JSON.stringify(certificateSelection(right))
}

// 一单含多个文件时，只有全部识别为同一类型才能自动填入。流水版本由用户指定。
export function extractedCertificate(files, previous) {
  const category = files?.[0]?.certificate?.category
  if (!category || !files.every(file => ['counted','needs_ocr'].includes(file.status) && file.certificate?.category === category)) return null
  return certificateSelection({
    category, review: files.some(file => file.status === 'needs_ocr' || file.certificate.review),
    identity_split: files.length === 1 && files[0].status === 'counted' ? identitySplit(files[0].certificate) : null,
    review_reasons: files.flatMap(file => {
      const reasons = certificateReviewReasons(file.certificate)
      if (file.status === 'needs_ocr' && !reasons.length) return ['未识别到正文，请核对原件或重新进行 OCR 识别']
      return reasons
    }),
    variant: previous?.category === '银行流水' ? previous.variant : null,
  })
}

export function projectCertificate(project, file) {
  const legacy = certificateTypes.includes(project?.fileTypeSecondary) ? project.fileTypeSecondary : null
  const source = file ? file.certificate : project?.certificate
  return savedCertificate({
    ...source,
    category: file ? file.file_type_secondary ?? file.fileTypeSecondary ?? source?.category : source?.category ?? legacy,
    variant: file?.bank_variant ?? file?.bankVariant ?? source?.variant,
  })
}

// 母单与子单的核实状态、原因都参与变更判断。空旧值也要校验，避免并发覆盖。
export function certificateChange(previous, next, projectFileId) {
  const certificate = certificateSelection(next)
  if (!certificate || sameCertificate(previous, certificate)) return null
  return {
    certificate,
    expected_category: previous?.category || null,
    expected_variant: previous?.variant || null,
    ...(certificate.review_confirmed ? { expected_review_reasons:certificateReviewReasons(previous) } : {}),
    ...(projectFileId ? { project_file_id: projectFileId } : {}),
  }
}
