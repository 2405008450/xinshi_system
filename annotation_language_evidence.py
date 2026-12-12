"""按语种匹配已发布转写报告；只读使用原报告数据，不跨来源合并 CER。"""
import re
import unicodedata
from annotation_transcription_report_service import get_report_dataset, ReportDataError

PUBLIC_NOTE='公开基准：使用带有标准参考转写的公开音频数据集（如具备标准转写的 YouTube 音频），对 AI 转写结果进行文本比对评估；具体来源以报告记录为准。'
HUMAN_NOTE='人工听写对照：将 AI 转写初稿与人工独立听写稿进行比对评估，不包含基于 AI 初稿校订的版本。两类结果的音频、参考文本和模型可能不同。'


def normalized(value):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',str(value or '')).casefold())


def lookup_evidence(language):
    try:dataset=get_report_dataset()
    except ReportDataError:return {'matched':False,'unavailable':True}
    rows=dataset.summary['languages']
    labels=[getattr(language,key,None) for key in ('label','name_zh','short_name_zh','name_en','short_name_en')]
    labels.extend(alias.alias for alias in getattr(language,'aliases',[]) if getattr(alias,'is_active',False))
    names={normalized(value) for value in labels if value}
    code=normalized(getattr(language,'code',None)).replace('-','_')
    exact_codes=[row for row in rows if code and row['language_code']==code]
    if '_' in code and not exact_codes and any(row['language_code'].split('_')[0]==code.split('_')[0] for row in rows):
        return {'matched':False,'unavailable':False}
    matches=exact_codes or [row for row in rows if normalized(row['language']) in names]
    if not matches:
        # 仅在报告中唯一时使用基础语言名称/代码；不将不同地区变体强行合并。
        matches=[row for row in rows if normalized(re.split(r'[（(]',row['language'])[0]) in names
                 or code and row['language_code'].split('_')[0]==code]
        if len(matches)==1 and sum(row['language_code'].split('_')[0]==matches[0]['language_code'].split('_')[0] for row in rows)>1:
            matches=[]
    if len(matches)!=1:return {'matched':False,'unavailable':False}
    row=matches[0]
    public=next((item for item in dataset.summary['public_results'] if item['language_code']==row['language_code'] and item['model']==row.get('public_best')),None)
    def metric(cer,model=None,samples=0,coverage=None):
        return dict(cer=cer,agreement=None if cer is None else 1-cer,model=model,samples=samples,coverage=coverage)
    human=row.get('human_independent') or {}
    human_models=[item['model'] for item in row.get('human_by_model',[]) if item.get('cohort')=='human_independent']
    return dict(matched=True,unavailable=False,language=row['language'],language_code=row['language_code'],
        report_id=dataset.metadata()['report_id'],report_date=dataset.summary['generated_date'],human_date=dataset.summary['human_analysis_date'],
        public=metric(row.get('public_best_cer'),dataset.summary['models'].get(row.get('public_best')),public.get('success',0) if public else 0,row.get('public_best_coverage')),
        human=metric(human.get('cer'),'、'.join(dataset.summary['models'].get(key,key) for key in dict.fromkeys(human_models)) or None,human.get('n',0)))


def project_evidence_fields(db,project):
    from talent_overview_service import lookup_language_reserves
    ids=list(dict.fromkeys(value for item in getattr(project,'language_items',[]) for value in (item.source_language_id,item.target_language_id) if value))
    if not ids:return []
    reserves=lookup_language_reserves(db,ids)
    lines=[]
    for row in reserves:
        label=row.get('requested_label') or str(row['language_id'])
        reserve=str(row['total']) if row.get('matched') else '暂无匹配数据'
        evaluation=row.get('transcription_evaluation') or {}
        def result(kind):
            item=evaluation.get(kind) or {}
            if item.get('agreement') is None:return '暂无数据'
            return f"{item['agreement']:.2%}（{item.get('model') or '模型未标明'}，{item.get('samples',0)}个样本）"
        lines.append(f"{label}：人才储备合计 {reserve}；公开基准 {result('public')}；人工听写对照 {result('human')}；报告日期 {evaluation.get('report_date') or '-'}")
    return [('语种人才储备与转写评估','\n'.join(lines)),('评估口径',PUBLIC_NOTE+'\n'+HUMAN_NOTE+'\n字符一致率=1−CER，不等同于实际识别准确率；储备合计未经地区筛选、未经人员去重。')]
