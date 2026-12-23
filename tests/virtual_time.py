"""Event loop with virtual time so timing tests run instantly and deterministically."""

import asyncio


class VirtualLoop(asyncio.SelectorEventLoop):
    """A selector loop whose clock jumps to the next scheduled callback.

    ``asyncio.sleep``, ``call_later`` and timeouts use ``loop.time()``, so
    they all advance virtually and never wait in real time.
    """

    def __init__(self) -> None:
        super().__init__()
        self._virtual_time = 0.0
        real_select = self._selector.select

        def select(timeout=None):
            if timeout:
                self._virtual_time += timeout
            return real_select(0 if timeout is not None else None)

        self._selector.select = select

    def time(self) -> float:
        return self._virtual_time
