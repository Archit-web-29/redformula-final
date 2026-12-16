"""Keep this release's service and motor tester from sharing ESC outputs."""
from contextlib import contextmanager
import fcntl


@contextmanager
def exclusive(path="/run/redformula-drive.lock"):
    with open(path, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Drive busy. Stop f1car and close other motor tests first.")
        yield
