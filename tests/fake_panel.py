"""A fake panel bus for the driver tests: records what is sent, no hardware."""


class FakeBus:
    """Records what the driver sends: ("cmd", byte), ("data", bytes), ("reset",)."""

    def __init__(self, busy_polls=0):
        self.log = []
        self.busy_polls = busy_polls  # BUSY reads high this many times after each command
        self._left = 0
        self.always_busy = False
        self.closed = False

    def reset(self):
        self.log.append(("reset",))

    def command(self, byte):
        self.log.append(("cmd", byte))
        self._left = self.busy_polls

    def data(self, payload):
        self.log.append(("data", bytes(payload)))

    def busy(self):
        if self.always_busy:
            return True
        if self._left:
            self._left -= 1
            return True
        return False

    def close(self):
        self.closed = True

    def commands(self):
        return [e[1] for e in self.log if e[0] == "cmd"]

    def take(self):
        log, self.log = self.log, []
        return log


class Time:
    def __init__(self):
        self.t = 0.0
        self.sleeps = []

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.t += seconds
