"""Make a reversible, binary-only patch for the original V12 Linux release."""
from pathlib import Path
import base64
import hashlib
import subprocess
import sys

BASE = "16c9c23"
BASE_MANIFEST = "6da0f2c16c85caddae1a2adcf412de9d6e81547a34cc02309c1db98b3a3dad48"
EXE = Path("TRP/Binaries/Linux/TRP")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main(base, binary, revision, dest):
    if len(revision) not in range(7, 41) or any(c not in '0123456789abcdef' for c in revision):
        raise ValueError("Use a hexadecimal Git revision")
    orig = [base / part for part in (EXE, 'build-info.txt', 'SHA256SUMS')]
    old = [sha(p) for p in orig]
    if old[2] != BASE_MANIFEST or not orig[1].read_text().splitlines()[0].endswith('_'+BASE):
        raise ValueError("Use the unpacked V12 16c9c23 release")
    manifest = orig[2].read_text()
    for path, value in zip(orig[:2], old[:2]):
        if f'{value}  ./{path.relative_to(base)}\n' not in manifest:
            raise ValueError(f"Release input changed: {path}")
    new = [sha(binary)]
    if new[0] == old[0]:
        raise ValueError("The game binary has not changed")
    ident = f"TRP_V12_Linux_x86_64_{BASE}_patch_{revision}"
    info = ident+'\n'+orig[1].read_text().split('\n', 1)[1]
    new.append(hashlib.sha256(info.encode()).hexdigest())
    for src, dst in zip(old[:2], new):
        manifest = manifest.replace(src+'  ', dst+'  ')
    new.append(hashlib.sha256(manifest.encode()).hexdigest())
    template = Path(__file__).with_name('patch-template.sh').read_text()
    for key, value in dict(BASE=BASE, NEW=revision, BUILD_ID=ident,
                           OLD_HASHES=' '.join(old), NEW_HASHES=' '.join(new)).items():
        template = template.replace('@'+key+'@', value)
    script = dest / f'TRP_V12_patch_{revision}.sh'
    delta = dest / f'{revision}.delta.zst'
    subprocess.run(['zstd','-q','-8','--long=29','--patch-from='+str(orig[0]),
                    str(binary),'-o',str(delta)],check=True)
    with script.open('xb') as fp, delta.open('rb') as data:
        fp.write(template.encode())
        base64.encode(data,fp)
    script.chmod(0o755)
    checksum = sha(script)+'  '+script.name+'\n'
    script.with_suffix('.sh.sha256').write_text(checksum)
    print(checksum, end='')
    print("binary",new[0],"patch bytes",script.stat().st_size)


if __name__ == '__main__':
    _, root, executable, rev, output = sys.argv
    main(Path(root), Path(executable), rev, Path(output))
