export function statementGenerationLabel({previewReady=false,previewGenerated=false,directGenerated=false}={}) {
  if (directGenerated || previewGenerated) return '再次生成对账单'
  if (previewReady) return '按预览生成'
  return '生成对账单'
}
