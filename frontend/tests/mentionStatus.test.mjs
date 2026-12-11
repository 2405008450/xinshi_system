import test from 'node:test'
import assert from 'node:assert/strict'
import {mentionStatusNotes} from '../src/utils/mentionStatus.js'

test('已选人员的离线与非当前班次分别判定，双重情况同时提示',()=>{
 assert.equal(mentionStatusNotes(false,'working').warning,'电脑端离线')
 assert.equal(mentionStatusNotes(true,'off_hours').warning,'非当前班次')
 assert.equal(mentionStatusNotes(false,'off_hours').warning,'电脑端离线、非当前班次')
 assert.equal(mentionStatusNotes(true,'unscheduled').warning,'未排班')
 assert.equal(mentionStatusNotes(true,'on_leave').warning,'请假中')
})
test('未知状态不误报离线或非班次；在线灵活班次无红字告警',()=>{
 assert.equal(mentionStatusNotes(undefined,undefined).warning,'')
 assert.equal(mentionStatusNotes(undefined,undefined).unknown,'电脑状态未知、班次状态暂不可用')
 assert.equal(mentionStatusNotes(true,'flexible').warning,'')
 assert.equal(mentionStatusNotes(true,'working').unknown,'')
})

test('午休显示当班提示，不误报非当前班次；电脑离线仍独立提示',()=>{
 assert.equal(mentionStatusNotes(true,'lunch_break').warning,'')
 assert.equal(mentionStatusNotes(true,'lunch_break').notice,'当班 · 午休中')
 assert.equal(mentionStatusNotes(false,'lunch_break').warning,'电脑端离线')
 assert.equal(mentionStatusNotes(false,'lunch_break').notice,'当班 · 午休中')
})
