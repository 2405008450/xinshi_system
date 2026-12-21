"""只读核对 Compose 展开结果和当前附件目录，禁止输出完整配置。"""
import hashlib
import json
import os
from pathlib import Path
import sys


SOURCE = Path('/home/ubuntu/apps/xinshi_system/data/talent_uploads')
TARGET = '/app/data/talent_uploads'


def files(root):
    def fail(error):
        raise error

    for base, dirs, names in os.walk(root, onerror=fail):
        filenames = set(names)
        for name in dirs + names:
            path = Path(base) / name
            if path.is_symlink():
                raise ValueError('附件路径存在链接')
            if name in filenames:
                yield path


def check(config, current, source=SOURCE):
    volumes = config['services']['backend']['volumes']
    mounts = [v for v in volumes if v.get('target') == TARGET]
    if len(mounts) != 1 or mounts[0].get('type') != 'bind' or (
        mounts[0].get('source') != str(source) or mounts[0].get('read_only')
        or mounts[0].get('bind', {}).get('create_host_path', False)
    ):
        raise ValueError('附件挂载配置不符合预期')
    if not current.is_absolute() or not current.is_dir() or not source.is_dir():
        raise ValueError('当前或目标附件目录缺失')
    if source.resolve() != source or current.resolve() != current:
        raise ValueError('附件目录存在路径重定向')
    if not any(p.is_file() for p in files(source)):
        raise ValueError('目标附件目录无文件')
    if current == source:
        return
    missing = conflicts = 0
    for path in files(current):
        dest = source / path.relative_to(current)
        if path.is_symlink() or dest.resolve() != dest:
            raise ValueError('附件路径存在链接')
        if not dest.is_file():
            missing += 1
        elif digest(path) != digest(dest):
            conflicts += 1
    if missing or conflicts:
        raise ValueError(f'目标目录缺失 {missing} 个附件，同名内容冲突 {conflicts} 个')


def digest(path):
    with path.open('rb') as stream:
        value = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
        return value.digest()


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('请提供当前容器的附件挂载源路径')
    try:
        check(json.load(sys.stdin), Path(sys.argv[1]))
    except (KeyError, OSError, ValueError) as error:
        sys.exit(f'附件检查失败，停止切换。{error}')
    print('人才附件挂载检查通过')
