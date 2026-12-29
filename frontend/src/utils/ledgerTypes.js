export const ledgerTypes={all:'全部项目',translation:'笔译',interpretation:'口译',annotation:'标注',recruitment:'招聘', development:'开发/AI'}
export const selectedModules=type=>type==='all'?Object.keys(ledgerTypes).filter(key=>key!=='all'):[type]
