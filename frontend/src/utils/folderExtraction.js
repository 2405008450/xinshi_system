export const folderPageMetric = {key:'pages',label:'页数／工作表数',width:145}
export function documentCountOptions(mode = 'full', options = {}) {
  return {
    extraction_mode: mode,
    include_hidden: mode === 'full' && !!options.includeHidden,
    include_extra: mode === 'full' && !!options.includeExtra,
  }
}
export const folderCountableFile = /\.(docx?|xlsx?|pptx?|wps|et|dps|pdf|txt|png|jpe?g|bmp|tiff?|webp)$/i
export function folderExtractionValues(result, mode, wordValues) {
  const values = mode === 'pages_only' ? {} : {...wordValues(result)}
  if (Number.isSafeInteger(result?.pages) && result.pages >= 0) values.pages = result.pages
  return values
}
