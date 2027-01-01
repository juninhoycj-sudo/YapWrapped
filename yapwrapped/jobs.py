"""Bounded recap preparation. Only the polling thread can publish results."""
import time
from dataclasses import dataclass
from concurrent.futures import Future
from typing import Callable

from yapwrapped.activity import InputError
from yapwrapped.telegram_api import APIError


@dataclass
class Job:
    future: Future
    deliver: Callable
    say: Callable
    started: float
    cancelled: bool = False
    preparing: float = 0
    ready: float = 0


class RecapQueue:
    def __init__(self, executor=None, capacity=6):
        self.executor = executor
        self.capacity = capacity
        self.pending = {}

    def submit(self, chat, prepare, deliver, say):
        if chat in self.pending:
            say('Already working on a recap here. Please wait for it to finish.')
            return False
        if len(self.pending) >= self.capacity:
            say('The recap queue is full. Please try again in a minute.')
            return False
        if self.executor is None:
            try:
                deliver(prepare())
            except InputError as error:
                say(str(error))
        else:
            job = Job(None, deliver, say, time.monotonic())
            def work():
                if job.cancelled:
                    return None
                job.preparing = time.monotonic()
                result = prepare()
                job.ready = time.monotonic()
                return result
            job.future = self.executor.submit(work)
            self.pending[chat] = job
        return True

    def cancel(self, chat):
        # Retain the slot until the executor releases the work item. A burst of
        # requests followed by /clear cannot bypass the queue limit.
        if chat in self.pending:
            self.pending[chat].cancelled = True

    def drain(self):
        for chat, job in list(self.pending.items()):
            if not job.future.done():
                continue
            del self.pending[chat]
            if job.cancelled:
                continue
            try:
                delivering = time.monotonic()
                job.deliver(job.future.result())
                print(f'Recap completed - queue={job.preparing-job.started:.2f}s '
                      f'prepare={job.ready-job.preparing:.2f}s poll={delivering-job.ready:.2f}s '
                      f'delivery={time.monotonic()-delivering:.2f}s', flush=True)
                continue
            except InputError as error:
                message = str(error)
            except Exception as error:
                print('Recap failed:', str(error) if isinstance(error, APIError)
                      else type(error).__name__, flush=True)
                if isinstance(error, APIError) and error.code == 403:
                    continue
                message = 'Could not finish the recap. Try again shortly.'
            try:
                job.say(message)
            except APIError as error:
                print(error, flush=True)
