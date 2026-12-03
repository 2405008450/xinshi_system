import test from 'node:test'
import assert from 'node:assert/strict'
import {statementPresentation} from '../src/utils/statementPresentation.js'
test('客户名称全称默认，子客户三种位置互斥且不修改原单',()=>{
 const original={client_name:'完整客户有限公司',client_short_name:'客户简称',sub_client_name:'子客户甲',rows:[{sub_client_name:'子客户甲',subtotal:'10.00',project_name:'子客户甲-翻译',remarks:'子客户甲说明'}]}
 assert.equal(statementPresentation(original).client_name,'完整客户有限公司')
 const hidden=statementPresentation(original,'short','hidden')
 assert.equal(hidden.client_name,'客户简称');assert.equal(hidden.sub_client_name,null);assert.equal(hidden.rows[0].sub_client_name,null)
 assert.equal(hidden.rows[0].project_name,'翻译');assert.equal(hidden.rows[0].remarks,'说明')
 const column=statementPresentation(original,'full','column')
 assert.equal(column.sub_client_name,null);assert.equal(column.rows[0].sub_client_name,'子客户甲')
 assert.equal(original.sub_client_name,'子客户甲');assert.equal(column.rows[0].subtotal,'10.00')
})
