import test from 'node:test'
import assert from 'node:assert/strict'
import {copyImageBlob} from '../src/utils/imageClipboard.js'
test('立即写入实际PNG，异步转换保留用户激活且不写临时URL',async()=>{
 let pending,called=false;const blob=new Blob(['image-bytes'],{type:'image/png'}),input=Promise.resolve(blob)
 class Item{constructor(data){this.data=data}}
 const result=copyImageBlob(input,{Item,convert:value=>value,clipboard:{write(items){called=true;pending=items[0].data['image/png'];return Promise.resolve()}}})
 assert.equal(called,true);await result;assert.equal(await pending,blob);assert.equal((await pending).type,'image/png')
})
test('不支持图片复制时明确失败，不能谎报已复制',async()=>{
 await assert.rejects(copyImageBlob(new Blob(),{clipboard:{},Item:undefined}),/不支持复制图片/)
})
test('图片转换错误向调用者返回',async()=>{
 class Item{constructor(data){this.data=data}}
 await assert.rejects(copyImageBlob(new Blob(),{Item,convert:()=>{throw Error('损坏图片')},clipboard:{write:items=>items[0].data['image/png']}}),/损坏图片/)
})
