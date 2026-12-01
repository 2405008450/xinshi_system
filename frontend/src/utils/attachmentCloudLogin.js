let pending
export function requestAttachmentCloudLogin(context){
 if(pending)return pending
 pending=new Promise((resolve,reject)=>window.dispatchEvent(new CustomEvent('attachment-cloud-login',{detail:{context,resolve,reject}}))).finally(()=>{pending=null})
 return pending
}
