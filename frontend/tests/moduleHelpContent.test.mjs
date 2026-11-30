import test from 'node:test'
import assert from 'node:assert/strict'
import {helpProfile,buildModuleHelp} from '../src/utils/moduleHelpContent.js'
test('按业务模块选择完整说明，财务子路由不误识别为项目，权限设置独立',()=>{
 for(const type of ['translation','interpretation','annotation','recruitment'])assert.equal(helpProfile('/finance-management/'+type).title,'财务与对账')
 assert.equal(helpProfile('/finance-management/permissions').title,'系统设置与审计')
 assert.equal(helpProfile('/hr-management/attendance').title,'人事管理')
 assert.equal(helpProfile('/technology-management/development').title,'技术开发与反馈')
 assert.equal(helpProfile('/resource-management/talents').title,'人才与资源')
 const sections=buildModuleHelp('/clients','客户管理',{tabs:['客户列表','外勤管理'],fields:['客户名称'],buttons:['新增客户']})
 assert.equal(new Set(sections.map(s=>s.id)).size,sections.length)
 assert.ok(sections.some(s=>s.title==='客户档案'))
 assert.ok(sections.some(s=>s.title==='外勤与报告'))
 assert.deepEqual(sections.find(s=>s.id==='fields').steps,['客户名称'])
})
