"""Stable cross-platform contract for Kiro BYO's lightweight core.

The core depends only on :class:`PlatformAdapter`. Concrete implementations
live in :mod:`kiro_byo.platform.windows` and :mod:`kiro_byo.platform.posix` and
are selected lazily by :func:`kiro_byo.platform.current_platform`.

Design rules:

* Only the Python standard library is used; no extra runtime dependency.
* Every command is an argv list. Implementations never use ``shell=True``.
* Adapters are stateless, so selecting one has no process-global side effect.
* Callers must not branch on ``sys.platform``/``os.name`` once a behaviour is
  covered here. Unknown platform-specific needs are added to this contract
  rather than reintroduced at call sites.
"""

from __future__ import annotations

import subprocess
from contextlib import AbstractContextManager
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

CONTRACT_VERSION = 1


class SignalKind(str, Enum):
    """Portable signal intent, independent of the host's numeric signals."""

    INTERRUPT = "interrupt"
    TERMINATE = "terminate"
    KILL = "kill"


@dataclass(frozen=True, slots=True)
class SpawnOptions:
    """Platform-specific ``subprocess.Popen`` keyword arguments.

    ``creationflags`` is meaningful on Windows; ``start_new_session`` is the
    POSIX process-group equivalent. ``popen_kwargs`` omits falsy values so a
    caller can splat the result into ``Popen``/``run`` without platform checks.
    """

    creationflags: int = 0
    start_new_session: bool = False

    def popen_kwargs(self) -> dict[str, Any]:
        """Return only the keyword arguments that are actually enabled."""
        kwargs: dict[str, Any] = {}
        if self.creationflags:
            kwargs["creationflags"] = self.creationflags
        if self.start_new_session:
            kwargs["start_new_session"] = True
        return kwargs


@runtime_checkable
class PlatformAdapter(Protocol):
    """Minimum platform surface required by the thin ACP core.

    Implementations may be used through structural typing. A change to this
    protocol requires bumping :data:`CONTRACT_VERSION`.
    """

    @property
    def contract_version(self) -> int:
        """Version of the contract this adapter implements."""

    @property
    def name(self) -> str:
        """Short platform name, for diagnostics only (never for branching)."""

    @property
    def is_windows(self) -> bool:
        """True on Windows. Prefer specific methods over this flag."""

    def python_module_command(self, module: str, *args: str) -> list[str]:
        """Build ``sys.executable -I -u -m module *args`` as an argv list."""

    def spawn_options(
        self, *, new_process_group: bool = False, no_window: bool = False
    ) -> SpawnOptions:
        """Return creation options for a child process.

        ``new_process_group`` makes the child a separately terminable group.
        ``no_window`` suppresses a console window on Windows and is ignored
        elsewhere; it is only safe when stdio is captured or redirected.
        """

    def terminate_process(
        self, process: subprocess.Popen[Any], *, group: bool = False
    ) -> None:
        """Ask a child to stop, using its process group when requested.

        Best effort: an already-exited process is ignored. On Windows a group
        request uses ``CTRL_BREAK_EVENT`` when the child was spawned with
        ``spawn_options(new_process_group=True)``, otherwise ``terminate()``.
        """

    def kill_process(
        self, process: subprocess.Popen[Any], *, group: bool = False
    ) -> None:
        """Force a child to stop, including its tree when ``group`` is set."""

    def atomic_replace(self, source: Path, target: Path) -> None:
        """Atomically replace ``target`` with ``source`` on one filesystem.

        Windows retries only transient sharing/access violations. Permanent
        permission or cross-device errors propagate; there is no non-atomic
        fallback.
        """

    def file_lock(
        self, path: Path, *, timeout: float | None = 15.0
    ) -> AbstractContextManager[None]:
        """Hold a cross-process advisory lock on ``path``.

        The lock file is created when absent and is never deleted by the
        adapter, so two processes cannot lock different inodes. ``timeout=None``
        requests the OS blocking primitive; a finite timeout raises
        :class:`TimeoutError` instead of waiting forever.
        """

    def user_config_dir(self, app_name: str) -> Path:
        """Return the per-user configuration directory for ``app_name``.

        ``app_name`` is used verbatim; the platform only chooses the base
        directory (``LOCALAPPDATA``/XDG/``~/.config``).
        """

    def temp_dir(self) -> Path:
        """Return the operating system's temporary directory."""

    def is_executable(self, path: Path) -> bool:
        """Return whether ``path`` is a regular file usable as an executable.

        Windows has no executable bit, so it checks the regular file only.
        POSIX additionally requires the execute permission bit.
        """

    def paths_equal(self, left: Path, right: Path) -> bool:
        """Compare resolved paths using platform case-folding rules."""

    def signal_name(self, kind: SignalKind) -> str:
        """Return a diagnostic name for a portable signal intent."""
