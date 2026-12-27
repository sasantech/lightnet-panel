#!/usr/bin/python3 -I
"""Keep legacy instances on their original engine until individually restarted."""
import os
from pathlib import Path

config = Path(os.environ['CREDENTIALS_DIRECTORY']) / 'backpack.toml'
with config.open() as stream:
    stream.readline()
    marker = stream.readline().strip()
binary = '/opt/lightnet/bin/backpack'
if marker == '# Lightnet Backpack 2.1.0':
    binary += '-2.1.0'
os.execv(binary, [binary, '-c', str(config)])
