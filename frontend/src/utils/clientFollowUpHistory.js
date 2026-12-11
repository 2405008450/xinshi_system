const dateText=value=>String(value||'').replace(/^(\d{4})-(\d{2})-(\d{2})$/,'$1年$2月$3日')
export const followUpHistoryText=value=>value?(value.kind==='clear_clients'?[
  '清空客户范围：'+(value.region==='all'?'所有区域':'区域'+value.region),'客户数量：'+value.count,
  ...(value.clients||[]).map(client=>[client.client_short_name||client.client_name,client.client_code,'客户情况：'+(client.customer_description||'空'),'跟进情况：'+(client.content||'空'),'跟进/填写人：'+client.followed_by,'跟进时间：'+(client.followed_at||client.followed_on)].join('；')),
]:value.kind==='plan'?[
  ...(value.nodes||[]).map(node=>(node.parent_id?'二级负责人：':'一级负责人：')+node.name),
  ...Object.entries(value.assignments||{}).map(([item,target])=>(value.client_names?.[item]||item)+' → '+((value.nodes||[]).find(node=>node.id===target)?.name||target)),
  !(value.nodes||[]).length?'暂无下级负责人':'',
]:Object.hasOwn(value,'responsible_name')?[
  '行动日期：'+dateText(value.action_date),'行动名称：'+(value.action_name||'-'),'行动说明：'+(value.action_description||'-'),'行动主负责人：'+value.responsible_name,
]:[
  '客户情况说明：'+(value.customer_description||'空'),'跟进情况说明：'+(value.content||'空'),
  '跟进人：'+value.followed_by,'跟进日期：'+dateText(value.followed_on),
  '跟进时间：'+(value.followed_at||'-'),
  '预定联系人：'+(value.planned_contact_name||'未设置'),
]).join('\n'):'新增前'
