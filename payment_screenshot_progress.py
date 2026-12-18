"""收款截图 OCR 进度。队列与模型执行槽在同一进程，样本仅包含尺寸及单调时钟耗时。"""
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from statistics import fmean
from threading import Condition
from time import monotonic

from fastapi import HTTPException


@dataclass
class Job:
    pixels: int
    estimates: dict
    started: float = field(default_factory=monotonic)
    phase: str = 'queued'
    changed: float = 0
    durations: dict = field(default_factory=dict)

    def advance(self, phase):
        with _condition:
            now = monotonic()
            if self.phase != 'queued':
                self.durations[self.phase] = now-self.changed
            self.phase, self.changed = phase, now

    def remaining(self, now):
        seconds = sum(t for phase,t in self.estimates.items() if phase not in self.durations)
        return seconds if self.phase == 'queued' else max(0, seconds-(now-self.changed))


_condition = Condition()
_jobs = {}
_samples = deque(maxlen=10)


def estimate(pixels):
    # 首次提取与再次提取共用最近十次成功读取的各阶段平均耗时，排队时间另计。
    if _samples:
        return {phase:fmean(times[phase] for _,times in _samples)
                for phase in ('loading','recognizing','restoring')}
    return {'loading':10, 'recognizing':2+pixels/500_000, 'restoring':0.8}


def status(key):
    with _condition:
        now = monotonic()
        ahead = 0
        for count,(other,job) in enumerate(_jobs.items()):
            remaining = job.remaining(now)
            if other == key:
                return dict(phase=job.phase, ahead=count, elapsed=round(now-job.started,2),
                            remaining=round(ahead+remaining,2), estimate=round(sum(job.estimates.values()),2))
            ahead += max(1,remaining)
    return dict(phase='pending')


@contextmanager
def queued(key, pixels):
    with _condition:
        if key in _jobs:
            raise HTTPException(409,'截图正在读取，请勿重复提交')
        job = _jobs[key] = Job(pixels,estimate(pixels))
    try:
        with _condition:
            if not _condition.wait_for(lambda:next(iter(_jobs))==key,timeout=45):
                raise HTTPException(503,'识别繁忙，请重试')
            # 等待期间前面的任务可能已完成，开读时纳入最新样本。
            job.estimates = estimate(pixels)
            job.advance('loading')
        yield job
        job.advance('complete')
        if job.estimates.keys() == job.durations.keys():
            with _condition:
                _samples.append((pixels,job.durations))
    finally:
        with _condition:
            del _jobs[key]
            _condition.notify_all()
