"""Windows implementation of the Kiro BYO platform contract.

Windows specifics kept here: creation flags, console control events,
``taskkill`` process-tree cleanup, sharing-violation retries around
``os.replace``, and ``msvcrt`` advisory locks.
"""

from __future__ import annotations

import errno
import os
import signal
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import common
from .contracts import CONTRACT_VERSION, SignalKind, SpawnOptions

# Transient os.replace failures: access denied, sharing violation, lock
# violation. Antivirus/indexers/readers commonly hold a destination handle
# briefly without FILE_SHARE_DELETE. Permanent ACL/read-only errors propagate.
_TRANSIENT_WINERRORS = frozenset({5, 32, 33})
_REPLACE_ATTEMPTS = 5
_REPLACE_BACKOFF_CAP = 0.8

_SIGNAL_NAMES = {
    SignalKind.INTERRUPT: "CTRL_C_EVENT",
    SignalKind.TERMINATE: "CTRL_BREAK_EVENT",
    SignalKind.KILL: "TerminateProcess",
}


class WindowsPlatformAdapter:
    """Stateless adapter for Windows 10/11."""

    contract_version = CONTRACT_VERSION

    @property
    def name(self) -> str:
        return "windows"

    @property
    def is_windows(self) -> bool:
        return True

    def python_module_command(self, module: str, *args: str) -> list[str]:
        return common.python_module_command(module, *args)

    def spawn_options(
        self, *, new_process_group: bool = False, no_window: bool = False
    ) -> SpawnOptions:
        flags = 0
        if new_process_group:
            flags |= int(getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        if no_window:
            flags |= int(getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return SpawnOptions(creationflags=flags)

    def terminate_process(
        self, process: subprocess.Popen[Any], *, group: bool = False
    ) -> None:
        if process.poll() is not None:
            return
        if group and getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0):
            try:
                os.kill(process.pid, signal.CTRL_BREAK_EVENT)
                return
            except OSError:
                # No console or a detached group: fall back to per-process stop.
                pass
        try:
            process.terminate()
        except ProcessLookupError:
            pass

    def kill_process(
        self, process: subprocess.Popen[Any], *, group: bool = False
    ) -> None:
        if process.poll() is not None:
            return
        if group and self._taskkill_tree(process.pid):
            return
        try:
            process.kill()
        except ProcessLookupError:
            pass

    def atomic_replace(self, source: Path, target: Path) -> None:
        for attempt in range(_REPLACE_ATTEMPTS):
            try:
                os.replace(source, target)
                return
            except OSError as exc:
                winerror = getattr(exc, "winerror", None)
                transient = winerror in _TRANSIENT_WINERRORS or (
                    winerror is None and exc.errno in (errno.EACCES, errno.EBUSY)
                )
                if not transient or attempt == _REPLACE_ATTEMPTS - 1:
                    raise
                time.sleep(min(0.025 * (2 ** attempt), _REPLACE_BACKOFF_CAP))

    @contextmanager
    def file_lock(
        self, path: Path, *, timeout: float | None = common.DEFAULT_LOCK_TIMEOUT
    ) -> Iterator[None]:
        import msvcrt

        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a+b") as handle:
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()

            def acquire() -> None:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)

            if timeout is None:
                # msvcrt retries internally for roughly ten seconds; the caller
                # explicitly chose the blocking primitive and accepts that.
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            else:
                common.retry_while_busy(
                    acquire,
                    timeout=timeout,
                    message=f"timed out acquiring file lock: {path.name}",
                )
            try:
                yield
            finally:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    # Closing the handle also releases the region lock.
                    pass

    def user_config_dir(self, app_name: str) -> Path:
        local = os.environ.get("LOCALAPPDATA", "").strip()
        if local:
            return Path(local) / app_name
        xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
        if xdg and Path(xdg).is_absolute():
            return Path(xdg) / app_name
        return Path.home() / ".config" / app_name

    def temp_dir(self) -> Path:
        return common.temp_dir()

    def is_executable(self, path: Path) -> bool:
        # Windows has no execute bit; the legacy adapter only required a file.
        return path.is_file()

    def paths_equal(self, left: Path, right: Path) -> bool:
        return common.paths_equal(left, right)

    def signal_name(self, kind: SignalKind) -> str:
        return _SIGNAL_NAMES[kind]

    @staticmethod
    def _taskkill_tree(pid: int) -> bool:
        """Force-kill one process tree; return False when taskkill failed."""
        command = ["taskkill", "/PID", str(pid), "/T", "/F"]
        try:
            result = subprocess.run(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0
