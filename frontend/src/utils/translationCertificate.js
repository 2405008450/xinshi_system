export const certificateTypes = [
  '发票', '成绩单', '身份证', '户口簿', '获奖证书', '营业执照', '出生证', '银行流水',
  '毕业证/学位证', '结婚证/离婚证', '其余各类证明文件',
]
export const isCertificateClient = project => project?.clientShortName?.trim() === '凯琛留学教育'
export const certificateType = name => ({ '户口本':'户口簿', '出生证明':'出生证' })[name] || name
