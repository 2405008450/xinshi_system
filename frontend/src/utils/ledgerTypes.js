export const ledgerTypes={all:'全部项目',translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘'}
export const selectedModules=type=>type==='all'?Object.keys(ledgerTypes).filter(key=>key!=='all'):[type]
