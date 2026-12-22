"""Общая блокировка UnrealEditor между запусками генератора."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import ue_lock

HOLD = """
import sys, time
sys.path.insert(0, sys.argv[1])
import ue_lock
with ue_lock.unreal():
    print('held', flush=True)
    time.sleep(1.5)
"""


class UnrealLockTests(unittest.TestCase):
    def test_second_run_waits(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, TRP_UE_LOCK=str(Path(tmp) / 'ue.lock'))
            other = subprocess.Popen([sys.executable, '-c', HOLD, str(Path(__file__).parent)],
                                     env=env, stdout=subprocess.PIPE, text=True)
            self.assertEqual(other.stdout.readline().strip(), 'held')
            start = time.monotonic()
            with mock.patch.dict(os.environ, TRP_UE_LOCK=env['TRP_UE_LOCK']), ue_lock.unreal():
                waited = time.monotonic() - start
            other.wait()
            self.assertGreater(waited, .8)


if __name__ == '__main__':
    unittest.main()
