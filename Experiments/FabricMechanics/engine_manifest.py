"""Identify the local solver even if the engine was extracted from a zip."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def describe(root):
    engine = root/'Engine'
    binaries = engine/'Binaries/Linux'
    plugin = engine/'Plugins/ChaosCloth'
    cloth = plugin/'Source/ChaosCloth'
    chaos = engine/'Source/Runtime/Experimental/Chaos'
    paths = [binaries/'UnrealEditor', binaries/'libUnrealEditor-Chaos.so',
             plugin/'Binaries/Linux/libUnrealEditor-ChaosCloth.so',
             Path('Binaries/Linux/libUnrealEditor-TRP.so').resolve(),
             cloth/'Private/ChaosCloth/ChaosClothConstraints.cpp',
             cloth/'Private/ChaosCloth/ChaosClothingSimulationSolver.cpp',
             chaos/'Private/Chaos/XPBDAnisotropicSpringConstraints.cpp',
             chaos/'Private/Chaos/PBDAxialSpringConstraintsBase.cpp',
             chaos/'Private/Chaos/PBDCollisionSpringConstraintsBase.cpp',
             chaos/'Public/Chaos/PBDBendingConstraintsBase.h',
             chaos/'Private/Chaos/PBDBendingConstraintsBase.cpp',
             chaos/'Private/Chaos/PBDBendingConstraints.cpp',
             chaos/'Public/Chaos/SoftsSpring.h', chaos/'Public/Chaos/PBDStiffness.h',
             chaos/'Public/Chaos/XPBDAnisotropicSpringConstraints.h']
    commit = None
    if (root/'.git/HEAD').is_file() or (root/'.git').is_file():
        proc = subprocess.run(['git','-C',str(root),'rev-parse','--verify','HEAD'],
                              capture_output=True,text=True)
        if proc.returncode==0:
            commit = proc.stdout.strip()
    checksums = {}
    for path in paths:
        with path.open('rb') as stream:
            checksums[path.name] = hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(version=json.loads((engine/'Build/Build.version').read_text()),
                build_id=json.loads((binaries/'UnrealEditor.modules').read_text())['BuildId'],
                engine_commit=commit,sha256=checksums)


if __name__=='__main__':
    out, root = map(Path,sys.argv[1:])
    (out/'engine.json').write_text(json.dumps(describe(root),indent=2)+'\n')
