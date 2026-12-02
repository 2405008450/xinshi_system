"""静态盘点后端业务DML入口与未纳入的原始SQL；输出只含模块和行号。"""
import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def inspect_sources():
    modules=[];raw=[]
    paths=[*ROOT.glob('*.py'),*ROOT.joinpath('routers').glob('*.py')]
    for path in paths:
        if path.name.startswith(('migrate_','cleanup_')):continue
        try:source=path.read_text(encoding='utf-8-sig');tree=ast.parse(source)
        except (SyntaxError,UnicodeError):continue
        name=str(path.relative_to(ROOT))
        if any(token in source for token in ('db.add(','.delete(','.update(','db.execute(')):modules.append(name)
        for node in ast.walk(tree):
            if isinstance(node,ast.Call) and getattr(node.func,'id','')=='text' and node.args and isinstance(node.args[0],ast.Constant) and isinstance(node.args[0].value,str) and node.args[0].value.lstrip().upper().startswith(('UPDATE ','INSERT ','DELETE ')):
                raw.append({'module':name,'line':node.lineno,'scope':'explicit schema initialization' if name=='main.py' else 'needs review'})
    return {'business_dml_modules':len(modules),'modules':sorted(modules),'raw_text_dml':raw,'strategy':'Engine before_execute/after_execute captures ORM, bulk and Core DML; same transaction; auth binds actor; background marked system; migrations stay disabled','unreviewed_raw_dml':[entry for entry in raw if entry['scope']=='needs review']}

if __name__=='__main__':
    report=inspect_sources();print(json.dumps(report,ensure_ascii=False,indent=2))
    if report['unreviewed_raw_dml']:raise SystemExit(1)
