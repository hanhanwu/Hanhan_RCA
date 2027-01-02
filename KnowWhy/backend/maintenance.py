"""Exclusive access for local maintenance commands."""

import fcntl
from contextlib import contextmanager

from releases import deploy


@contextmanager
def maintenance_lock(state, env):
    state.mkdir(mode=0o700, exist_ok=True)
    with (state / "operator.lock").open("a") as lock, deploy.lock(env):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
