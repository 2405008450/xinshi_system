import test from 'node:test'
import assert from 'node:assert/strict'
import {revenueOrderTree,visibleRevenueOrders} from '../src/utils/revenueOrderTree.js'

test('营收订单默认仅母单，按层级展开且不改变原金额和序号',()=>{
 const rows=[{id:'a',depth:0,billing_totals:{CNY:'10'}},{id:'b',depth:1},{id:'c',depth:2},{id:'d',depth:1},{id:'e',depth:0}]
 const tree=revenueOrderTree(rows)
 assert.deepEqual(visibleRevenueOrders(tree,new Set()).map(row=>[row.id,row.sequence,row.childCount]),[['a','1',3],['e','2',0]])
 assert.deepEqual(visibleRevenueOrders(tree,new Set(['a'])).map(row=>row.sequence),['1','1.1','1.2','2'])
 assert.deepEqual(visibleRevenueOrders(tree,new Set(['a','b'])).map(row=>row.sequence),['1','1.1','1.1.1','1.2','2'])
 assert.equal(tree[0].billing_totals.CNY,'10')
 assert.equal(rows[0].children,undefined)
})

test('待补树保留已补齐兄弟订单，展开收起不丢失待补内容',()=>{
 const tree=revenueOrderTree([{id:'a',children:[{id:'b',reasons:['未填单价']},{id:'c',reasons:[],has_pending:false}]}])
 assert.equal(visibleRevenueOrders(tree,new Set()).length,1)
 const visible=visibleRevenueOrders(tree,new Set(['a']))
 assert.equal(visible.length,3)
 assert.deepEqual(visible[1].reasons,['未填单价'])
 assert.equal(visible[2].has_pending,false)
 assert.equal(visibleRevenueOrders(tree,new Set()).length,1)
})
