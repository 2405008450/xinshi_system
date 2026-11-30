// 复用已鉴权下载得到的 Blob；不生成公开下载链接。
export function openFilePreview(blob,name='文件'){
 window.dispatchEvent(new CustomEvent('file-preview-open',{detail:{blob,name}}))
}
export function downloadBlob(blob,name='文件'){
 const url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),60000)
}
