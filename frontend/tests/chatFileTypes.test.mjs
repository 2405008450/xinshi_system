import test from 'node:test'
import assert from 'node:assert/strict'
import { chatFileCategory, chatFileMaxBytes, chatFileSupported, chatClipboardFiles } from '../src/utils/chatFileTypes.js'
test('音视频按扩展名分类且大小上限100MiB，不依赖浏览器MIME', () => {
  for (const ext of ['MP4', 'mp3', 'wav', 'm4a', 'webm']) {
    assert.equal(chatFileCategory('中文文件.' + ext), 'media')
    assert.equal(chatFileMaxBytes('中文文件.' + ext), 100 * 1024 * 1024)
    assert.ok(chatFileSupported('媒体.' + ext))
  }
  assert.equal(chatFileMaxBytes('截图.PNG'), 20 * 1024 * 1024)
  assert.equal(chatFileMaxBytes('报告.pdf'), 20 * 1024 * 1024)
})

test('粘贴读取全部类型附件，files与items同时存在时不重复', () => {
  const files = [{ name: '视频.mp4' }, { name: '音频.mp3' }, { name: '文档.pdf' }, { name: '截图.png' }]
  const clipboard = { files, items: files.map(file => ({ kind: 'file', getAsFile: () => file })) }
  assert.deepEqual(chatClipboardFiles(clipboard), files)
  assert.deepEqual(chatClipboardFiles({ files: [], items: clipboard.items }), files)
})
test('纯文字及不可读取的剪贴板项不会创建附件', () => {
  assert.deepEqual(chatClipboardFiles(null), [])
  assert.deepEqual(chatClipboardFiles({ items: [{ kind: 'string' }, { kind: 'file', getAsFile: () => null }] }), [])
})

test('聊天允许行业文件、未知格式和无后缀文件，业务附件仍按原规则', async () => {
  const { checkEditorAttachment } = await import('../src/utils/editorAttachmentFiles.js')
  for (const name of ['译文.sdlxliff','记忆库.tmx','字幕.srt','图纸.dwg','海报.tiff','README','自定义.xyz123']) {
    assert.ok(chatFileSupported(name))
    checkEditorAttachment({ name, size: 123 }, true)
    assert.throws(() => checkEditorAttachment({ name, size: 123 }))
  }
  assert.throws(() => checkEditorAttachment({ name: '大文件.tmx', size: 20971521 }, true))
  for (const name of ['报价.pdf.EXE','附件．ｃｍｄ','x.lnk','x.ps1','x.js','x.bat.','x.docm','x\u202efdp.scr','../a.txt']) {
    assert.equal(chatFileSupported(name), false)
    assert.throws(() => checkEditorAttachment({ name, size: 123 }, true))
  }
})
