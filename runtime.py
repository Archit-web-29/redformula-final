"""Keep I2C, terminal and lightbar delays out of the drive loop."""
import math
import queue
import threading
import time


class GyroStream:
    def __init__(self, imu, cfg):
        self.imu = imu
        self.axis, self.sign = cfg.YAW_AXIS, cfg.YAW_SIGN
        self.quit = threading.Event()
        self.latest = None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self.quit.is_set():
            # Timestamp BEFORE the transfer. A slow I2C call cannot make old
            # data look fresh. Replace a single immutable (time, rate) pair.
            start = time.monotonic()
            try:
                _, rates = self.imu.read()
                value = rates[self.axis] * self.sign
                if math.isfinite(value):
                    self.latest = (start, value)
            except OSError:
                pass
            self.quit.wait(max(.001, start + .005 - time.monotonic()))

    def read(self):
        sample = self.latest
        if sample is None or time.monotonic() - sample[0] > .040:
            return 0., False
        return sample[1], True

    def close(self):
        self.quit.set()
        self.thread.join(.15)
        if not self.thread.is_alive():
            self.imu.bus.close()


class Display:
    """Best-effort telemetry. Drop messages if the terminal falls behind."""
    def __init__(self, pad):
        self.pad = pad
        self.events = queue.Queue(maxsize=8)
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def post(self, message, colour=None):
        try:
            self.events.put_nowait((message, colour))
        except queue.Full:
            pass

    def _run(self):
        while True:
            message, colour = self.events.get()
            if message is None:
                return
            try:
                if colour:
                    self.pad.set_lightbar(*colour)
                print(message, flush=True)
            except OSError:
                pass

    def close(self):
        self.post(None)
        self.thread.join(.15)
