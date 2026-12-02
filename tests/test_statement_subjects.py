import pytest
from statement_subjects import subject_key,company_name

@pytest.mark.parametrize('name,key',[
 ('广州总公司','guangzhou'),('广州公司','guangzhou'),('广州信实翻译服务有限公司','guangzhou'),
 ('深圳分公司','shenzhen'),('广州信实翻译服务有限公司深圳分公司','shenzhen'),
 ('上海分公司','shanghai'),('广州信实翻译服务有限公司上海分公司','shanghai'),
 (' guangzhou ','guangzhou'),
 ('GUANGZHOU','guangzhou'),(' 广州 总公司 ','guangzhou'),('信实翻译公司','guangzhou'),
 ('广州信实翻译公司','guangzhou'),('信实翻译服务有限公司','guangzhou'),
])
def test_statement_subject_names_share_stable_key(name,key):
 assert subject_key(name)==key
 assert subject_key(company_name(name))==key


def test_custom_heading_does_not_inherit_unrelated_subject():
 assert subject_key('客户自定义抬头','shenzhen') is None
 assert company_name('客户自定义抬头','shenzhen')=='客户自定义抬头'
 assert subject_key('','shanghai')=='shanghai'
 assert subject_key('广州总公司','shenzhen')=='guangzhou'
 assert subject_key('广州公司采购部','guangzhou') is None
