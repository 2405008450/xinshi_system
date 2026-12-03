const hasFiles=event=>Array.from(event.dataTransfer?.types||[]).includes('Files')||Array.from(event.dataTransfer?.files||[]).length>0
// 标题栏位于会话正文之外，仍须阻止浏览器直接打开文件，并转交当前会话。
export function handleChatHeaderFiles(event,addFiles){
  if(!hasFiles(event))return
  event.preventDefault()
  if(event.type==='drop'){event.stopPropagation();addFiles(Array.from(event.dataTransfer.files||[]))}
}
// 在会话根节点捕获文件拖放，避免输入框先消费混合附件中的图片或 PDF。
export function createChatFileDrop({enabled,addFiles,setActive}) {
  let depth=0
  const reset=()=>{depth=0;setActive(false)}
  function dragEnter(event){if(!hasFiles(event))return;event.preventDefault();depth++;setActive(!!enabled())}
  function dragOver(event){if(!hasFiles(event))return;event.preventDefault();event.dataTransfer.dropEffect=enabled()?'copy':'none';setActive(!!enabled())}
  function dragLeave(){if(depth>0)depth--;if(!depth)setActive(false)}
  function drop(event){
    const files=Array.from(event.dataTransfer?.files||[]),isFileDrop=hasFiles(event)
    reset()
    if(!isFileDrop)return
    event.preventDefault();event.stopPropagation()
    if(enabled()&&files.length)addFiles(files)
  }
  return {dragEnter,dragOver,dragLeave,drop,reset}
}
