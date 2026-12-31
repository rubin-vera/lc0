#!/usr/bin/env python3
"""Build independent L4 test binaries without changing the caller's checkout."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

from collision_probe import instrument

COMMITS = {
    0: "ee70687b9e3182b38944523d75a2e156df55b498",  # baseline
    1: "cec31564045a2f03596d26076eeb9fb661049b9e",  # collision/p01-local-visits
    2: "4725b57382f94566969690fd1d04918af2441314",  # collision/p02-weighted-visits
    3: "07ce810195c526670d6b192d92cb44645a307513",  # collision/p03-exclude-busy
    4: "46cc0c326108ad949b40d3526e07b803a25fb1be",  # collision/p04-virtual-q
    5: "553c0f8d84f3dc8c531ec1320159c4158ebcab93",  # collision/p05-adaptive-budget
    6: "7d5003cc07bb7795f75c45392783276d9dedafa9",  # collision/p06-adaptive-ooo
    7: "8edca324557413ebf613d91cac4e8b19d67fb79d",  # collision/p07-availability
    8: "f5a46ab3dfb92de116f15e250946c99b847dff66",  # collision/p08-waterfill
    9: "cdde876f001d0fb6f3642166908300215f143be7",  # collision/p09-capacity
    10: "629e93b6546d2c323f279fbd60b26f3d07845955",  # collision/p10-propagate
}
ROOT = Path(__file__).resolve().parents[2]
CLASSIC = Path('src/search/classic')


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True)


def source_for(i, probe):
    rev = COMMITS[i]
    if i and git('rev-parse', rev+'^').strip() != COMMITS[0]:
        raise RuntimeError('Wrong parent for '+rev)
    files = {}
    for name in ['params.h', 'params.cc', 'search.cc']:
        path = CLASSIC / name
        s = git('show', rev+':'+path.as_posix())
        if name == 'search.cc' and probe:
            s = instrument(s)
        files[path] = s
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=6)
    parser.add_argument('--out', type=Path, default=Path('collision-bins'))
    parser.add_argument('--mode', choices=['clean','probe','both'], default='clean')
    parser.add_argument('--arch', default='89')
    parser.add_argument('--check', action='store_true',
                        help='verify git objects and generate all selected sources only')
    parser.add_argument('patches', type=int, nargs='*', help='0 = baseline, default all')
    args = parser.parse_args()
    ids = list(dict.fromkeys(args.patches or COMMITS))
    if args.jobs < 1 or not args.arch.isdigit() or any(i not in COMMITS for i in ids):
        parser.error('expected positive jobs, numeric arch and patch IDs 0..10')
    modes = ['clean','probe'] if args.mode == 'both' else [args.mode]
    # Preflight before we start an expensive NVCC build. Build P02 last
    # because it is the only variant that changes the public params header.
    jobs = [(i,mode,source_for(i,mode=='probe'))
            for i in sorted(ids,key=lambda x:x==2) for mode in modes]
    print('Verified', len(jobs), 'source sets', flush=True)
    if args.check:
        return
    out = args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='build-', dir=out) as tmp:
        repo = Path(tmp)/'lc0'
        subprocess.run(['git','clone','--local','--no-checkout','--no-hardlinks',
                        str(ROOT),str(repo)], check=True)
        def run(*args):
            subprocess.run(args,cwd=repo,check=True)
        run('git','checkout','--detach',COMMITS[0])
        run('meson','setup','build/release','--buildtype=release',
            '-Dplain_cuda=true','-Dcudnn=false','-Dcutlass=true',
            '-Dcc_cuda='+args.arch,'-Dcpp_args=-march=native')
        for i, mode, files in jobs:
            tag = f'p{i:02d}-{mode}-{COMMITS[i][:10]}'
            print('Building', tag, flush=True)
            for path, value in files.items():
                dest = repo/path
                if dest.read_text(encoding='utf8') != value:
                    dest.write_text(value,encoding='utf8')
            run('ninja','-C','build/release','-j'+str(args.jobs),'lc0')
            binary = repo/'build/release/lc0'
            help_text = subprocess.run([str(binary),'backendbench','--help'],
                                       cwd=repo, capture_output=True, text=True,
                                       timeout=30)
            if 'cuda-fp16' not in help_text.stdout+help_text.stderr:
                raise RuntimeError('CUDA FP16 missing from '+tag)
            stage = Path(tmp)/tag
            shutil.copy2(binary,stage)
            stage.replace(out/tag)
            print('Ready:', out/tag, flush=True)


if __name__ == '__main__':
    main()
