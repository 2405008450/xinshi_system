import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import test from 'node:test'
import { compileScript, parse } from '@vue/compiler-sfc'
import { renderToString } from '@vue/server-renderer'
import { createSSRApp, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const root = new URL('../src/', import.meta.url)
const components = ['FinanceWorkspace.vue', 'ProjectNotices.vue', 'RouteSectionNavigation.vue']

test('五类财务表都能进入同一份财务须知，仅在打开须知时加载独立栏目', async t => {
  // 渲染真实财务导航和须知入口，以测试适配器的请求路径代替业务接口。
  const hooks = registerHooks({
    resolve(id, context, next) {
      if (id.startsWith('@/')) id = new URL(id.slice(2) + (id === '@/api/projectNotices' ? '.js' : ''), root).href
      if (id === './index' && context.parentURL?.endsWith('/api/projectNotices.js')) {
        return { url: 'mock:notice-http', shortCircuit: true }
      }
      return next(id, context)
    },
    load(url, context, next) {
      if (url === 'mock:notice-http') {
        return { shortCircuit: true, format: 'module', source: 'export default {get:async path=>path}' }
      }
      if (!url.endsWith('.vue')) return next(url, context)
      const name = url.split('/').at(-1)
      let source = 'export default {render:()=>null}'
      if (components.includes(name)) {
        const { descriptor, errors } = parse(readFileSync(new URL(url), 'utf8'), { filename: name })
        assert.deepEqual(errors, [])
        source = compileScript(descriptor, { id: name, inlineTemplate: true }).content
      } else if (name === 'DocumentSectionsPage.vue') {
        source = `export default {
          inheritAttrs:false, props:['pageTitle','routeSection','writePermission','adapter'],
          async setup(p) {
            const path = await p.adapter.tree()
            return () => [p.pageTitle, p.writePermission, p.routeSection, path].join('|')
          }
        }`
      }
      return { shortCircuit: true, format: 'module', source }
    },
  })
  t.after(() => hooks.deregister())
  const { default: page } = await import('../src/views/project/FinanceWorkspace.vue')
  const { canAccessRoute, setStoredHrAccess } = await import('../src/utils/permission.js')
  const storage = new Map([['user_id', 'test'], ['user_roles', '["admin"]']])
  const original = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: key => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, value),
  } })
  t.after(() => {
    if (original) Object.defineProperty(globalThis, 'localStorage', original)
    else delete globalThis.localStorage
  })
  setStoredHrAccess(true)
  const routerSource = readFileSync(new URL('router/index.js', root), 'utf8')
  const path = '/' + routerSource.match(/path:\s*['"](finance-management\/:module\([^)]+\))['"]/)[1]
  for (const module of ['translation', 'interpretation', 'annotation', 'recruitment', 'development', 'payments', 'notices']) {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path, name: 'FinanceManagement', component: page, meta: { permissions: ['projects:read'] } }] })
    const buildApp = () => {
      const app = createSSRApp(page).use(router)
      for (const name of ['el-button','el-card','el-tabs','el-option','el-select','el-form-item','el-empty']) {
        app.component(name, { setup: (_, ctx) => () => h('div', ctx.slots.default?.()) })
      }
      app.component('el-tab-pane', { props: ['label', 'name'], setup: p => () => h('a', {href: p.name}, p.label) })
      return app
    }
    await router.push('/finance-management/' + module)
    assert.equal(router.currentRoute.value.params.module, module)
    const html = await renderToString(buildApp())
    assert.match(html, /招聘<\/a>.*href="\/finance-management\/payments">付款管理<\/a>.*财务须知/s)
    assert.equal(html.includes('<summary>项目付款</summary>'), module === 'payments')
    if (module === 'payments') {
      assert.equal(canAccessRoute(router.currentRoute.value), true)
      setStoredHrAccess(false, true)
      assert.equal(canAccessRoute(router.currentRoute.value), false)
      assert.doesNotMatch(await renderToString(buildApp()), /付款管理|项目付款|payment-management/)
      assert.equal(canAccessRoute(router.resolve('/finance-management/recruitment')), true)
      setStoredHrAccess(true)
      assert.equal((html.match(/<details\b/g) || []).length, 6)
      assert.doesNotMatch(html, /<details[^>]*\sopen\b/)
      for (const label of ['笔译', '口译', '标注', '招聘', '开发/AI项目']) assert.ok(html.includes(`<summary>${label}</summary>`))
    }
    assert.match(html, /href="\/finance-management\/notices">财务须知/)
    assert.equal(html.includes('财务须知|projects:write||/project-notices/finance/tree'), module === 'notices')
  }
})
