#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
lab=Experiments/VisualWardrobe
sha256sum Source/TRP/{TRP.cpp,TRP.Build.cs,Private/SecondaryMotion.cpp} \
    "$lab"/SecondaryMotion/*.{py,sh} "$lab"/TissueMotion/{observations.py,check_contacts.py,surface_pairs.cpp} \
    "$lab/BodyVariants/silhouette.cpp" Experiments/GarmentRelease/contacts.cpp \
    "$1"/{B,S,T}/{targets.npz,rig.npz,Reserve.npz,reference/trajectory.npz} \
    "$2"/{B,S,T}/{targets.npz,rig.npz,Reserve.npz,gravity/trajectory.npz} "$3"/{B,S,T}/basis.npz
