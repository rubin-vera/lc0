#!/usr/bin/env python3
"""LC0 P01..P10 screening gauntlet. Run from the VM's original ~/lc0."""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import tempfile
import time
from zipfile import ZipFile

from build import COMMITS

ROOT = Path.cwd()
FC = "3d2abf715aaa6420eb5a6810610390be1e9f8743"
BOOK = "221d01bda37e5378544665be046ba9bfe78ff30a"
BOOKNAME = "UHO_Lichess_4852_v1.epd"
CACHE = ROOT / "benchmarks" / "elo-tools"
NET = ROOT / "nets" / "t1-256.pb.gz"
BIN = {i: ROOT/"collision-bins"/f"p{i:02d}-clean-{sha[:10]}"
       for i, sha in COMMITS.items()}
BASE = "P00"


def atomic(path, data):
    temp = path.with_suffix(path.suffix+".tmp")
    with temp.open("w") as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def filehash(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def prepare():
    CACHE.mkdir(exist_ok=True, parents=True)
    fc = CACHE/("fastchess-"+FC[:12])
    if not fc.is_file():
        print("Building Fastchess", FC, flush=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            src = Path(tmp)
            def run(*cmd):
                subprocess.run(cmd, cwd=src, check=True)
            run("git","init","-q")
            run("git","fetch","--depth=1","https://github.com/Disservin/fastchess.git", FC)
            run("git","checkout","-q","--detach",FC)
            with (CACHE/"compile.log").open("w") as log:
                rc = subprocess.call(["make","-j4"],cwd=src,stdout=log,stderr=subprocess.STDOUT)
            if rc:
                raise RuntimeError((CACHE/"compile.log").read_text()[-2400:])
            (src/"fastchess").replace(fc)
    book = CACHE/(BOOK[:12]+"-"+BOOKNAME)
    if not book.is_file():
        print("Getting",BOOKNAME,flush=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            archive = Path(tmp)/"book.zip"
            url = f"https://raw.githubusercontent.com/official-stockfish/books/{BOOK}/{BOOKNAME}.zip"
            subprocess.run(["curl","-fL","--retry","3","-o",str(archive),url],check=True)
            with ZipFile(archive) as z:
                entry, = [n for n in z.namelist() if Path(n).name==BOOKNAME]
                with z.open(entry) as f, (Path(tmp)/"book").open("wb") as out:
                    shutil.copyfileobj(f,out)
            (Path(tmp)/"book").replace(book)
    return fc,book


def openings(book, seed, count, offset):
    # Sample uniformly across the file without loading all positions into RAM.
    with book.open("rb") as f:
        n = sum(1 for line in f if line.strip() and not line.startswith(b"#"))
        if count+offset > n:
            raise ValueError("book is too short")
        # Fixed permutation prefix for separate holdout runs.
        indices = random.Random(seed).sample(range(n), min(n, max(100000,offset+count)))
        ordered = indices[offset:offset+count]
        needed = set(ordered)
        f.seek(0)
        found = {}
        for i,line in enumerate(x for x in f if x.strip() and not x.startswith(b"#")):
            if i not in needed:
                continue
            fields = line.decode("utf8").split()
            if len(fields)<4 or fields[1] not in ("w","b") or fields[0].count("/")!=7:
                raise ValueError("invalid opening at row "+str(i+1))
            found[i] = " ".join(fields[:4])
            if len(found)==count:
                break
        return [found[i] for i in ordered]


def poskey(fen):
    # Fastchess can canonicalize an uncapturable en-passant square.
    return tuple(fen.split()[:3])


def validate(path, name, positions):
    scores = {"1-0":2, "0-1":0, "1/2-1/2":1}
    games = []
    text = path.read_text(encoding="utf8",errors="replace")
    for chunk in re.split(r"(?m)(?=^\[Event )",text):
        if not chunk.strip():
            continue
        headers = dict(re.findall(r'(?m)^\[(\w+)\s+"(.*)"\]\s*$',chunk))
        w,b = headers["White"],headers["Black"]
        result = headers["Result"]
        term = headers.get("Termination","")
        if {w,b}!={name,BASE} or result not in scores or not chunk.strip().endswith(result):
            raise ValueError("unexpected players or unfinished PGN in "+str(path))
        if re.search(r"time forfeit|on time|time out|timeout|stall|disconnect|crash|illegal|abandon|unterminated|rules infraction",term,re.I):
            raise RuntimeError(f"{term} in {path}. Investigate before resuming.")
        games.append((w,headers["FEN"],scores[result] if w==name else 2-scores[result]))
    if len(games)!=len(positions)*2:
        raise ValueError(f"{path}: {len(games)} games for {len(positions)} positions")
    pairs = []
    for index,pos in enumerate(positions):
        x,y = games[index*2:index*2+2]
        if x[0]==y[0] or x[1]!=y[1] or poskey(x[1])!=poskey(pos):
            raise ValueError(f"pair mismatch at {path} opening {index+1}")
        pairs.append([x[2],y[2]])
    return pairs


def elo(score):
    if score<=0: return -math.inf
    if score>=1: return math.inf
    return 400*math.log10(score/(1-score))


def stats(pairs):
    # Integer half-points, from the candidate perspective. The two games
    # from an opening are one observation, never independent trials.
    hist = Counter(sum(pair) for pair in pairs)
    wdl = Counter(v for pair in pairs for v in pair)
    n = len(pairs)
    p = sum(map(sum,pairs))/(4*n)
    margin = "pending"
    if n>=10 and len(hist)>1:
        se = math.sqrt(sum((sum(x)/4-p)**2 for x in pairs)/(n*(n-1)))
        margin = f"[{elo(p-1.96*se):+.1f},{elo(p+1.96*se):+.1f}]"
    return (f"{2*n:5} {wdl[2]:4}/{wdl[1]:4}/{wdl[0]:4}  {100*p:5.1f}% "
            f"{elo(p):+7.1f}  {margin:>17}  "+",".join(str(hist[j]) for j in range(5)))


def results(out, cfg, show=True):
    data = {i:[] for i in cfg["patches"]}
    done = set()
    for p in sorted(out.glob("block-*/done.json")):
        d = json.loads(p.read_text())
        key = (d["start"],d["id"])
        if key in done or d["id"] not in data:
            raise ValueError("unexpected block "+str(p))
        done.add(key)
        data[d["id"]].extend(d["scores"])
    if show:
        print("Patch Games   W / D / L       Score    Elo    Approx 95% CI    Ptnml(0-2)")
        for i,r in data.items():
            if r:
                print(f"P{i:02d}  {stats(r)}")
        total = sum(len(r) for r in data.values())
        print(f"{2*total}/{2*len(data)*cfg['pairs']} validated games",flush=True)
    return data,done


def match(fc, folder, i, positions, args, reverse):
    name=f"P{i:02d}"
    folder.mkdir(exist_ok=True)
    run=Path(tempfile.mkdtemp(prefix="try-",dir=folder))
    (run/"openings.epd").write_text("".join(pos+" 0 1\n" for pos in positions))
    engines=[("-engine","name="+name,"cmd="+str(BIN[i])),
             ("-engine","name="+BASE,"cmd="+str(BIN[0]))]
    if reverse: engines.reverse()
    cmd=[str(fc),*engines[0],*engines[1],
         "-each","proto=uci","tc="+args.tc,
         "option.Backend=cuda-fp16","option.WeightsFile="+str(NET),
         "option.Threads="+str(args.threads),"option.MinibatchSize="+str(args.batch),
         "option.MaxConcurrentSearchers=1","option.MoveOverheadMs=100",
         "-rounds",str(len(positions)),"-games","2","-concurrency","1",
         "-openings","file=openings.epd","format=epd","order=sequential",
         "-startup-ms","60000","-ucinewgame-ms","60000",
         "-resign","movecount=4","score=900","twosided=true",
         "-pgnout","file=games.pgn","nodes=true","append=false"]
    atomic(run/"command.json",cmd)
    logfile=run/"match.log"
    with logfile.open("w") as log:
        rc=subprocess.call(cmd,cwd=run,stdout=log,stderr=subprocess.STDOUT)
    output=logfile.read_text(errors="replace")
    if rc or re.search(r"(?im)^.*(?:loses on time|lost on time|time forfeit|illegal move|engine crash|disconnect|stalls connection|on time\))",output):
        raise RuntimeError(f"Fastchess error in {run}\n"+output[-1600:])
    scores=validate(run/"games.pgn",name,positions)
    return scores,run.name


def run(args,out):
    import fcntl
    out.mkdir(parents=True,exist_ok=True)
    lock=(ROOT/"benchmarks"/"collision-elo.lock").open("a+")
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("A collision match is already running")
    if not NET.is_file(): raise SystemExit("Missing "+str(NET))
    for i in [0]+args.patches:
        if not os.access(BIN[i],os.X_OK): raise SystemExit("Missing "+str(BIN[i]))
    fc,book=prepare()
    cfg=dict(version=1,patches=args.patches,tc=args.tc,threads=args.threads,
             batch=args.batch,block=args.block,pairs=args.pairs,seed=args.seed,
             offset=args.offset,fc=filehash(fc),net=filehash(NET),book=filehash(book),
             binaries={str(i):filehash(BIN[i]) for i in [0]+args.patches})
    conf=out/"config.json"
    if conf.exists():
        prior=json.loads(conf.read_text())
        if cfg!={k:v for k,v in prior.items() if k!="positions"}:
            raise SystemExit("Test settings or binaries changed. Use a new --name.")
        cfg=prior
    else:
        cfg["positions"]=openings(book,args.seed,args.pairs,args.offset)
        atomic(conf,cfg)
    print(f"{args.tc} | {args.threads}T | batch {args.batch} | FP16 | T1-256 | {out}",flush=True)
    data,done=results(out,cfg)
    start=time.monotonic()
    fresh=0
    for base in range(0,args.pairs,args.block):
        order=list(args.patches)
        random.Random(args.seed+base).shuffle(order)
        positions=cfg["positions"][base:base+args.block]
        for i in order:
            if (base,i) in done: continue
            folder=out/f"block-{base:05d}-p{i:02d}"
            print(f"Starting P{i:02d} vs P00, pairs {base+1}-{base+len(positions)}",flush=True)
            scores,trial=match(fc,folder,i,positions,args,(base//args.block+i)%2)
            atomic(folder/"done.json",dict(id=i,start=base,scores=scores,trial=trial))
            data[i].extend(scores)
            fresh+=len(scores)
            remain=args.pairs*len(order)-sum(len(x) for x in data.values())
            mins=(time.monotonic()-start)*remain/(60*fresh)
            print(f"P{i:02d}  {stats(data[i])} | ETA {mins:.1f} min",flush=True)
        results(out,cfg)
    print("Screen complete.",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["run","status","check"])
    p.add_argument("--name",default="screen01")
    p.add_argument("--patches",nargs="+",type=int,default=list(range(1,11)))
    p.add_argument("--pairs",type=int,default=50)
    p.add_argument("--block",type=int,default=5)
    p.add_argument("--seed",type=int,default=314159)
    p.add_argument("--offset",type=int,default=0)
    p.add_argument("--threads",type=int,default=2)
    p.add_argument("--batch",type=int,default=96)
    p.add_argument("--tc",default="3+0.03")
    args=p.parse_args()
    if (not re.fullmatch(r"[A-Za-z0-9_-]+",args.name)
        or len(set(args.patches))!=len(args.patches)
        or any(i not in range(1,11) for i in args.patches)
        or not (1<=args.pairs and 0<=args.offset and args.offset+args.pairs<=100000)
        or args.block<1 or not 1<=args.threads<=128 or not 1<=args.batch<=1024):
        p.error("invalid name, patch, pair range, block or engine settings")
    out=ROOT/"benchmarks"/"elo"/args.name
    if args.action=="status":
        if not (out/"config.json").exists():
            raise SystemExit("No results yet. Check setup log.")
        results(out,json.loads((out/"config.json").read_text()))
    elif args.action=="check":
        for file in [NET,BIN[0]]+[BIN[i] for i in args.patches]:
            if not file.is_file(): raise SystemExit("Missing "+str(file))
        print("All binaries and weights present.")
    else:
        run(args,out)


if __name__=="__main__":
    main()
