// 审计原始数据保持不变；这里只转换为可阅读的业务对照行。
const names={period_number:'账期',original_period_number:'原单账期',parent_board_id:'原对账单',before:'修改前',after:'修改后',fields:'',rows:'项目',boards:'对账单',tasks:'项目',name:'名称',board_name:'对账单',order_no:'订单号',month:'账单月份',months:'账单月份',board_id:'所属对账单',task_id:'项目',task_ids:'项目',company:'公司抬头',title:'对账单标题',client_name:'客户名称',client_code:'客户编号',customer_order_no:'客户单号',bank_name:'开户行',account_name:'账户名',account_number:'账号',stamp_image:'印章',tax_included:'金额口径',issue_date:'账单日期',billing_label:'账单月份显示',billing_month:'账单月份',billing_months:'账单月份',project_name:'项目名称',language_pair:'翻译方向',received_date:'来稿日期',quantity:'工作量',workload_unit:'工作量单位',basis:'计价方式',unit_price:'单价',unit_size:'每份单价对应数量',unit_label:'单价口径',currency:'货币',subtotal:'小计',remarks:'备注',counted_in_total:'计入合计',pending:'待入账',pending_from:'原归属',origin_client_name:'原客户',added_tasks:'新增项目',existing_tasks_kept:'保留已有项目',deleted_boards:'删除对账单',removed_tasks:'移除项目',excluded_tasks:'排除无需对账单项目',accepted_pending:'纳入待入账项目',returned_to_pending:'退回待入账项目',restored_before_revision:'恢复到版本',x:'横向位置',y:'纵向位置',content:'项目内容',overrides:'汇总行调整',reason:'原因',action:'操作',target:'目标',source:'来源',from:'原位置',to:'新位置'}
Object.assign(names,{first:'第一账期',second:'第二账期',locked:'首账期已固定',number:'期次',project_billing_period_changes:'项目账期调整',superseded_boards:'自动废除原对账单',received_date_reason:'来稿日期调整事由',workload_display:'工作量显示',billing_periods:'关联账期',periods_merged:'合并账期',client_name_mode:'客户名称显示',sub_client_display:'子客户显示',amount_decimals:'金额小数位数',logo_image:'Logo'})
const internal=new Set(['id','row_id','line_id','root_id','origin_client_id','client_id','version','roots','presentation_original'])
const uuid=/^[0-9a-f]{8}-[0-9a-f-]{27,}$/i
const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value)
export function statementAuditRows(changes,{labels={},before={},after={},boards=[],tasks={}}={}){
  const dictionary={...names,board_order:'排列顺序',target_client_name:'账单归属客户',...labels},references=new Map()
  for(const payload of [before,after,{boards,tasks}]){
    for(const board of payload?.boards||[])references.set(board.id,board.name||'未命名对账单')
    for(const [id,task] of Object.entries(payload?.tasks||{})){
      references.set(id,task.rows?.[0]?.order_no||'项目')
      for(const row of task.rows||[])references.set(row.line_id,row.order_no||row.project_name||'项目')
    }
  }
  const label=key=>dictionary[key]??references.get(key)??(uuid.test(key)?'记录':'变更项')
  const display=(value,key='')=>{
    if(value==null||value==='')return '未填写'
    if(key==='stamp_image'||key==='logo_image')return key==='logo_image'?'已设置Logo':'已设置印章'
    if(key==='client_name_mode')return {full:'全称',short:'简称',hidden:'不显示'}[value]||String(value)
    if(key==='image'&&typeof value==='string'&&value.startsWith('data:image/'))return '已设置收款截图'
    if(key==='workload_display')return {all:'数字及统计方式',quantity:'仅数字',basis:'仅统计方式',hidden:'均不显示'}[value]||String(value)
    if(key==='sub_client_display')return {hidden:'不显示',header:'左上角',column:'对账单内列显示'}[value]||String(value)
    if(typeof value==='boolean')return key==='tax_included'?(value?'含税':'不含税'):(value?'是':'否')
    if(Array.isArray(value))return value.length?value.map(item=>display(item,key)).join('；'):'无'
    if(object(value))return Object.entries(value).filter(([name])=>!internal.has(name)&&!(name==='board_id'&&value.board_name)).map(([name,item])=>`${label(name)}：${display(item,name)}`).join('；')||'无'
    const text=String(value)
    if(text.startsWith('data:image/'))return '已设置印章'
    return references.get(text)||(uuid.test(text)?'关联记录':text)
  }
  const result=[]
  function walk(value,path=[],fieldKey=''){
    if(Array.isArray(value)){value.forEach((item,index)=>walk(item,[...path,...(object(item)?[]:[`第 ${index+1} 项`])]));return}
    if(!object(value)){result.push({field:path.join(' / ')||'变更内容',before:'—',after:display(value)});return}
    const context=value.board_name||value.order_no
    const current=context?[...path,String(context)]:path
    if(Object.hasOwn(value,'before')||Object.hasOwn(value,'after')){
      result.push({field:current.join(' / ')||'调整内容',before:display(value.before,fieldKey),after:display(value.after,fieldKey)});return
    }
    for(const [key,item] of Object.entries(value)){
      if(internal.has(key)||key==='board_name'||key==='order_no'||key==='board_id'&&context)continue
      const next=label(key);walk(item,next?[...current,next]:current,key)
    }
  }
  walk(changes)
  return result
}

export function statementSnapshotRows(before={},after={},options={}){
  const changes=[]
  const compare=(oldValue,newValue,path=[])=>{
    if(JSON.stringify(oldValue)===JSON.stringify(newValue))return
    if(object(oldValue)||object(newValue)){
      for(const key of new Set([...Object.keys(oldValue||{}),...Object.keys(newValue||{})])){
        if(internal.has(key))continue
        compare(oldValue?.[key],newValue?.[key],[...path,key])
      }
    }else if(Array.isArray(oldValue)||Array.isArray(newValue)){
      const oldList=oldValue||[],newList=newValue||[]
      if([...oldList,...newList].every(item=>object(item)&&(item.id||item.line_id))){
        const oldMap=Object.fromEntries(oldList.map(item=>[item.id||item.line_id,item])),newMap=Object.fromEntries(newList.map(item=>[item.id||item.line_id,item]))
        compare(oldMap,newMap,path)
      }else changes.push({path,before:oldValue,after:newValue})
    }else changes.push({path,before:oldValue,after:newValue})
  }
  compare(before,after)
  if(JSON.stringify((before.boards||[]).map(board=>board.id))!==JSON.stringify((after.boards||[]).map(board=>board.id)))changes.push({path:['board_order'],before:(before.boards||[]).map(board=>board.id),after:(after.boards||[]).map(board=>board.id)})
  return changes.flatMap(change=>{
    let value={before:change.before,after:change.after}
    for(const key of [...change.path].reverse())value={[key]:value}
    return statementAuditRows(value,{...options,before,after})
  })
}
