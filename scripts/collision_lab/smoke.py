#!/usr/bin/env python3
"""Exercise UCI startup, filtered roots and forced replies. No speed claims."""
import argparse
import subprocess
import threading
from pathlib import Path
import re
import tempfile
from build import COMMITS

CASES = [
    ('startpos', 'nodes 8192', None),
    ('startpos', 'nodes 2048 searchmoves d2d4 e2e4', {'d2d4','e2e4'}),
    ('fen 7r/8/8/8/8/5k2/8/7K w - - 0 1', 'nodes 1024', {'h1g1'}),
]


def exercise(binary, args, logs):
    name = binary.name
    engine = None
    with (logs/(name+'.out')).open('w') as out, (logs/(name+'.err')).open('w') as err:
        engine = subprocess.Popen([
            str(binary), '--backend=cuda-fp16', '--weights='+str(args.weights.resolve()),
            '--threads='+str(args.threads), '--minibatch-size='+str(args.batch)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=err)
        def until(prefix):
            while True:
                raw = engine.stdout.readline()
                if not raw:
                    raise RuntimeError(name+' exited waiting for '+prefix)
                line = raw.decode(errors='replace').strip()
                print(line,file=out,flush=True)
                if line.startswith(prefix):
                    return line
        def command(cmd, prefix):
            engine.stdin.write((cmd+'\n').encode())
            engine.stdin.flush()
            return until(prefix)

        timer = threading.Timer(args.timeout, engine.kill)
        timer.start()
        try:
            command('uci','uciok')
            for pos, go, allowed in CASES:
                command('ucinewgame\nisready','readyok')
                line = command('position '+pos+'\ngo '+go,'bestmove ')
                move = line.split()[1]
                if (not re.fullmatch('[a-h][1-8][a-h][1-8][qrbn]?',move)
                        or (allowed and move not in allowed)):
                    raise RuntimeError(f'{name} unexpected move {line} in {pos}')
            engine.stdin.write(b'quit\n')
            engine.communicate()
            if engine.returncode:
                raise RuntimeError(f'{name} exit {engine.returncode}')
        finally:
            timer.cancel()
            if engine.returncode is None:
                engine.kill()
                engine.communicate()
    if '-probe-' in name:
        rows = [line.split()[1:] for line in (logs/(name+'.err')).read_text().splitlines()
                if line.startswith('COLSTAT ')]
        if not rows or any(len(r)!=17 or int(r[14])>int(r[12]) or
                           int(r[15])>int(r[13]) for r in rows):
            raise RuntimeError(name+' invalid collision counters')
    print('PASS',name,flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--weights',type=Path,default=Path('nets/t1-256.pb.gz'))
    parser.add_argument('--out',type=Path,default=Path('collision-bins'))
    parser.add_argument('--batch',type=int,default=96)
    parser.add_argument('--threads',type=int,default=2)
    parser.add_argument('--timeout',type=float,default=60)
    args=parser.parse_args()
    if not args.weights.is_file():
        parser.error('missing '+str(args.weights))
    bins = [args.out.resolve()/f'p{i:02d}-{m}-{rev[:10]}'
            for i,rev in COMMITS.items() for m in ['clean','probe']]
    bins = [b for b in bins if b.is_file()]
    if not bins:
        parser.error('build the binaries first')
    logs=Path(tempfile.mkdtemp(prefix='smoke-',dir=args.out))
    print('Logs:',logs,flush=True)
    for binary in bins:
        exercise(binary,args,logs)


if __name__=='__main__':
    main()
