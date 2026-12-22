import {test} from 'node:test'
import {extractionWarning} from '../src/utils/folderExtraction.js'
import assert from 'node:assert/strict'
import {countFileBatches, workloadTotals, recallOrders, hasRecountExtension, recountParentNumbers} from '../src/utils/translationFileCounts.js'
import {certificateChange,extractedCertificate,projectCertificate} from '../src/utils/translationCertificate.js'

test('目录重算累加所有成功文件，页数不完整时保留旧页数，失败不覆盖',()=>{
  const files=[{status:'counted',name:'a.pdf',words:2,pages:1,characters_no_spaces:5},
    {status:'counted',name:'nested/a.pdf',words:3,characters_no_spaces:6,certificate:{documents:2}}]
  assert.deepEqual(workloadTotals(files,'full'),{words:5,characters_no_spaces:11,documents:3})
  assert.deepEqual(workloadTotals(files,'pages_only'),{documents:3})
  assert.throws(()=>workloadTotals([]))
  assert.throws(()=>workloadTotals([...files,{status:'failed'}]))
  assert.deepEqual([...countFileBatches(Array(101).fill({size:1}))].map(batch=>batch.length),[50,50,1])
})

test('识别失败时只回填核实的份数和页数，目录不回填部分字数',()=>{
  const scan={name:'scan.pdf',status:'failed',metadata_only:true,pages:55,message:'单文件 OCR 最多 30 页'}
  const text={name:'text.pdf',status:'counted',pages:4,words:1114,foreign_words:1234}
  assert.deepEqual(workloadTotals([scan],'full'),{documents:1,pages:55})
  for(const files of [[scan,text],[text,scan]]) {
    assert.deepEqual(workloadTotals(files,'full'),{documents:2,pages:59})
    assert.match(extractionWarning(files),/scan.pdf.*30 页.*保留原字数/)
  }
  assert.deepEqual(workloadTotals([{...scan,pages:null},text],'full'),{documents:2})
  assert.throws(()=>workloadTotals([scan,{status:'failed',message:'文件损坏'}],'full'),/文件损坏/)
})

test('目录展开按订单层级去重，不修改原编号和名称',()=>{
  const folder={subOrderNo:'T.001',folderInfo:{}}
  const file={subOrderNo:'T.001.001',subProjectName:'x.pdf'}
  const second={subOrderNo:'T.002',subProjectName:'x.pdf'}
  const all=[folder,file,second]
  const before=structuredClone(all)
  assert.deepEqual(recallOrders(all,[folder,file]),[file])
  assert.deepEqual(recallOrders(all,all),[file,second])
  assert.deepEqual(all,before)
})

test('重提按项目名称判断扩展名，保留独立目录和有扩展名的上级原文件',()=>{
  const root = {orderNo:'TP-261103-023',projectName:'1. 原文',networkFilePath:'D:/资料/原文.pdf'}
  const parent = {subOrderNo:root.orderNo+'.001',subProjectName:'申请材料'}
  const file = {subOrderNo:parent.subOrderNo+'.001',subProjectName:'材料.PDF',networkFilePath:'同上一级订单'}
  const standalone = {subOrderNo:root.orderNo+'.002',subProjectName:'原文目录'}
  const parents = recountParentNumbers([parent,file,standalone])
  assert.deepEqual([...parents],[root.orderNo,parent.subOrderNo])
  assert.equal(hasRecountExtension(root),false)
  assert.equal(hasRecountExtension(parent),false)
  assert.equal(hasRecountExtension({...root,sourceFileName:'原文.DOCX'}),true)
  assert.equal(hasRecountExtension(file),true)
  assert.equal(parents.has(standalone.subOrderNo),false)
  assert.equal(recountParentNumbers([]).has(root.orderNo),false)
})

test('凯琛单文件或同类文件可回填，混合类型和未识别文件不推断整单类型',()=>{
  const award={status:'counted',certificate:{category:'获奖证书',review:false,documents:2}}
  const scan={...award,status:'needs_ocr'}
  assert.deepEqual(extractedCertificate([award]),{category:'获奖证书',review:false})
  assert.deepEqual(extractedCertificate([award,scan]),{
    category:'获奖证书',review:true,review_reasons:['未识别到正文，请核对原件或重新进行 OCR 识别'],
  })
  for(const other of [{status:'counted'}, {...award,status:'failed'}, {status:'counted',certificate:{category:'成绩单'}}]){
    assert.equal(extractedCertificate([award,other]),null)
  }
  assert.equal(extractedCertificate([]),null)
})

test('仅更新分类时也保护原类型和版本，母单和子单均可单改核实标记',()=>{
  const bank=projectCertificate({}, {file_type_secondary:'银行流水',bank_variant:'下载版'})
  const file={status:'counted',certificate:{category:'银行流水',review:true}}
  const next=extractedCertificate([file],bank)
  assert.equal(next.variant,'下载版')
  assert.deepEqual(certificateChange(bank,next,'file',true),{
    certificate:next,expected_category:'银行流水',expected_variant:'下载版',project_file_id:'file',
  })
  assert.deepEqual(certificateChange(bank,next),{certificate:next,expected_category:'银行流水',expected_variant:'下载版'})
  const award={category:'获奖证书',review:true}
  assert.deepEqual(certificateChange(bank,award,'f',true),{certificate:award,expected_category:'银行流水',expected_variant:'下载版',project_file_id:'f'})
  assert.deepEqual(certificateChange(null,award),{certificate:award,expected_category:null,expected_variant:null})
  assert.equal(certificateChange(bank,null),null)
  assert.equal(projectCertificate({fileTypeSecondary:'科技'}),null)
  assert.equal(projectCertificate({fileTypeSecondary:'身份证'}).category,'身份证')
})

test('同类重提按本次识别结果替换原因，单页成绩单不沿用上次核实提示',()=>{
  const previous=projectCertificate({},{
    file_type_secondary:'成绩单',
    certificate:{category:'成绩单',review:true,review_reasons:['成绩单共 2 页，按页计为 2 份']},
  })
  assert.deepEqual(previous.review_reasons,['成绩单共 2 页，按页计为 2 份'])
  const counted=certificate=>({status:'counted',certificate:{category:'成绩单',...certificate}})
  const next=extractedCertificate([
    counted({review:true,reviewReasons:['未取得页数']}),
    counted({review:true,review_reasons:['未取得页数','其他原因']}),
  ],previous)
  assert.deepEqual(next.review_reasons,['未取得页数','其他原因'])
  assert.deepEqual(certificateChange(previous,next,'file').certificate,next)
  const clear=extractedCertificate([counted({review:false,documents:1})],previous)
  assert.deepEqual(certificateChange(previous,clear,'file').certificate,{category:'成绩单',review:false})
  assert.equal(certificateChange(clear,clear,'file'),null)
})
