import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {registerProjectDateDraft,projectDateDraftHeaders} from '../src/utils/projectDateDrafts.js'

test('新增项目日期记录按账号、类型和窗口订单号发送，中文原因可安全传输',()=>{
  globalThis.localStorage={getItem:()=> 'date-qa'}
  const a={orderNo:'IP-261120-001',projectDateAdjustments:[{from_date:'2026-12-03',to_date:'2026-11-20',reason:'补录客户日期',actor_name:'客户端人员'}]}
  const b={orderNo:'IP-261121-001',projectDateAdjustments:[{from_date:'2026-12-03',to_date:'2026-11-21',reason:'另一窗口'}]}
  const stopA=registerProjectDateDraft('interpretation',a),stopB=registerProjectDateDraft('interpretation',b)
  const config={method:'post',url:'/projects/interpretation',headers:{},data:{project_date_window_order_no:a.orderNo}}
  projectDateDraftHeaders(config)
  const header=config.headers['X-Project-Date-Adjustments']
  assert.match(header,/^[\x20-\x7e]+$/)
  assert.deepEqual(JSON.parse(decodeURIComponent(header)),[{from_date:'2026-12-03',to_date:'2026-11-20',reason:'补录客户日期'}])
  const editing={method:'put',url:'/projects/interpretation/id',headers:{},data:{project_date_window_order_no:a.orderNo}}
  projectDateDraftHeaders(editing);assert.deepEqual(editing.headers,{})
  globalThis.localStorage={getItem:()=> 'other-user'};config.headers={};projectDateDraftHeaders(config);assert.deepEqual(config.headers,{})
  stopA();stopB()
})

test('四类项目主窗口均接入右上角按钮、日期取号和草稿字段',()=>{
  const pages={translation:'translation/ProjectDetails.vue',interpretation:'interpretation/InterpretationProjectDetails.vue',annotation:'AnnotationProjects.vue',recruitment:'RecruitmentProjects.vue'}
  for(const[kind,page]of Object.entries(pages)){
    const source=readFileSync(new URL('../src/views/project/'+page,import.meta.url),'utf8')
    assert.match(source,new RegExp(`<template #tools><ProjectDateAdjustment kind="${kind}"`))
    assert.match(source,/:number-date="form\.projectDate \|\| undefined"/)
    assert.match(source,/projectDateAdjustments:\s*\[\]/)
    assert.match(source,/project_date_window_order_no:form\.orderNo/)
  }
})
