export async function clipboardPng(blob){
 if(blob.type==='image/png')return blob
 const bitmap=await createImageBitmap(blob)
 try{const canvas=document.createElement('canvas');canvas.width=bitmap.width;canvas.height=bitmap.height;canvas.getContext('2d').drawImage(bitmap,0,0);return await new Promise((resolve,reject)=>canvas.toBlob(value=>value?resolve(value):reject(new Error('图片转换失败')),'image/png'))}finally{bitmap.close()}
}
export function copyImageBlob(blob,{clipboard=navigator.clipboard,Item=globalThis.ClipboardItem,convert=clipboardPng}={}){
 if(!clipboard?.write||!Item)return Promise.reject(new Error('当前浏览器不支持复制图片，请先下载图片'))
 // 在点击时立即调用 write，异步图片转换交给 ClipboardItem，保留用户激活。
 return clipboard.write([new Item({'image/png':Promise.resolve(blob).then(convert)})])
}
