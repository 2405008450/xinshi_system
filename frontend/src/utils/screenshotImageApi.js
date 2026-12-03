import api from '@/api'
import { uploadEditorScreenshot, uploadEditorDesignFile } from './uploadEditorScreenshot'
import {isIllustratorFile} from './illustratorFiles'
import { screenshotIds } from './screenshotReferences'
export const screenshotImageApi={
  async upload(_section,file){const image=await (isIllustratorFile(file)?uploadEditorDesignFile(file,'business'):uploadEditorScreenshot(file,'business'));return {...image,src:image.reference}},
  read(src,signal,params){const ids=screenshotIds(src);if(!ids.length)throw new Error('截图引用无效');return api.get(`/editor-screenshots/${ids[0]}`,{responseType:'blob',timeout:60000,screenshotIds:ids,signal,params})},
  async removeDraft(){ /* 业务图片长期保留，删除编辑框中的引用不会删除图片。 */ }
}

export const chatScreenshotImageApi = {
  ...screenshotImageApi,
  async upload(_section, file) {
    const image = await (isIllustratorFile(file)?uploadEditorDesignFile(file,'chat'):uploadEditorScreenshot(file, 'chat'))
    return { ...image, src: image.reference }
  },
}
