export {INVOICE_PRIORITY_NOTICE,isInvoiceWindowTitle} from './invoiceOpeningNotice.js'
export const INVOICE_TAX_ROWS = [
  ['增值税', '一般纳税人提供适用一般计税的翻译等服务，通常适用6%税率；应纳税额还涉及进项抵扣。小规模纳税人适用征收率及减免政策，符合条件的相关应税交易在2026—2027年可按3%减按1%征收。跨境、免税及放弃优惠等情形须另行判断。'],
  ['企业所得税', '以应纳税所得额为基础，通常不是按发票金额直接计征。法定税率一般为25%；符合小型微利企业等条件的，按相应优惠办理。总分机构是否汇总纳税、如何分摊，应由财务核定，不能仅凭开票城市判断税负。'],
  ['城建税及教育附加', '城建税通常按实际缴纳的增值税、消费税计征，适用7%、5%或1%；教育费附加通常为3%，地方教育附加通常为2%，均有各自适用范围和减免条件。这里的比例不是直接叠加到发票金额上的税率。'],
  ['印花税', '按税法列举的应税凭证判断是否缴纳；不能因为签了合同或开了发票，就一律按同一比例征收。需结合具体合同实质和凭证类型判断。'],
  ['个人所得税等代扣代缴', '发放工资或向个人支付劳务报酬等款项时，可能承担个税代扣代缴义务。个税不是公司每张销售发票固定增加的一项税。'],
  ['其他税费', '有房产、土地、车辆等资产或其他应税行为时，还可能涉及房产税、城镇土地使用税、车船税等；社保、公积金及残保金等也可能形成用工成本。是否适用按实际情况核定。'],
]
export const INVOICE_TAX_SOURCES = [
  ['增值税法', 'https://shanghai.chinatax.gov.cn/bstax/ztzl/yshj/ldjj/202512/t478641.html'],
  ['2026年增值税优惠衔接政策', 'https://fgk.chinatax.gov.cn/zcfgk/c102416/c5247434/content.html'],
  ['企业所得税法', 'https://12366.chinatax.gov.cn/bzds/057/057-5-1.html'],
  ['小型微利企业所得税优惠', 'https://www.chinatax.gov.cn/chinatax/n810356/n3010387/c5211219/content.html'],
  ['城建税与教育附加', 'https://jiangsu.chinatax.gov.cn/art/2021/9/10/art_16876_1324.html'],
  ['印花税计税依据', 'https://www.chinatax.gov.cn/chinatax/n810356/n3010387/c5196049/content.html'],
  ['发票管理办法', 'https://guangdong.chinatax.gov.cn/gdsw/yfsw_gkwj/2023-10/19/content_4ab51acc51dd4b2398b93d2be8376f2c.shtml'],
]
