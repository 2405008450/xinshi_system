import test from 'node:test'
import assert from 'node:assert/strict'
import vm from 'node:vm'
import { readReportPackage, reportBase, transcriptionReportPlugin } from '../tools/transcription-report-package.mjs'

test('Astra 双版评分匹配历史语种代码、样本覆盖和复核口径', () => {
  const files = readReportPackage()
  const { languages, models, model_summary, public_results } = JSON.parse(files['summary.json'])
  assert.equal(models.astra, 'GPT-6.3-Astra')
  assert.equal(model_summary.find(m => m.model === 'astra').best_languages, 7)
  assert.equal(languages.filter(l => l.public_best === 'astra').length, 7)
  assert.equal(public_results.filter(r => r.model === 'astra').length, 62)
  assert.equal(files['综合分析报告.html'].match(/<h1>/g).length, 1)
  const details = new Map(languages.map(({ language_code: code }) =>
    [code, JSON.parse(files[`details/${code}.json`])]))
  for (const [key, expected] of [['human', [31, 241, 241, 12]], ['public', [62, 1860, 1859, 10]]]) {
    const rows = languages.map(l => l.comparison[key]).filter(Boolean)
    assert.equal(new Set(rows.map(r => r.code)).size, rows.length)
    const valid = rows.filter(r => r.n)
    const sum = field => valid.reduce((total, row) => total + row[field], 0)
    assert.deepEqual([valid.length, sum('n'), sum('ok_a'), sum('focus')], expected)
    for (const row of rows) {
      const language = languages.find(l => l.language_code === row.code)
      assert.ok(language && (language.language === row.language || language.source_folders.includes(row.language)))
      assert.equal(row.model, models[row.model_key])
      const cohort = key === 'public' ? 'public_dataset' : 'human_independent'
      for (const [side, model] of [['a', 'astra'], ['o', row.model_key]]) {
        const samples = details.get(row.code).filter(r => r.model === model && r.cohort === cohort)
        assert.equal(samples.length, row.n)
        for (const mode of ['raw', 'adj']) {
          const scored = samples.map(r => mode === 'adj' && r.adjusted ? r.adjusted : r)
          const total = field => scored.reduce((n, r) => n + r[field], 0)
          assert.ok(Math.abs(1 - total('edits') / total('ref_chars') - row[mode + '_' + side][0]) < 1e-8)
        }
      }
      const pairs = [['raw_a', 'raw_o'], ['adj_a', 'adj_o'], ['raw_a', 'adj_a'], ['raw_o', 'adj_o']]
      assert.equal(row.focus, pairs.some(([a, b]) => row[a].some((v, i) =>
        v != null && row[b][i] != null && Math.abs(v - row[b][i]) >= 0.05)), row.code)
    }
  }
})

test('报告包构建输出保留主页面、折叠区与所有语种明细', () => {
  const files = readReportPackage()
  assert.match(files['综合分析报告.html'], /id="sourcePathsContent" hidden/)
  assert.ok(files['details/ko_kr.js'].startsWith('window.ASR_DETAILS='))
  const emitted = []
  transcriptionReportPlugin().generateBundle.call({ emitFile: file => emitted.push(file) })
  assert.equal(emitted.length, Object.keys(files).length)
  for (const file of emitted) {
    assert.equal(file.source, files[file.fileName.slice(reportBase.length)])
  }
})

test('开发服务支持中文地址、按语种请求、HEAD 与不存在的文件', () => {
  let middleware
  transcriptionReportPlugin().configureServer({
    config: { base: '/' }, watcher: { add() {} },
    middlewares: { use: handler => { middleware = handler } },
  })
  function request(name, method = 'GET') {
    const response = { headers: {}, setHeader(key, value) { this.headers[key] = value }, end(body) { this.body = body } }
    middleware({ url: `/${reportBase}${encodeURI(name)}`, method }, response, error => { throw error || new Error('报告请求未被处理') })
    return response
  }
  const page = request('综合分析报告.html')
  assert.match(page.headers['Content-Type'], /^text\/html/)
  assert.match(page.body, /sourcePathsToggle/)
  assert.match(request('details/ko_kr.js?v=2026').body, /^window\.ASR_DETAILS=/)
  assert.equal(request('details/ko_kr.js', 'HEAD').body, undefined)
  assert.equal(request('missing.js').statusCode, 404)
})


test('报告右上角语种搜索与图表筛选双向同步，支持多关键词',()=>{
 const html=readReportPackage()['综合分析报告.html']
 assert.match(html,/id="reportHeaderSearch"/)
 assert.match(html,/chart.value=top.value/)
 assert.match(html,/top.value=chart.value/)
 assert.match(html,/every\(word=>/)
})

test('包含查询保留所有地区结果，顶部、图表与汇总表搜索联动且可清空',()=>{
 const files=readReportPackage(),html=files['综合分析报告.html']
 const rows=JSON.parse(files['summary.json']).languages
 const predicate=html.match(/DATA\.languages\.filter\(r=>(q\.split.+?)&&\(r\.comparison\.public/)[1]
 const filter=q=>vm.runInNewContext(`rows.filter(r=>${predicate}).map(r=>r.language)`,{rows,q})
 const expected=rows.filter(r=>r.language.includes('西班牙语')).map(r=>r.language)
 assert.deepEqual(Array.from(filter('西班牙语')),expected)
 assert.ok(filter('西班牙语').some(label=>label.includes('拉丁美洲')))
 assert.ok(filter('拉丁美洲 西班牙语').length>0)
 assert.equal(filter('西班牙语 %').length,0)
 assert.equal(filter('').length,rows.length)
 const controls=Object.fromEntries(['reportHeaderSearch','chartSearch','search'].map(id=>[id,{
   value:'',listeners:[],addEventListener(_type,fn){this.listeners.push(fn)},
   dispatchEvent(){this.listeners.forEach(fn=>fn())},
 }]))
 const script=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].at(-1)[1]
 vm.runInNewContext(script,{document:{getElementById:id=>controls[id]},Event:class {}})
 for(const id of Object.keys(controls)){
   controls[id].value='西班牙语';controls[id].dispatchEvent()
   assert.ok(Object.values(controls).every(input=>input.value==='西班牙语'))
   controls[id].value='';controls[id].dispatchEvent()
   assert.ok(Object.values(controls).every(input=>input.value===''))
 }
})
