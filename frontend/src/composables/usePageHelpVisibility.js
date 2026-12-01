import {nextTick,onBeforeUnmount,onMounted,ref} from 'vue'
export function usePageHelpVisibility(){
 const hasLocalHelp=ref(false);let observer,frame
 function inspect(){cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>{const root=document.querySelector('.main-content');hasLocalHelp.value=!!root&&[...root.querySelectorAll('button')].some(button=>button.getClientRects().length&&!button.closest('.el-overlay,.el-dialog,.el-popper')&&/帮助/.test((button.getAttribute('aria-label')||'')+' '+button.textContent))})}
 onMounted(async()=>{await nextTick();const root=document.querySelector('.main-content');if(root){observer=new MutationObserver(inspect);observer.observe(root,{subtree:true,childList:true,attributes:true,attributeFilter:['style','class']})}inspect()})
 onBeforeUnmount(()=>{observer?.disconnect();cancelAnimationFrame(frame)})
 return {hasLocalHelp}
}
