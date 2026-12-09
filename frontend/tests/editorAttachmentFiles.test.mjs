import test from 'node:test'
import assert from 'node:assert/strict'
import {checkEditorAttachment,isEditorAttachment,editorAttachmentAccept} from '../src/utils/editorAttachmentFiles.js'

test('说明编辑框支持办公文档、压缩文件、AI等，统一验证20MB且不误把文档当图片',()=>{
  for(const name of ['合同.doc','合同.DOCX','报价.xls','报价.xlsx','资料.pdf','附件.zip','文档.rar','文档.7z','画稿.ai','笔记.md']){
    checkEditorAttachment({name,size:20,type:'application/octet-stream'})
    assert.ok(isEditorAttachment({name,type:'application/octet-stream'}))
  }
  assert.equal(isEditorAttachment({type:'image/png'}),false)
  for(const file of [{name:'a.exe',size:1},{name:'a.docx',size:0},{name:'a.zip',size:20*1024*1024+1}])assert.throws(()=>checkEditorAttachment(file))
  assert.ok(editorAttachmentAccept.includes('.pdf'))
})
