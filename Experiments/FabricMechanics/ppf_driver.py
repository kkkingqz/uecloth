"""Build a substep logger in a private copy of the pinned Linux Rust driver.

The device code is the release's own CUDA shared library. Only host-side
readback after a successful advance is added. Never modify the upstream tree.
"""
from pathlib import Path
import hashlib
import subprocess
import sys

REV = 'ff9d7bfa39c8eb233cee6dfc94afd383b980325c'
LIB = '96a1fb5ff467391fa8d3a5f516b830c6a1a79701cf582ba347c7dd08d171e42e'


def build(src,dist,dest):
    lib = dist.resolve()/'bin/libppfbe_cuda.so'
    if hashlib.sha256(lib.read_bytes()).hexdigest()!=LIB:
        raise ValueError('Expected Linux x86_64, release 2026-12-16-19-06')
    dest.mkdir()
    with subprocess.Popen(['git','archive',REV],cwd=src,stdout=subprocess.PIPE) as archive:
        subprocess.run(['tar','-xf','-'],cwd=dest,stdin=archive.stdout,check=True)
        if archive.wait():
            raise RuntimeError('git archive')
    crate = dest/'crates/ppf-cts-solver'
    build = crate/'build.rs'
    text = build.read_text()
    begin = text.index('        let out_dir = env::var("OUT_DIR")',text.index('let mut abi_linked = false;'))
    end = text.index('        println!("cargo:rustc-link-search=native={}", dir.display());',begin)
    text = text[:begin]+'''        // TRP uses the hash-verified, precompiled CUDA image from the same tag.
        assert!(matches!(backend, Backend::Cuda));
        let dir = std::path::PathBuf::from(env::var("TRP_PPF_BIN").unwrap());
        let abi_metal = false;
'''+text[end:]
    build.write_text(text.replace('println!("cargo:rustc-link-lib=dylib=simplelog");',''))
    backend = crate/'src/backend.rs'
    text = backend.read_text()
    before = '        let mut gpu_clock = GpuClockProbe::default();'
    after = '            let t_curr = self.state.time;'
    if text.count(before)!=1 or text.count(after)!=1:
        raise ValueError('driver changed')
    text = text.replace(before,before+'''
        let mut trp_log = std::fs::File::create(
            std::path::Path::new(&program_args.output).join("accepted.bin")).unwrap();''')
    text = text.replace(after,after+'''
            {
                use std::io::Write;
                self.fetch_state(&dataset, &param);
                trp_log.write_all(&t_curr.to_le_bytes()).unwrap();
                trp_log.write_all(bytemuck::cast_slice(self.state.curr_vertex.as_slice())).unwrap();
            }''')
    backend.write_text(text)
    import os
    subprocess.run(['cargo','build','--locked','--release','-j','6','-p','ppf-cts-solver',
                    '--features','cuda'],cwd=dest,check=True,
                   env=dict(os.environ,TRP_PPF_BIN=str(lib.parent),PPF_CUDA_ROOT=str(dist.resolve())))


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
