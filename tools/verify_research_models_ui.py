"""研究任务模型编辑验收入口；复用新版级联、动态宽度与水平滚动完整回归。"""
from pathlib import Path
import runpy
runpy.run_path(str(Path(__file__).with_name('verify_research_form_regressions_ui.py')),run_name='__main__')
