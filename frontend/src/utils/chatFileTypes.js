export const chatMediaExtensions = ['.mp4', '.mp3', '.wav', '.m4a', '.webm']
export const businessFileAccept = '.jpg,.jpeg,.png,.gif,.webp,.ai,.pdf,.txt,.csv,.zip,.doc,.xls,.ppt,.docx,.xlsx,.pptx,.rar,.7z,.rtf,.md,.json,.xml,.ofd,.psd,.eps,' + chatMediaExtensions.join(',')
export const businessFileHint = '每条最多9个附件；图片20MB（10MB以内保留原图），音视频100MB，其他文件20MB；支持AI设计文件及MP4、MP3、WAV、M4A、WebM'
export function chatFileCategory(name) {
  const ext = '.' + (name || '').split('.').pop().toLowerCase()
  return chatMediaExtensions.includes(ext) ? 'media' : ['.jpg','.jpeg','.png','.gif','.webp'].includes(ext) ? 'image' : 'file'
}
export const chatFileMaxBytes = name => ({image:20, media:100, file:20}[chatFileCategory(name)] * 1024 * 1024)

export const businessFileSupported = name => businessFileAccept.split(',').includes('.' + (name || '').split('.').pop().toLowerCase())

export const chatFileHint = '每条最多9个附件，MP4、MP3、WAV、M4A、WebM最多100MB，其他文件最多20MB。禁止程序、脚本、快捷方式和含宏文档等高风险附件'
const blockedExtensions = new Set(`
exe com scr pif dll sys drv cpl ocx msi msp mst msix msixbundle appx appxbundle appinstaller
bat cmd ps1 ps1xml psm1 psd1 vbs vbe js jse wsf wsh wsc hta chm reg inf ins isp sct
lnk url scf website settingcontent-ms library-ms search-ms application gadget msc
sh bash zsh csh ksh fish command run desktop app pkg dmg deb rpm apk aab ipa jar jnlp
py pyw pyc pl rb php phar asp aspx jsp xll xlam docm dotm xlsm pptm ppsm ppam
`.trim().split(/\s+/))
export function chatFileSupported(filename) {
  const name = (filename || '').normalize('NFKC')
  if (!name || filename.length > 255 || name.length > 255 || /[ .]$|[/\\:<>"|?*\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]/.test(name)) return false
  return !name.includes('.') || !blockedExtensions.has(name.split('.').pop().toLowerCase())
}

// 部分浏览器仅在 items 提供文件；优先 files，避免同一附件被读取两次。
export function chatClipboardFiles(clipboard) {
  if (!clipboard) return []
  const files = Array.from(clipboard.files || [])
  if (files.length) return files
  return Array.from(clipboard.items || [])
    .filter(item => item.kind === 'file')
    .map(item => item.getAsFile())
    .filter(Boolean)
}
