const emptyGroup=()=>({order:{},hidden:[]})
export const defaultTypePreferences=()=>({mine:emptyGroup(),all:emptyGroup(),remember:false,showHidden:false,snapshot:null})
const strings=value=>Array.isArray(value)?[...new Set(value.filter(item=>typeof item==='string'))].slice(0,5000):[]
export function cleanTypePreferences(value){
 const result=defaultTypePreferences()
 for(const group of ['mine','all']){
  result[group].hidden=strings(value?.[group]?.hidden)
  result[group].order=Object.fromEntries(Object.entries(value?.[group]?.order||{}).filter(([key])=>key.length<1000).slice(0,1000).map(([key,items])=>[key,strings(items)]))
 }
 result.showHidden=typeof value?.showHidden==='boolean'?value.showHidden:value?.snapshot?.showHidden===true
 result.remember=value?.remember===true
 result.snapshot=result.remember&&value?.snapshot&&typeof value.snapshot==='object'?value.snapshot:null
 return result
}
export const typePreferenceKey=owner=>`work-report-type-picker:${owner||'anonymous'}`
export function readTypePreferences(storage,owner){try{return cleanTypePreferences(JSON.parse(storage.getItem(typePreferenceKey(owner))||'null'))}catch{return defaultTypePreferences()}}
export function writeTypePreferences(storage,owner,value){storage.setItem(typePreferenceKey(owner),JSON.stringify(cleanTypePreferences(value)))}
export function moveTypeSiblings(keys,selected,direction){
 const result=[...keys],chosen=new Set(selected)
 if(direction==='up'){for(let i=1;i<result.length;i++)if(chosen.has(result[i])&&!chosen.has(result[i-1]))[result[i-1],result[i]]=[result[i],result[i-1]]}
 else if(direction==='down'){for(let i=result.length-2;i>=0;i--)if(chosen.has(result[i])&&!chosen.has(result[i+1]))[result[i],result[i+1]]=[result[i+1],result[i]]}
 return result
}
export function preferenceTree(tree,preferences,showHidden=false,ancestorHidden=false){
 const parentKey=JSON.stringify(tree[0]?.path.slice(0,-1)||[]),order=preferences?.order?.[parentKey]||[],hidden=new Set(preferences?.hidden||[])
 const rank=new Map(order.map((key,index)=>[key,index]))
 return tree.map((node,index)=>({...node,sourceIndex:index})).sort((a,b)=>(rank.get(a.key)??order.length+a.sourceIndex)-(rank.get(b.key)??order.length+b.sourceIndex)).flatMap(node=>{
  const ownHidden=hidden.has(node.key),isHidden=ancestorHidden||ownHidden
  if(isHidden&&!showHidden)return []
  return [{...node,ownHidden,hidden:isHidden,children:preferenceTree(node.children,preferences,showHidden,isHidden)}]
 })
}
export function orderTypeSelection(tree,preferences,selected,direction){
 const result={...preferences,order:{...preferences.order}},chosen=new Set(selected)
 function walk(nodes){if(!nodes.length)return;const parentKey=JSON.stringify(nodes[0].path.slice(0,-1));const ordered=preferenceTree(nodes,result,true).map(node=>node.key);if(ordered.some(key=>chosen.has(key)))result.order[parentKey]=moveTypeSiblings(ordered,selected,direction);for(const node of nodes)walk(node.children)}
 walk(tree);return result
}
export function visibleTypeValues(tree){return tree.flatMap(node=>[...(node.value?[node.value]:[]),...visibleTypeValues(node.children)])}
