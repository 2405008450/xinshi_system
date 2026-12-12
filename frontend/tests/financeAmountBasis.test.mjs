import test from 'node:test'
import assert from 'node:assert/strict'
import {
  hasFinanceAmount,
  normalizeBillingBasis,
  resolveAutoFinanceBasis,
  singleFilledFinanceBasis,
} from '../src/utils/financeAmountBasis.js'

test('有效金额判断包含 0 值并忽略空对象与空字符串', () => {
  assert.equal(hasFinanceAmount(null), false)
  assert.equal(hasFinanceAmount(undefined), false)
  assert.equal(hasFinanceAmount(''), false)
  assert.equal(hasFinanceAmount({}), false)
  assert.equal(hasFinanceAmount({ USD: null, CNY: '' }), false)
  assert.equal(hasFinanceAmount(0), true)
  assert.equal(hasFinanceAmount('0.00'), true)
  assert.equal(hasFinanceAmount({ USD: 0 }), true)
  assert.equal(hasFinanceAmount({ USD: '11.13' }), true)
})

test('单侧有值识别与计费口径标准化', () => {
  assert.equal(normalizeBillingBasis('incl_tax'), 'incl')
  assert.equal(normalizeBillingBasis('excl_tax'), 'excl')
  assert.equal(normalizeBillingBasis('legacy'), null)

  assert.equal(singleFilledFinanceBasis({}, { USD: '11.13' }), 'incl')
  assert.equal(singleFilledFinanceBasis({ CNY: '0.00' }, {}), 'excl')
  assert.equal(singleFilledFinanceBasis({ USD: '10.00' }, { USD: '11.13' }), null)
  assert.equal(singleFilledFinanceBasis({}, {}), null)
})

test('只填含税金额时自动切到含税，即使计费口径仍为不含税', () => {
  // 打开弹窗时：计费口径为 excl_tax，但仅含税有值
  assert.equal(
    resolveAutoFinanceBasis({
      billingBasis: 'excl_tax',
      excl: {},
      incl: { USD: '11.13' },
      resetChanged: true,
    }),
    'incl',
  )

  // 编辑中从双空变为只填含税金额：自动切到 incl
  assert.equal(
    resolveAutoFinanceBasis({
      billingBasis: 'excl_tax',
      excl: {},
      incl: { USD: '11.13' },
      prevSingleBasis: null,
    }),
    'incl',
  )

  // 从只填不含税改为只填含税：自动切到 incl
  assert.equal(
    resolveAutoFinanceBasis({
      billingBasis: 'excl_tax',
      excl: {},
      incl: { USD: '11.13' },
      prevSingleBasis: 'excl',
    }),
    'incl',
  )
})

test('尊重用户手动切换与显式计费口径变更，双侧均有值时不乱跳', () => {
  // 含税单侧有值但状态未变化（例如用户手动切去查看不含税，或修改含税数值），不强行切回
  assert.equal(
    resolveAutoFinanceBasis({
      billingBasis: 'excl_tax',
      excl: {},
      incl: { USD: '15.00' },
      prevSingleBasis: 'incl',
    }),
    null,
  )

  // 用户主动切换计费口径时，跟随新的计费口径
  assert.equal(
    resolveAutoFinanceBasis({
      billingBasis: 'excl_tax',
      excl: {},
      incl: { USD: '11.13' },
      prevSingleBasis: 'incl',
      billingBasisChanged: true,
    }),
    'excl',
  )

  // 双侧都有值且刚打开弹窗时，跟随计费口径
  assert.equal(
    resolveAutoFinanceBasis({
      billingBasis: 'incl_tax',
      excl: { USD: '10.00' },
      incl: { USD: '11.13' },
      resetChanged: true,
    }),
    'incl',
  )

  // 原本只填含税，又补填不含税变成双侧有值，不主动跳走
  assert.equal(
    resolveAutoFinanceBasis({
      billingBasis: 'excl_tax',
      excl: { USD: '10.00' },
      incl: { USD: '11.13' },
      prevSingleBasis: 'incl',
    }),
    null,
  )
})
