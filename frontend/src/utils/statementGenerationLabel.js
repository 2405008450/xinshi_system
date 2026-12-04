export function statementGenerationLabel({previewReady=false,previewGenerated=false,directGenerated=false}={}) {
  if (directGenerated) return '再生成对账单'
  if (previewReady) return previewGenerated ? '再按预览生成' : '按预览生成'
  return '生成对账单'
}
