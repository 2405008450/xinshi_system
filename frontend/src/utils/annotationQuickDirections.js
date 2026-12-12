// 标注保存独立语种 ID；快捷操作不能把“原语种→目标语种”写进目标 ID 字段。
export function applyAnnotationQuickDirection(items, anchor, sourceId, targetId, single=false) {
  if (!sourceId || !targetId || sourceId===targetId) throw new Error('请选择不同的原语种和目标语种')
  const index=items.indexOf(anchor)
  if(index<0 || anchor.mode!=='direction' || anchor.sourceLanguageId!==sourceId) throw new Error('当前语言项已变化，请重新打开快捷输入')
  if(items.some(item=>item.mode==='direction'&&item.sourceLanguageId===sourceId&&item.targetLanguageId===targetId))return items
  if(single||!anchor.targetLanguageId)return items.map((item,i)=>i===index?{...item,targetLanguageId:targetId}:item)
  return [...items,{mode:'direction',sourceLanguageId:sourceId,targetLanguageId:targetId,regions:[]}]
}
