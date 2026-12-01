import assert from 'node:assert/strict';
import {isInvoiceWindowTitle} from '../src/utils/invoiceOpeningNotice.js';
import test from 'node:test';
test('发票业务窗口显示开票提示',()=>{
  for(const title of ['发票','发票 · TP-261130-019','对账单发票','发送开票需求'])assert.equal(isInvoiceWindowTitle(title),true,title);
});
test('发票设置、接收人及帮助不显示业务提示',()=>{
  for(const title of ['发票设置','财务设置 · 开票接收人','发票帮助','开票接收人','查账追账',''])assert.equal(isInvoiceWindowTitle(title),false,title);
});
