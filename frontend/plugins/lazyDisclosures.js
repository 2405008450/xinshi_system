import {parse} from '@vue/compiler-sfc'
import {baseParse} from '@vue/compiler-dom'

export function transformLazyDisclosures(source,filename='component.vue') {
  const {descriptor}=parse(source,{filename})
  if(!descriptor.template||descriptor.template.lang&&!['html'].includes(descriptor.template.lang)||!/(?:<details\b|['"]details['"])/.test(descriptor.template.content))return null
  const template=descriptor.template,insertions=[]
  const visit=node=>{
    const dynamicDetails=node.type===1&&node.tag==='component'&&node.props.some(prop=>prop.type===7&&prop.name==='bind'&&prop.arg?.content==='is'&&/['"]details['"]/.test(prop.exp?.content||''))
    if(node.type===1&&(node.tag==='details'||dynamicDetails)){
      const summary=node.children.filter(child=>child.type===1&&child.tag==='summary').at(-1)
      if(summary&&!node.children.some(child=>child.type===1&&child.tag==='LazyDisclosureBody')){
        const end=node.loc.start.offset+node.loc.source.lastIndexOf('</')
        if(end>summary.loc.end.offset){insertions.push([summary.loc.end.offset,'<LazyDisclosureBody>'],[end,'</LazyDisclosureBody>'])}
      }
    }
    for(const child of node.children||[])visit(child)
  }
  visit(baseParse(template.content))
  if(!insertions.length)return null
  let result=source
  for(const [offset,text] of insertions.sort((a,b)=>b[0]-a[0])){
    const index=template.loc.start.offset+offset
    result=result.slice(0,index)+text+result.slice(index)
  }
  return result
}

export default function lazyDisclosures(){
  return {name:'xinshi-lazy-disclosures',enforce:'pre',transform(source,id){
    if(!id.endsWith('.vue')||id.includes('node_modules'))return null
    const result=transformLazyDisclosures(source,id)
    return result?{code:result,map:null}:null
  }}
}
