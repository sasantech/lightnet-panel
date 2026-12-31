"""Measure the fixed release download without exposing response headers."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


def measure(headers, target):
    size = target.stat().st_size
    last = re.split(rb'(?m)^HTTP/', headers.read_bytes())[-1]
    length = re.search(rb'(?im)^content-length:[ \t]*(\d+)', last)
    total = int(length[1]) if length and re.match(rb'\S+ 200\b', last) else 0
    return size, total


def download(command):
    target = Path(command[-1])
    with tempfile.NamedTemporaryFile() as headers:
        with subprocess.Popen(['curl', '-sS', '-D', headers.name, *command]) as process:
            previous, stamp = 0, time.monotonic()
            while True:
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
                size, total = measure(Path(headers.name), target)
                now = time.monotonic()
                speed = int(max(0, size-previous)/max(.001, now-stamp))
                with open(os.environ['LIGHTNET_PROGRESS'], 'a') as events:
                    print('bytes', size, total, speed, file=events)
                previous, stamp = size, now
                if process.returncode is not None:
                    return process.returncode


if __name__ == '__main__':
    sys.exit(download(sys.argv[1:]))
