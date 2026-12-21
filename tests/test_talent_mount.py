from pathlib import Path

import pytest
import yaml

from deploy.check_talent_mount import SOURCE, TARGET, check


def test_release_mount_and_previous_files(tmp_path):
    config = yaml.safe_load((Path(__file__).parents[1] / 'deploy/docker-compose.cloud.yml').read_text('utf8'))
    mounts = config['services']['backend']['volumes']
    bind = next(v for v in mounts if isinstance(v, dict) and v['target'] == TARGET)
    assert bind['source'] == SOURCE.as_posix()
    assert bind['bind']['create_host_path'] is False
    config['services']['backend']['volumes'] = [bind]
    old = tmp_path / 'release'
    old.mkdir()
    source = tmp_path / 'stable'
    with pytest.raises(ValueError, match='配置'):
        check(config, old, source)
    bind['source'] = str(source)
    with pytest.raises(ValueError, match='缺失'):
        check(config, old, source)
    source.mkdir()
    with pytest.raises(ValueError, match='无文件'):
        check(config, old, source)
    (source / 'original').write_bytes(b'previous')
    (old / 'new').write_bytes(b'new')
    with pytest.raises(ValueError, match='缺失 1'):
        check(config, old, source)
    (source / 'new').write_bytes(b'bad')
    with pytest.raises(ValueError, match='冲突 1'):
        check(config, old, source)
    assert (source / 'new').read_bytes() == b'bad'
    (source / 'new').write_bytes(b'new')
    check(config, old, source)
    check(config, source, source)
