export const isIllustratorFile = file => /\.ai$/i.test(typeof file==='string'?file:file?.name||'')
export const illustratorMime = 'application/postscript'
export const illustratorMaxBytes = 20 * 1024 * 1024
export function checkIllustratorFile(file) {
  if(!isIllustratorFile(file)||!file.size||file.size>illustratorMaxBytes)throw new Error('请选择20MB以内、非空的 .ai 文件')
}
