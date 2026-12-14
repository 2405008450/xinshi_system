"""排版固定任务选项增改删：隔离SQLite，个人权限及历史内容不改写。"""
import pytest
from test_chat_participant_access import environment


def test_private_presets_can_rename_delete_without_touching_other_users(environment):
    from work_report_categories import WorkReportCategory,LAYOUT_PRESET_PARENT,add_layout_task_preset,change_layout_task_preset,category_catalog
    db,users=environment;owner,other,_=users
    owner.department=other.department='排版部';db.commit()
    created=add_layout_task_preset(db,owner,'旧固定任务')
    assert created['layout_custom_task_presets']==['旧固定任务']
    add_layout_task_preset(db,other,'其他人的任务')
    changed=change_layout_task_preset(db,owner,'旧固定任务','新固定任务')
    assert changed['layout_custom_task_presets']==['新固定任务']
    assert '旧固定任务' not in changed['layout_task_presets']
    with pytest.raises(PermissionError):change_layout_task_preset(db,owner,'其他人的任务')
    with pytest.raises(PermissionError):change_layout_task_preset(db,owner,'排版')
    with pytest.raises(ValueError):change_layout_task_preset(db,owner,'新固定任务','专检')
    with pytest.raises(ValueError):change_layout_task_preset(db,owner,'新固定任务','   ')
    result=change_layout_task_preset(db,owner,'新固定任务')
    assert result['layout_custom_task_presets']==[]
    assert '新固定任务' not in result['layout_task_presets']
    assert category_catalog(db,other)['layout_custom_task_presets']==['其他人的任务']
    assert db.query(WorkReportCategory).filter_by(scope=str(other.id),parent=LAYOUT_PRESET_PARENT).count()==1


def test_department_and_shared_options_are_protected(environment):
    from work_report_categories import WorkReportCategory,LAYOUT_PRESET_PARENT,add_layout_task_preset,change_layout_task_preset,category_catalog
    db,users=environment;owner=users[0]
    db.add(WorkReportCategory(scope='*',parent=LAYOUT_PRESET_PARENT,name='公共固定任务'));db.commit()
    with pytest.raises(PermissionError):add_layout_task_preset(db,owner,'个人任务')
    with pytest.raises(PermissionError):change_layout_task_preset(db,owner,'公共固定任务')
    owner.department='排版部';db.commit()
    assert '公共固定任务' in category_catalog(db,owner)['layout_task_presets']
    assert '公共固定任务' not in category_catalog(db,owner)['layout_custom_task_presets']
    with pytest.raises(PermissionError):change_layout_task_preset(db,owner,'公共固定任务','篡改公共项')
