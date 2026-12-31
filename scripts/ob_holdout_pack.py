"""Portable evidence: byte-preserving synthetic cells and API returns. No request headers."""
import argparse, gzip, io, json, tarfile
from pathlib import Path
from ob_holdout import ROOT, freeze

archive=ROOT/'analysis/holdout-evidence.tar.gz'
base=ROOT/'runs/p2/holdout'

def package():
    freeze()
    with archive.with_suffix('.tmp').open('xb') as raw, gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0) as gz, tarfile.open(fileobj=gz,mode='w|') as t:
        for kind,suffix in [('cells','json'),('raw','jsonl')]:
            paths=sorted((base/kind).glob('*.'+suffix))
            if len(paths)!=432: raise RuntimeError(f'incomplete {kind}')
            for p in paths:
                if p.is_symlink():raise ValueError('unexpected symlink')
                blob=p.read_bytes()
                if kind=='raw':
                    for line in blob.splitlines():
                        row=json.loads(line)
                        if set(row)-{'step','messages','n','ok','status','content','finish','model','usage','seconds'}:raise ValueError('unrecognized field')
                        if not row['ok']:raise ValueError('unexpected provider failure')
                if any(word in blob.lower() for word in [b'authorization',b'bearer ',b'/home/',b'/mnt/',b'api_key']):raise ValueError('unexpected material')
                info=tarfile.TarInfo(kind+'/'+p.name)
                info.size=len(blob)
                t.addfile(info,io.BytesIO(blob))
    archive.with_suffix('.tmp').replace(archive)

if __name__=='__main__':package()
