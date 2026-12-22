"""本机文件统计任务；结果按用户隔离，临时上传文件用后删除。

采用常驻多进程 Worker 池（普通文档池 + OCR 专用池）与任务内并行调度：
- 消除逐文件冷启动 Python 解释器与重复加载 OCR 模型的开销；
- 保留单文件隔离、超时强杀与自动重建机制；
- 优化 UNC 共享目录扫描、旧版 Office 批量转换与相同文件短期结果缓存。
"""
import atexit
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path, PureWindowsPath
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4
from document_local_ocr import IMAGE_EXTENSIONS
from document_word_count_worker import (
    DEFER_OCR_STATUS,
    EXTENSIONS,
    LEGACY_OFFICE_EXTENSIONS,
    POLICY,
    STATISTIC_FIELDS,
    find_libreoffice,
)
from path_security import validate_managed_path

MAX_FILES = 50
MAX_BYTES = 50 * 1024 * 1024
MAX_TOTAL = 200 * 1024 * 1024
SINGLE_FILE_TIMEOUT = 300
SINGLE_SOURCE_MESSAGE = '本选项卡只提取一级文件夹里的一个文件。目录有多个文件或包含子文件夹时，请到「新增母子订单」选项卡处理。'

_WORKER_SCRIPT = str(Path(__file__).with_name('document_word_count_worker.py'))


def _env_int(name, default, minimum=1, maximum=32):
    raw = os.getenv(name, '').strip()
    if raw.isdigit():
        return max(minimum, min(maximum, int(raw)))
    return max(minimum, min(maximum, default))


