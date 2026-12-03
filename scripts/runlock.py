"""One verify run at a time. verify_selling.py and verify_purchasing.py change shared test data (and the credit undo/redo test briefly switches
settings off), so a second run at the same time would see false FAILs. The lock is a file created exclusively; it is stale after 15 minutes
or when its process is gone. Use:  with runlock.hold("verify_selling"): ..."""
import contextlib, json, os, sys, time

DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".verify.lock")
STALE_SECONDS = 15 * 60


class Busy(Exception):
    pass


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def acquire(who, path=DEFAULT, stale=STALE_SECONDS):
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w") as f:
                json.dump({"who": who, "pid": os.getpid(), "since": time.time()}, f)
            return
        except FileExistsError:
            try:
                info = json.load(open(path))
            except Exception:
                info = {"who": "unknown", "pid": 0, "since": 0}
            age = time.time() - info.get("since", 0)
            if age > stale or not _alive(info.get("pid", 0)):
                try:
                    os.remove(path)  # stale: older than 15 minutes, or its process is gone
                except FileNotFoundError:
                    pass
                continue
            raise Busy(f"another verify run is active: {info.get('who')} (pid {info.get('pid')}, started {int(age)} s ago). "
                       f"Wait for it to finish; the lock file is {path} (it is ignored after {stale // 60} minutes).")
    raise Busy("could not take the run lock")


def release(path=DEFAULT):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


@contextlib.contextmanager
def hold(who, path=DEFAULT, stale=STALE_SECONDS):
    try:
        acquire(who, path, stale)
    except Busy as e:
        print("REFUSED:", e)
        sys.exit(3)
    try:
        yield
    finally:
        release(path)
