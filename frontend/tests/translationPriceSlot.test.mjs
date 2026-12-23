import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { compile } from 'vue'
import { certificateQuote } from '../src/utils/certificatePricing.js'
import { expectedOrderPrices, hasCustomerRateConflict } from '../src/utils/customerRateMatching.js'

test('笔译订单没有单价行时仍可渲染客户参考价入口', () => {
  const source = readFileSync(new URL('../src/views/project/translation/CustomerFinance.vue', import.meta.url), 'utf8')
  const [slot] = source.match(/<template #before-prices=.*?(?=<template #price-actions=)/s)
  const render = compile(`<component :is="PriceEditor">${slot}</component>`, {
    isCustomElement: tag => tag.startsWith('el-'),
  })
  const context = {
    PriceEditor: {}, editor: { pricingMode: 'metric', prices: [] },
    certificateQuote, expectedOrderPrices, hasCustomerRateConflict, referencePrices: [],
  }
  // CustomerTranslationPriceEditor 在空列表时调用 before-prices 插槽，不传 row。
  const nodes = render(context, []).children['before-prices']({})
  assert.ok(nodes.some(node => node.props?.label === '客户参考价'))
})
