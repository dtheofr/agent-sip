"""Run unittest like `python -m unittest`, but fail on any ResourceWarning.

`make test` goes through here so that an unclosed socket or file breaks the build.
Warnings emitted from `__del__` never raise: with the "default" filter that unittest
installs they are only printed, and with "error" they go to `sys.unraisablehook`.
Both paths are recorded. After the run the test modules are unloaded and a last
`gc.collect()` runs, so a server kept on a class attribute (`setUpClass`) is caught too.

Usage: PYTHONPATH=src python tests/run.py discover -s tests -v
"""

import gc
import os
import sys
import unittest
import warnings

leaks: list[str] = []

_showwarning = warnings.showwarning
_unraisablehook = sys.unraisablehook


def _record_warning(message, category, filename, lineno, file=None, line=None):
    if issubclass(category, ResourceWarning):
        leaks.append(f"{filename}:{lineno}: {message}")
    _showwarning(message, category, filename, lineno, file, line)


def _record_unraisable(unraisable):
    if isinstance(unraisable.exc_value, ResourceWarning):
        leaks.append(str(unraisable.exc_value))
    _unraisablehook(unraisable)


def _dir_of(module) -> str:
    path = getattr(module, "__file__", None)
    return os.path.dirname(os.path.abspath(path)) if path else ""


def main() -> int:
    warnings.showwarning = _record_warning
    sys.unraisablehook = _record_unraisable
    prog = unittest.main(module=None, exit=False)
    ok = prog.result.wasSuccessful()
    del prog
    here = os.path.dirname(os.path.abspath(__file__))
    loaded = [n for n, m in sys.modules.items() if _dir_of(m) == here and n != "__main__"]
    for name in loaded:
        del sys.modules[name]
    with warnings.catch_warnings():
        warnings.simplefilter("always", ResourceWarning)
        gc.collect()
    if leaks:
        print(f"\nFAILED: {len(leaks)} ResourceWarning(s), close what you open:", file=sys.stderr)
        for leak in leaks:
            print(f"  {leak}", file=sys.stderr)
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
