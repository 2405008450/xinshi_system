"""口译需求发布逐行模板：只替换白名单占位符，不执行模板代码。"""
import re
from copy import deepcopy
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Column, Integer, JSON, DateTime, ForeignKey, Uuid, CheckConstraint, inspect
from models import Base
from annotation_progress_time import business_now

DEFAULT_ROWS = [{'content': '{项目标题}（{公司名称}）', 'enabled': True, 'blank_after': 1, 'label': '项目标题'},
 {'content': '{需求人数行}', 'enabled': True, 'blank_after': 0, 'label': '需求人数'},
 {'content': '{项目语言行}', 'enabled': True, 'blank_after': 0, 'label': '项目语言'},
 {'content': '{多方向人数行}', 'enabled': True, 'blank_after': 0, 'label': '多方向语言与人数'},
 {'content': '项目时间：{项目时间}', 'enabled': True, 'blank_after': 0, 'label': '项目时间'},
 {'content': '项目地点：{项目地点}', 'enabled': True, 'blank_after': 0, 'label': '项目地点'},
 {'content': '领域/行业/产品：{领域行业产品}', 'enabled': True, 'blank_after': 0, 'label': '领域/行业/产品'},
 {'content': '工作内容：{工作内容}', 'enabled': True, 'blank_after': 0, 'label': '工作内容'},
 {'content': '应聘要求：{项目语言}口译流利，临场应变能力强。XXXXXXXXX优先考虑；居住在{项目地点}及周边地区的优先考虑。',
  'enabled': True,
  'blank_after': 1,
  'label': '应聘要求'},
 {'content': '🙏投递格式：', 'enabled': True, 'blank_after': 1, 'label': '投递格式标题'},
 {'content': '#没有这边微信的（号满）-请优先投邮箱hr4@xinshifanyi.com.cn：',
  'enabled': True,
  'blank_after': 1,
  'label': '投递邮箱说明'},
 {'content': '简历 ➕"姓名+现居地 +可看看优惠的-报价xx元 一天 项目总计 ，其他费用如有说明；是否全含   +有没有做过相关的-请备注说明个人情况/经验背景等--这边提交   '
             '+Telephone请附一起   +{完整项目名称}（{公司名称}招募）+兼职来源+相关证书如有(毕业学位双证、语言水平证明之类等）”',
  'enabled': True,
  'blank_after': 1,
  'label': '简历投递说明'},
 {'content': '🌹咨询联系：优先投递邮箱（高效）👉hr4@xinshifanyi.com.cn，谢谢！！',
  'enabled': True,
  'blank_after': 1,
  'label': '咨询联系'},
 {'content': '🌹已加 '
             '口译微信的HR1-Alice//HR2-Mary微信的（号满），直接投递，不要重复添加！！{{没有前面2个的-其他临时储备沟通微信HR4-Emma（微信17324319719//Geeksbin）-注意备注语种名字和咨询兼职项目}}',
  'enabled': True,
  'blank_after': 1,
  'label': '微信联系'},
 {'content': '信实翻译公司深耕口译领域十余载，专业覆盖国际会议口译、同声传译、同传设备租赁、交替传译、商务口译五大核心场景。公司持有ISO三大国际权威认证，核心译员均具备CATTI一级资质及3年以上全职经验，曾为众多全球500强企业国际会议提供稳定口译支持。依托“会前-会中-会后”闭环服务，精准把控行业术语，保障跨语言沟通零误差，是企业国际化沟通的信赖之选。',
  'enabled': True,
  'blank_after': 0,
  'label': '公司介绍'}]

SAMPLE_VALUES = {'项目标题': '深圳中日商务陪同口译项目',
 '完整项目名称': '2026年12月9日深圳中日商务陪同口译项目',
 '公司名称': '信实深圳翻译公司',
 '需求人数行': '需求人数：2人',
 '项目语言行': '项目语言：中文 ↔ 日语',
 '多方向人数行': '',
 '项目时间': '2026年12月09日 09:00—18:00',
 '项目地点': '深圳市',
 '领域行业产品': '软件',
 '工作内容': '陪同客户参加商务会议',
 '项目语言': '中文 ↔ 日语'}

TOKEN = re.compile(r'(?<!\{)\{([^{}]+)\}(?!\})')

class ReleaseLine(BaseModel):
    label: str = Field(min_length=1, max_length=100)
    content: str = Field(max_length=10000)
    enabled: bool = True
    blank_after: int = Field(default=0, ge=0, le=5)

    @field_validator('content')
    @classmethod
    def known_variables(cls, value):
        unknown = set(TOKEN.findall(value)) - SAMPLE_VALUES.keys()
        if unknown:
            raise ValueError('不支持的占位符：' + '、'.join(sorted(unknown)))
        return value

DEFAULT_NOTICE = {
    'text': '补充写上/或者没有的自行删除',
    'image': '/interpretation-demand-release-notice.png',
}

class ReleaseNotice(BaseModel):
    text: str = Field(default=DEFAULT_NOTICE['text'], max_length=10000)
    image: str = Field(default=DEFAULT_NOTICE['image'], max_length=250)

    @field_validator('image')
    @classmethod
    def allowed_image(cls, value):
        if value in ('', DEFAULT_NOTICE['image']):
            return value
        if not re.fullmatch(r'screenshot://[0-9a-fA-F-]{36}#[0-9a-fA-F]{64}', value):
            raise ValueError('请通过截图上传控件选择图片')
        from editor_screenshot_service import valid_references
        if not valid_references(value):
            raise ValueError('截图引用无效，请重新上传')
        return value

class InterpretationDemandReleaseSettings(Base):
    __tablename__ = 'interpretation_demand_release_settings'
    __table_args__ = (CheckConstraint('id = 1', name='ck_interpretation_release_settings_singleton'),)
    id = Column(Integer, primary_key=True)
    lines = Column(JSON, nullable=False)
    updated_by = Column(Uuid, ForeignKey('app_user.id'))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=business_now)

def ready(db):
    return inspect(db.connection()).has_table(InterpretationDemandReleaseSettings.__tablename__)

def saved_document(db):
    row = db.get(InterpretationDemandReleaseSettings, 1) if ready(db) else None
    document = row.lines if row is not None else None
    if isinstance(document, list):
        document = {'lines': document}
    return deepcopy(document or {})

def saved_lines(db):
    return saved_document(db).get('lines', deepcopy(DEFAULT_ROWS))

def saved_notice(db):
    return saved_document(db).get('notice', deepcopy(DEFAULT_NOTICE))

def render_release(lines, values):
    output = []
    for raw in lines:
        line = ReleaseLine.model_validate(raw)
        if not line.enabled:
            continue
        content = TOKEN.sub(lambda match: values.get(match.group(1), ''), line.content).replace('{{', '{').replace('}}', '}').strip()
        if not content:
            continue
        output.append(content)
        output.extend([''] * line.blank_after)
    return '\n'.join(output).rstrip()
