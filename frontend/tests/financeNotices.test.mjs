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

test('四类财务表都能进入同一份财务须知，仅在打开须知时加载独立栏目', async t => {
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
  const routerSource = readFileSync(new URL('router/index.js', root), 'utf8')
  const path = '/' + routerSource.match(/path:\s*['"](finance-management\/:module\([^)]+\))['"]/)[1]
  for (const module of ['translation', 'interpretation', 'annotation', 'recruitment', 'notices']) {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path, component: page }] })
    const app = createSSRApp(page).use(router)
    for (const name of ['el-button','el-card','el-tabs','el-option','el-select','el-form-item','el-empty']) {
      app.component(name, { setup: (_, ctx) => () => h('div', ctx.slots.default?.()) })
    }
    app.component('el-tab-pane', { props: ['label', 'name'], setup: p => () => h('a', {href: p.name}, p.label) })
    await router.push('/finance-management/' + module)
    assert.equal(router.currentRoute.value.params.module, module)
    const html = await renderToString(app)
    assert.match(html, /href="\/finance-management\/notices">财务须知/)
    assert.equal(html.includes('财务须知|projects:write||/project-notices/finance/tree'), module === 'notices')
  }
})
