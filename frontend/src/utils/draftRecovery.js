export function chooseDraft(local,remote){
 if(!remote)return local||null
 // 连续资源开拓更新仅改系统汇总行，本机其他未同步编辑仍须保留。
 const resourceBase=remote.payload?._resourceDevelopmentBaseRevision
 if(local&&local.report_date===remote.payload?.report_date&&Number.isInteger(resourceBase)&&Number.isInteger(local._baseRevision)&&local._baseRevision>=resourceBase&&remote.payload?._resourceDevelopmentRevision===remote.revision)return local
 if(local&&Number.isInteger(local._baseRevision)&&local._baseRevision>=remote.revision)return local
 const localTime=local?._savedAt||Date.parse(local?.savedAt||'')||0
 const remoteTime=remote.payload?._savedAt||Date.parse(remote.updated_at||'')||0
 if(remote.payload==null){return remote.revision>0&&localTime>0&&remoteTime>=localTime?null:local||null}
 return local&&(!localTime||localTime>remoteTime)?local:remote.payload
}
