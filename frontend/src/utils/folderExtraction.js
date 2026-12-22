import { FILE_WORD_COUNT_METRICS } from './wordCountMatrix.js'

export const folderPageMetric = {key:'pages',label:'页数／工作表数',width:145}
const folderDocumentMetric = {key:'documents',label:'份数',width:70}

// 单文件、目录和工作量弹窗共用字数口径，页数和份数在目录预览中单独排在前面。
const wordMetrics = FILE_WORD_COUNT_METRICS
  .filter(({ key }) => key !== 'pages' && key !== 'documents')
  .map(({ key, label, shortLabel }) => ({
    key,
    label: key === 'cjk_chars_korean_words' ? shortLabel : label,
    width: key === 'characters_no_spaces' ? 145 : key === 'words' ? 90 : 100,
  }))

export function folderExtractionMetrics(mode) {
  return [folderPageMetric, folderDocumentMetric, ...(mode === 'pages_only' ? [] : wordMetrics)]
}

// 提取结果以实际文件为单位。即使无法取得页数，一个成功文件仍算一份。
export function extractedDocuments(file) {
  if (file?.metadata_only) return 1
  return file?.status === 'counted' ? file.certificate?.documents ?? 1 : null
}

export function extractionWarning(files) {
  const incomplete = files.filter(file => file.metadata_only)
  if (!incomplete.length) return ''
  const first = incomplete[0]
  const prefix = files.length > 1 ? `${incomplete.length} 个文件字数识别失败，${first.name}：` : '字数识别失败：'
  return prefix + (first.message || '未识别到文字') + '。保留原字数，仅回填可核实的份数和页数。'
}
export function documentCountOptions(mode = 'full', options = {}, certificate = false) {
  return {
    ...(certificate && mode === 'full' ? {certificate:true} : {}),
    extraction_mode: mode,
    image_mode: mode === 'full' ? options.imageMode ?? 'detect' : 'off',
    include_hidden: mode === 'full' && !!options.includeHidden,
    include_extra: mode === 'full' && !!options.includeExtra,
  }
}
export const folderCountableFile = /\.(docx?|xlsx?|pptx?|wps|et|dps|pdf|txt|png|jpe?g|bmp|tiff?|webp)$/i
export function folderExtractionValues(result, mode) {
  const values = {}
  if (mode !== 'pages_only' && result?.status === 'counted') {
    for (const { key } of wordMetrics) {
      const value = result[key]
      if (Number.isSafeInteger(value) && value >= 0) values[key] = value
    }
  }
  if (Number.isSafeInteger(result?.pages) && result.pages >= 0) values.pages = result.pages
  const documents = extractedDocuments(result)
  if (documents !== null) values.documents = documents
  return values
}
