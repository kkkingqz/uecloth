"""Один UnrealEditor на проект: общая блокировка для всех шагов UE генератора."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path


@contextmanager
def unreal():
    """Ждать, пока другой запуск генератора не закончит свой шаг UE, и занять проект."""
    path = Path(os.getenv('TRP_UE_LOCK', 'Saved/TRP_CharacterGenerator_UE.lock'))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('Жду, пока другой запуск освободит UnrealEditor', flush=True)
            fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)
