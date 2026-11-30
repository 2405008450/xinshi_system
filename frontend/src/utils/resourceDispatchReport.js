const actions={circle:'发朋友圈',wechat_public:'发圈（+公众号）',xiaohongshu:'发小红书',post:'发帖'}
export function resourceDispatchReportRow(context){
 const action=actions[context.kind];if(!action)throw new Error('该需求类型没有发布工作报告模板')
 const s=context.snapshot||{}
 return {source_type:'manual',source_id:null,task_type:'项目支持与质控',task_name:s.currentProjectName||s.sourceProjectNameSnapshot||'',progress_content:[action,context.content].filter(Boolean).join('\n'),duration_minutes:0,
  display_metadata:{report_types:[`项目支持与质控::社交媒体协助::${action}`],order_no:s.currentOrderNo||s.sourceOrderNoSnapshot||'',client_name:s.clientName||s.clientShortName||'',client_source:'project',quantity:'',quantity_unit:'',dispatch_capture_key:`${context.batchId}:${context.executionId}`,dispatch_id:context.batchId}}
}
