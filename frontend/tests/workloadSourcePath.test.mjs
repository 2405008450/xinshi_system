import test from 'node:test'
import assert from 'node:assert/strict'
import {
  localWorkloadSource, matchingWorkloadPath, sameWorkloadPath, sharedWorkloadSource, workloadPath,
} from '../src/utils/workloadSourcePath.js'

const root = '\\\\demo.invalid\\share\\原文'
const files = ['下级/成绩单.pdf', '身份证.docx', '学位证.pdf'].map(relative_path => ({relative_path}))

test('原文路径忽略复制时的引号、大小写、斜杠和目录尾分隔符', () => {
  assert.equal(workloadPath(' "//demo.invalid/share/原文/" '), root)
  assert.ok(sameWorkloadPath(root, '//DEMO.invalid/share/原文/'))
  assert.ok(!sameWorkloadPath('D:/原稿/成绩单.pdf', 'D:/改稿/成绩单.pdf'))
})

test('本机浏览器只提供名称时不推断绝对路径，允许校验用户填写的完整路径', () => {
  const name = '成绩单.pdf'
  assert.deepEqual(localWorkloadSource([{name}]), {name, path:'', manual:true})
  assert.equal(matchingWorkloadPath('"D:/原文/成绩单.PDF"', name), 'D:\\原文\\成绩单.PDF')
  assert.equal(matchingWorkloadPath(root + '\\' + name, name), root + '\\' + name)
  for (const value of ['D:/原文/身份证.pdf','../成绩单.pdf','C:/fakepath/成绩单.pdf','D:/原文/../成绩单.pdf',
    '//成绩单.pdf','D:/a*/成绩单.pdf','D:/x:/成绩单.pdf','D://x/成绩单.pdf']) {
    assert.equal(matchingWorkloadPath(value, name), '')
  }
})

test('手选本机文件夹只同步根目录，多个散选文件不能用一个目录冒充', () => {
  const file = {name:'A.pdf', webkitRelativePath:'原文/原文/A.pdf'}
  assert.deepEqual(localWorkloadSource([file]), {name:'原文',path:'',manual:true})
  assert.deepEqual(localWorkloadSource([{...file,path:'D:\\项目\\原文\\原文\\A.pdf'}]),
    {name:'原文',path:'D:\\项目\\原文',manual:false})
  assert.ok(localWorkloadSource([{name:'A.pdf'},{name:'B.pdf'}]).reason)
  assert.equal(localWorkloadSource([{name:'A.pdf',path:'D:\\原文\\B.pdf'}]).manual, true)
})

test('共享目录单选只登记所选文件的完整路径，直接输入文件路径时不能拼两次文件名', () => {
  const path = root + '\\下级\\成绩单.pdf'
  assert.equal(sharedWorkloadSource(root, [files[0]], files, true, false, root).path, path)
  const single = [{relative_path:'成绩单.pdf'}]
  assert.equal(sharedWorkloadSource(path, single, single, true, false, root).path, path)
  assert.equal(sharedWorkloadSource(root, single, single, true, false, path).path, root + '\\成绩单.pdf')
  assert.equal(sharedWorkloadSource(root, single, single, true, false, root).path, root)
})

test('共享目录部分多选和排除子文件夹不替换原文路径，递归全选和重提可同步根目录', () => {
  assert.ok(sharedWorkloadSource(root, files.slice(1), files, true, false).reason)
  assert.ok(sharedWorkloadSource(root, files, files, false, false).reason)
  assert.equal(sharedWorkloadSource(root, files, files, true, false).path, root)
  assert.equal(sharedWorkloadSource(root, [files[1]], files, false, true).path, root)
})
