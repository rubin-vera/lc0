#!/usr/bin/env python3
"""Compile the actual allocator from each solver branch and check it in isolation."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from build import git, COMMITS

with TemporaryDirectory() as tmp:
    path = Path(tmp)
    for i in (8,9):
        src = git('show', COMMITS[i]+':src/search/classic/search.cc')
        a = src.index('struct WaveEdge {')
        b = src.index('\n}', src.index('bool AllocateWave(', a)) + 2
        (path/'wave.inc').write_text(src[a:b]+'\n')
        test = Path(__file__).resolve().with_name('wave_test.cc')
        subprocess.run(['c++','-std=c++20','-O2','-I',tmp,str(test),'-o','test'],cwd=path,check=True)
        print('P%02d' % i, flush=True)
        subprocess.run([str(path/'test')],cwd=path,check=True)
