// 虚拟选项只关联申请，不伪造已生效打卡记录；业务时间明确使用 UTC+8。
export function clockCorrectionPayload(form,selected){
 const {id,...payload}=form
 return {...payload,
  record_id:selected?.pending_correction?null:form.record_id,
  check_in_correction_id:selected?.pending_correction?selected.correction_id:null,
  segment:selected?.segment??form.segment,
  requested_at:`${form.requested_at}+08:00`,
  next_start:form.next_start?`${form.next_start}+08:00`:null,
 }
}