_CPU_COUNT = os.cpu_count() or 4
_DOC_WORKERS = _env_int('WORD_COUNT_DOC_WORKERS', min(12, max(2, _CPU_COUNT // 2)), 1, 24)
_OCR_WORKERS = _env_int('WORD_COUNT_OCR_WORKERS', min(6, max(1, _CPU_COUNT // 8)), 1, 12)
_MAX_CONCURRENT_JOBS = _env_int('WORD_COUNT_MAX_JOBS', 4, 2, 16)

_pool = ThreadPoolExecutor(max_workers=_MAX_CONCURRENT_JOBS, thread_name_prefix='file-word-count')
_lock = threading.Lock()
_jobs = {}

_CACHE_TTL_SECONDS = 600.0
_CACHE_MAX_ENTRIES = 512
_result_cache = OrderedDict()
_cache_lock = threading.Lock()


class _WorkerProcess:
    """单个常驻隔离解析子进程，通过 stdin/stdout JSONL 通信。"""

    def __init__(self):
        self._proc = subprocess.Popen(
            [sys.executable, _WORKER_SCRIPT, '--serve'],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding='utf-8',
            bufsize=1,
            env={**os.environ, 'PYTHONIOENCODING': 'utf-8'},
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        self.alive = True

    def is_healthy(self):
        return self.alive and self._proc.poll() is None

    def kill(self):
        self.alive = False
        try:
            if self._proc.poll() is None:
                self._proc.kill()
                self._proc.wait(timeout=3)
        except Exception:
            pass
        for stream in (self._proc.stdin, self._proc.stdout):
            try:
                if stream:
                    stream.close()
            except Exception:
                pass

    def close(self):
        self.alive = False
        try:
            if self._proc.stdin and not self._proc.stdin.closed:
                self._proc.stdin.close()
        except Exception:
            pass
        try:
            if self._proc.poll() is None:
                self._proc.wait(timeout=2)
        except Exception:
            self.kill()
        else:
            try:
                if self._proc.stdout:
                    self._proc.stdout.close()
            except Exception:
                pass

    def run(self, payload, timeout=SINGLE_FILE_TIMEOUT, cancel_event=None):
        if cancel_event is not None and cancel_event.is_set():
            return dict(status='cancelled', words=None, message='已取消统计')
        timed_out = threading.Event()

        def _on_timeout():
            timed_out.set()
            self.kill()

        timer = threading.Timer(timeout, _on_timeout)
        timer.daemon = True
        timer.start()
        try:
            self._proc.stdin.write(json.dumps(payload, ensure_ascii=False) + '\n')
            self._proc.stdin.flush()
            line = self._proc.stdout.readline()
            if cancel_event is not None and cancel_event.is_set():
                return dict(status='cancelled', words=None, message='已取消统计')
            if timed_out.is_set():
                return dict(status='failed', words=None, message=f'文件统计超过 {timeout} 秒，请拆分或转换后重试')
            if not line:
                self.kill()
                return dict(status='failed', words=None, message='文件解析进程失败')
            return json.loads(line)
        except Exception as exc:
            self.kill()
            if cancel_event is not None and cancel_event.is_set():
                return dict(status='cancelled', words=None, message='已取消统计')
            if timed_out.is_set():
                return dict(status='failed', words=None, message=f'文件统计超过 {timeout} 秒，请拆分或转换后重试')
            return dict(status='failed', words=None, message=str(exc) or '文件解析进程失败')
        finally:
            timer.cancel()


class _PersistentWorkerPool:
    """懒启动、受限并发的常驻子进程池，支持单文件超时强杀并自动重建。"""

    def __init__(self, max_workers):
        self.max_workers = max(1, int(max_workers))
        self._sem = threading.BoundedSemaphore(self.max_workers)
        self._idle = queue.LifoQueue()
        self._closed = False
        self._state_lock = threading.Lock()
        self._all = set()

    def _acquire(self):
        self._sem.acquire()
        if self._closed:
            self._sem.release()
            raise RuntimeError('文件统计工作池已关闭')
        while True:
            try:
                worker = self._idle.get_nowait()
            except queue.Empty:
                worker = _WorkerProcess()
                with self._state_lock:
                    self._all.add(worker)
                return worker
            if worker.is_healthy():
                return worker
            with self._state_lock:
                self._all.discard(worker)
            worker.kill()

    def _release(self, worker):
        try:
            if not self._closed and worker.is_healthy():
                self._idle.put(worker)
            else:
                with self._state_lock:
                    self._all.discard(worker)
                worker.kill()
        finally:
            self._sem.release()

    def execute(self, payload, timeout=SINGLE_FILE_TIMEOUT, cancel_event=None, on_worker_start=None, on_worker_end=None):
        if cancel_event is not None and cancel_event.is_set():
            return dict(status='cancelled', words=None, message='已取消统计')
        worker = self._acquire()
        if cancel_event is not None and cancel_event.is_set():
            self._release(worker)
            return dict(status='cancelled', words=None, message='已取消统计')
        if on_worker_start is not None:
            on_worker_start(worker)
        try:
            return worker.run(payload, timeout=timeout, cancel_event=cancel_event)
        finally:
            if on_worker_end is not None:
                on_worker_end(worker)
            self._release(worker)

    def shutdown(self):
        self._closed = True
        with self._state_lock:
            workers = list(self._all)
            self._all.clear()
        for worker in workers:
            worker.close()


_doc_pool = _PersistentWorkerPool(_DOC_WORKERS)
_ocr_pool = _PersistentWorkerPool(_OCR_WORKERS)


def shutdown_workers():
    _doc_pool.shutdown()
    _ocr_pool.shutdown()


atexit.register(shutdown_workers)


def _cache_key(path, hidden, extra, extraction_mode="full", image_mode="detect", certificate=False):
    try:
        stat_info = os.stat(path)
    except OSError:
        return None
    return (str(path).casefold(), stat_info.st_size, stat_info.st_mtime_ns, bool(hidden), bool(extra), POLICY, extraction_mode, image_mode, certificate)


def _cache_get(key):
    if key is None:
        return None
    now = time.monotonic()
    with _cache_lock:
        entry = _result_cache.get(key)
        if not entry:
            return None
        expires_at, row = entry
        if expires_at < now:
            _result_cache.pop(key, None)
            return None
        _result_cache.move_to_end(key)
        return dict(row)


def _cache_put(key, row):
    if key is None or row.get('status') != 'counted':
        return
    expires_at = time.monotonic() + _CACHE_TTL_SECONDS
    with _cache_lock:
        _result_cache[key] = (expires_at, dict(row))
        _result_cache.move_to_end(key)
        while len(_result_cache) > _CACHE_MAX_ENTRIES:
            _result_cache.popitem(last=False)


def managed_root(value):
    normalized = validate_managed_path(value)
    if not normalized or not normalized.startswith('\\\\'):
        raise ValueError('请输入允许访问的 UNC 共享路径，例如 \\\\Win-server\\共享目录')
    return Path(normalized)


def validate_components(path, root, validated_cache=None):
    from project_file_service import _is_reparse_point
    current = path
    checked = []
    while True:
        if validated_cache is not None and current in validated_cache:
            break
        if current.is_symlink() or _is_reparse_point(current):
            raise ValueError('不能读取符号链接或目录联接')
        checked.append(current)
        if current == root:
            break
        if current == current.parent:
            raise ValueError('文件超出共享目录')
        current = current.parent
    if validated_cache is not None:
        validated_cache.update(checked)


def single_source_file(value):
    """Read only the selected file or the immediate contents of a shared directory."""
    from project_file_service import _should_ignore_source_file

    root = managed_root(value)
    validate_components(root, Path(root.anchor))
    if root.is_file():
        return root
    if not root.is_dir():
        raise ValueError('原文路径不存在或当前服务无权访问')

    file = None
    with os.scandir(root) as entries:
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                raise ValueError(SINGLE_SOURCE_MESSAGE)
            if _should_ignore_source_file(entry.name):
                continue
            if entry.is_symlink():
                raise ValueError(SINGLE_SOURCE_MESSAGE)
            if not entry.is_file(follow_symlinks=False):
                continue
            candidate = root / entry.name
            validate_components(candidate, root)
            if file is not None:
                raise ValueError(SINGLE_SOURCE_MESSAGE)
            file = candidate
    if file is None:
        raise ValueError('原文路径中没有可读取的文件')
    return file


def discover(value, recursive=True):
    from project_file_service import _is_reparse_point

    root = managed_root(value)
    validate_components(root, Path(root.anchor))
    if root.is_file():
        if root.suffix.lower() not in EXTENSIONS:
            raise ValueError('不支持该文件类型')
        return [dict(relative_path=root.name, size=root.stat().st_size)]
    if not root.is_dir():
        raise ValueError('共享目录不存在或当前登录会话无权访问')

    results = []
    folders = 0
    entries_count = 0
    stack = [(root, 0)]
    while stack:
        folder, depth = stack.pop()
        folders += 1
        if folders > 5000 or depth > 20:
            raise ValueError('目录范围过大，请选择更具体的共享文件夹')
        subfolders = []
        folder_files = []
        with os.scandir(folder) as iterator:
            for entry in iterator:
                entries_count += 1
                if entries_count > 20000:
                    raise ValueError('目录范围过大，请选择更具体的共享文件夹')
                entry_path = Path(entry.path)
                if entry.is_symlink() or _is_reparse_point(entry_path):
                    raise ValueError('不能读取符号链接或目录联接')
                if entry.is_dir(follow_symlinks=False):
                    if recursive:
                        subfolders.append((entry_path, depth + 1))
                elif entry.is_file(follow_symlinks=False):
                    name = entry.name
                    if name.startswith('~$') or entry_path.suffix.lower() not in EXTENSIONS:
                        continue
                    folder_files.append((name, entry_path, entry.stat(follow_symlinks=False).st_size))
        for _, file_path, file_size in sorted(folder_files, key=lambda item: item[0].casefold()):
            results.append(dict(relative_path=file_path.relative_to(root).as_posix(), size=file_size))
            if len(results) > 2000:
                raise ValueError('目录超过 2000 份文件，请选择更具体的共享目录')
        if recursive and subfolders:
            subfolders.sort(key=lambda item: item[0].name.casefold(), reverse=True)
            stack.extend(subfolders)
    return results


def selected_paths(value, relative_paths):
    root = managed_root(value)
    validate_components(root, Path(root.anchor))
    if not relative_paths or len(relative_paths) > MAX_FILES:
        raise ValueError('每批请选择 1 至 50 份文件')
    result = []
    seen = set()
    total = 0
    validated_dirs = {root}
    parent_root = root if root.is_dir() else root.parent
    for relative in relative_paths:
        win = PureWindowsPath(relative)
        if win.is_absolute() or win.drive or any(part in {'.', '..'} for part in win.parts):
            raise ValueError('无效的相对文件路径')
        if root.is_file():
            if relative != root.name:
                raise ValueError('文件选择与共享路径不一致')
            path = root
        else:
            path = root.joinpath(*win.parts)
        key = str(path).casefold()
        if key in seen:
            continue
        seen.add(key)
        validate_components(path, parent_root, validated_dirs)
        if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
            raise ValueError('所选文件不存在或格式不支持')
        size = path.stat().st_size
        if size > MAX_BYTES:
            raise ValueError('单个文件不能超过 50 MB')
        total += size
        if total > MAX_TOTAL:
            raise ValueError('每批文件总大小不能超过 200 MB')
        result.append((relative, path))
    return result


def submit(owner, files, include_hidden=False, include_extra=False, temporary=None, extraction_mode="full", image_mode="detect", certificate=False, refresh=False):
    if extraction_mode not in {"full", "pages_only"}:
        raise ValueError("无效的提取模式")
    if extraction_mode == "pages_only":
        # 仅提取页数时，不让上次字数选项影响任务状态和缓存。
        include_hidden = include_extra = False
        image_mode = "off"
        certificate = False
    now = time.monotonic()
    with _lock:
        for key in list(_jobs):
            if _jobs[key]['status'] in {'completed', 'failed', 'cancelled'} and now - _jobs[key]['touched'] > 3600:
                del _jobs[key]
        if sum(j['status'] in {'queued', 'running'} for j in _jobs.values()) >= 16:
            raise ValueError('统计任务较多，请稍后重试')
        if sum(j['owner'] == str(owner) and j['status'] in {'queued', 'running'} for j in _jobs.values()) >= 3:
            raise ValueError('最多同时提交 3 个统计任务')
        identity = uuid4().hex
        _jobs[identity] = dict(
            owner=str(owner),
            status='queued',
            total=len(files),
            completed=0,
            files=[],
            touched=now,
            policy=POLICY,
            include_hidden=include_hidden,
            include_extra=include_extra,
            extraction_mode=extraction_mode, image_mode=image_mode,
            cancel_event=threading.Event(),
            active_workers=set(),
        )
    _pool.submit(_execute, identity, files, include_hidden, include_extra, temporary, extraction_mode, image_mode, certificate, refresh)
    return identity


def cancel(owner, identity):
    """取消指定用户的统计任务，并立即终止该任务正在运行的隔离解析进程。"""
    workers_to_kill = []
    with _lock:
        job = _jobs.get(identity)
        if not job or job['owner'] != str(owner):
            return None
        if job['status'] not in {'completed', 'failed', 'cancelled'}:
            job['cancel_event'].set()
            job['status'] = 'cancelled'
            job['touched'] = time.monotonic()
            workers_to_kill = list(job['active_workers'])
    for worker in workers_to_kill:
        try:
            worker.kill()
        except Exception:
            pass
    return status(owner, identity)


def _batch_convert_legacy_office(files, work_dir):
    """同批存在多份同类旧版 Office 文件时，单次调用 LibreOffice 批量转换以省去重复冷启动。"""
    converted = {}
    groups = {}
    for file_index, (_, path) in enumerate(files):
        suffix = Path(path).suffix.lower()
        if suffix in LEGACY_OFFICE_EXTENSIONS:
            groups.setdefault(suffix, []).append((file_index, Path(path)))

    executable = find_libreoffice() if any(len(items) >= 2 for items in groups.values()) else None
    if not executable:
        return converted

    from wps_document_conversion import TARGETS
    target_map = TARGETS
    for suffix, items in groups.items():
        if len(items) < 2:
            continue
        target_suffix = target_map[suffix]
        stage_dir = work_dir / f'legacy_{suffix[1:]}'
        out_dir = stage_dir / 'out'
        stage_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        staged_items = []
        for file_index, src in items:
            staged = stage_dir / f'item_{file_index}{suffix}'
            try:
                shutil.copyfile(src, staged)
                staged_items.append((file_index, staged))
            except OSError:
                continue
        if len(staged_items) < 2:
            continue
        timeout = min(240, 60 + 10 * len(staged_items))
        try:
            subprocess.run(
                [
                    executable,
                    '-env:UserInstallation=' + (stage_dir / 'profile').as_uri(),
                    '--headless',
                    '--convert-to',
                    target_suffix[1:],
                    '--outdir',
                    str(out_dir),
                    *[str(staged) for _, staged in staged_items],
                ],
                capture_output=True,
                timeout=timeout,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except Exception:
            continue
        for file_index, staged in staged_items:
            candidate = out_dir / (staged.stem + target_suffix)
            if candidate.is_file():
                converted[file_index] = candidate
    return converted


def _count_single_file(file_index, name, original_path, target_path, hidden, extra, use_cache, cancel_event=None, on_worker_start=None, on_worker_end=None, extraction_mode="full", image_mode="detect", certificate=False):
    if cancel_event is not None and cancel_event.is_set():
        return dict(status='cancelled', words=None, message='已取消统计', name=name, file_index=file_index)

    cache_key = _cache_key(original_path, hidden, extra, extraction_mode, image_mode, certificate) if use_cache else None
    cached = _cache_get(cache_key)
    if cached is not None:
        cached['name'] = name
        cached['file_index'] = file_index
        return cached

    suffix = Path(target_path).suffix.lower()
    # WPS COM 可能复用桌面实例。取消时允许单次转换完成 finally 清理，
    # 不强杀正在持有隐藏文档的 Python，避免遗留文档或应用设置。
    cooperative_conversion = suffix in LEGACY_OFFICE_EXTENSIONS and not find_libreoffice()
    worker_cancel = None if cooperative_conversion else cancel_event
    worker_start = None if cooperative_conversion else on_worker_start
    worker_end = None if cooperative_conversion else on_worker_end
    if extraction_mode == "pages_only":
        row = _doc_pool.execute(
            dict(path=str(target_path), extraction_mode=extraction_mode, allow_ocr=False),
            timeout=SINGLE_FILE_TIMEOUT, cancel_event=worker_cancel,
            on_worker_start=worker_start, on_worker_end=worker_end,
        )
    elif suffix in IMAGE_EXTENSIONS:
        row = _ocr_pool.execute(
            dict(path=str(target_path), include_hidden=hidden, include_extra=extra, image_mode=image_mode, certificate_name=name if certificate else None, allow_ocr=True),
            timeout=SINGLE_FILE_TIMEOUT,
            cancel_event=cancel_event,
            on_worker_start=on_worker_start,
            on_worker_end=on_worker_end,
        )
    else:
        row = _doc_pool.execute(
            dict(path=str(target_path), include_hidden=hidden, include_extra=extra, image_mode=image_mode, certificate_name=name if certificate else None, allow_ocr=False),
            timeout=SINGLE_FILE_TIMEOUT,
            cancel_event=worker_cancel,
            on_worker_start=worker_start,
            on_worker_end=worker_end,
        )
        if row.get('status') == DEFER_OCR_STATUS:
            row = _ocr_pool.execute(
                dict(path=str(target_path), include_hidden=hidden, include_extra=extra, image_mode=image_mode, certificate_name=name if certificate else None, allow_ocr=True),
                timeout=SINGLE_FILE_TIMEOUT,
                cancel_event=cancel_event,
                on_worker_start=on_worker_start,
                on_worker_end=on_worker_end,
            )

    # 保留正文失败状态和原因。只有已验证的容器才能回填份数，不能按路径猜测。
    if (extraction_mode == 'full' and row.get('status') in {'needs_ocr', 'failed'}
            and (cancel_event is None or not cancel_event.is_set())):
        metadata = None
        if row['status'] == 'needs_ocr' and 'page_note' in row:
            metadata = row
        elif suffix in IMAGE_EXTENSIONS or suffix in {'.pdf', '.docx', '.xlsx', '.pptx'}:
            probe = _doc_pool.execute(
                dict(path=str(target_path), extraction_mode='pages_only', allow_ocr=False),
                timeout=SINGLE_FILE_TIMEOUT, cancel_event=cancel_event,
                on_worker_start=on_worker_start, on_worker_end=on_worker_end,
            )
            if probe.get('status') == 'counted':
                metadata = probe
        if metadata is not None:
            row.update(metadata_only=True, documents=1, words=None,
                       pages=metadata.get('pages'), page_note=metadata.get('page_note'),
                       page_unit=metadata.get('page_unit'))

    if use_cache and row.get('status') == 'counted':
        _cache_put(cache_key, row)
    row['name'] = name
    row['file_index'] = file_index
    return row


def _execute(identity, files, hidden, extra, temporary, extraction_mode="full", image_mode="detect", certificate=False, refresh=False):
    with _lock:
        job = _jobs.get(identity)
        if not job:
            return
        cancel_event = job['cancel_event']
        if cancel_event.is_set():
            return
        job['status'] = 'running'

    def _register_worker(worker):
        with _lock:
            current = _jobs.get(identity)
            if current:
                current['active_workers'].add(worker)

    def _unregister_worker(worker):
        with _lock:
            current = _jobs.get(identity)
            if current:
                current['active_workers'].discard(worker)

    batch_dir = None
    use_cache = temporary is None and not refresh
    try:
        has_multi_legacy = sum(1 for _, path in files if Path(path).suffix.lower() in LEGACY_OFFICE_EXTENSIONS) >= 2
        converted_map = {}
        if has_multi_legacy and not cancel_event.is_set():
            batch_dir = Path(tempfile.mkdtemp(prefix='xinshi-legacy-batch-'))
            converted_map = _batch_convert_legacy_office(files, batch_dir)

        if cancel_event.is_set():
            return

        if len(files) <= 1:
            for file_index, (name, path) in enumerate(files):
                if cancel_event.is_set():
                    break
                target = converted_map.get(file_index, path)
                row = _count_single_file(
                    file_index, name, path, target, hidden, extra, use_cache,
                    cancel_event=cancel_event, on_worker_start=_register_worker, on_worker_end=_unregister_worker, extraction_mode=extraction_mode, image_mode=image_mode, certificate=certificate,
                )
                if row.get('status') == 'cancelled' or cancel_event.is_set():
                    break
                with _lock:
                    _jobs[identity]['files'].append(row)
                    _jobs[identity]['completed'] += 1
        else:
            fanout = min(len(files), max(_DOC_WORKERS + _OCR_WORKERS, 4))
            with ThreadPoolExecutor(max_workers=fanout, thread_name_prefix='word-count-item') as executor:
                futures = [
                    executor.submit(
                        _count_single_file,
                        file_index,
                        name,
                        path,
                        converted_map.get(file_index, path),
                        hidden,
                        extra,
                        use_cache,
                        cancel_event,
                        _register_worker,
                        _unregister_worker,
                        extraction_mode, image_mode, certificate,
                    )
                    for file_index, (name, path) in enumerate(files)
                ]
                for future in as_completed(futures):
                    row = future.result()
                    if row.get('status') == 'cancelled' or cancel_event.is_set():
                        continue
                    with _lock:
                        _jobs[identity]['files'].append(row)
                        _jobs[identity]['completed'] += 1
            with _lock:
                _jobs[identity]['files'].sort(key=lambda item: item.get('file_index', 0))

        with _lock:
            if not cancel_event.is_set():
                _jobs[identity]['status'] = 'completed'
    except Exception:
        with _lock:
            if not cancel_event.is_set():
                _jobs[identity]['status'] = 'failed'
    finally:
        if batch_dir:
            shutil.rmtree(batch_dir, ignore_errors=True)
        if temporary:
            shutil.rmtree(temporary, ignore_errors=True)
        with _lock:
            if identity in _jobs:
                _jobs[identity]['active_workers'].clear()
                _jobs[identity]['touched'] = time.monotonic()


def status(owner, identity):
    with _lock:
        job = _jobs.get(identity)
        if not job or job['owner'] != str(owner):
            return None
        result = {
            key: value
            for key, value in job.items()
            if key not in {'owner', 'touched', 'cancel_event', 'active_workers'}
        }
        result['files'] = [dict(row) for row in job['files']]
    # 兼容旧缓存及未进入解析器的超时/失败结果。B 模式即使页数未知也已提取一份。
    good = []
    for index, row in enumerate(result['files']):
        counted = row['status'] == 'counted'
        if not row.get('metadata_only'):
            row['documents'] = (row.get('certificate') or {}).get('documents', 1) if counted else None
        if counted:
            good.append(row)
            # 只在返回时生成本次任务引用，不能把任务号写入文件缓存或带到下一次提取。
            if row.get('identity_groups') and row.get('certificate'):
                from translation_certificates import classify_pages
                by_page = {item['page']: item for item in row['page_counts']}
                groups = [dict(pages=pages, category=classify_pages(
                    row['name'], [by_page[n] for n in pages])['category']) for pages in row['identity_groups']]
                reference = dict(job_id=identity, file_index=index,
                                 file_name=PureWindowsPath(row['name']).name, groups=groups)
                row['certificate'] = dict(row['certificate'], identity_split=reference)
    for field in STATISTIC_FIELDS:
        # 旧任务缺少某项时不能将未知值当作零回填。
        result[field] = sum(r[field] for r in good) if all(r.get(field) is not None for r in good) else None
    result['counted_files'] = len(good)
    result['documents'] = sum(row['documents'] or 0 for row in result['files'])
    result['failed_files'] = sum(r['status'] != 'counted' for r in result['files'])
    return result
