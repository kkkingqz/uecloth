#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source Automation/ue-env.sh
source Automation/result-directory.sh
case "${1:-}" in
    stock|projection|small|substep|grip|direction|mesh|reversal|weight|schedule|sleeve|fold|placement|relaxed|neighbors|refresh|audit|rest|convergence|tensile|shear|bending|limit|seams) ;;
    *) echo 'run.sh stock|projection|small|substep|grip|direction|mesh|reversal|weight|schedule|sleeve|fold|placement|relaxed|neighbors|refresh|audit|rest|convergence|tensile|shear|bending|limit|seams' >&2; exit 2;;
esac
label="Chaos_Strip240mm_Band300mm_$1"
if [[ $1 == sleeve ]]; then label=Chaos_Teagan34_AnnyA_Elbow55; fi
if [[ $1 == fold || $1 == placement || $1 == relaxed || $1 == neighbors || $1 == refresh ]]; then label="Chaos_Teagan34_AnnyA_Elbow55_$1"; fi
if [[ $1 == audit ]]; then label=Fabric01_0_Chaos_Strip_Cuff_Audit; fi
if [[ $1 == rest ]]; then label=Fabric01_1_PatternRest_Strip_Cuff; fi
if [[ $1 == convergence ]]; then label=Fabric01_2_Convergence_5to15mm_30to120Hz; fi
if [[ $1 == tensile ]]; then label=Fabric01_3_WarpWeft_LoadRelease_1to16mN; fi
if [[ $1 == shear ]]; then label=Fabric01_4_Shear_120mmPanel_Triangulation; fi
if [[ $1 == bending ]]; then label=Fabric01_5_Bending_Folds_Twist_Cylinder; fi
if [[ $1 == limit ]]; then label=Fabric01_6_Nonlinear_StrainLimit; fi
if [[ $1 == seams ]]; then label=Fabric01_7_WeldedSeams_TwoPanels; fi
out=$(trp_result_directory "$PWD/Artifacts/FabricMechanics" "$label")
echo "$out"
cp Experiments/FabricMechanics/README.md "$out/protocol.md"
cp Experiments/FabricMechanics/SubstepContact.md "$out/substep-plan.md"
cp Experiments/FabricMechanics/MeshAndReversal.md "$out/mesh-plan.md"
cp Experiments/FabricMechanics/FirstFold.md "$out/fold-plan.md"
cp Experiments/FabricMechanics/ContactTiming.md "$out/timing-plan.md"
audit_args=()
if [[ $1 == audit || $1 == rest || $1 == convergence || $1 == tensile || $1 == shear || $1 == bending || $1 == limit || $1 == seams ]]; then
    audit_args=(-TRPFabricAudit)
    if [[ $1 == convergence || $1 == tensile || $1 == shear || $1 == bending || $1 == limit || $1 == seams ]]; then
        if [[ $1 == seams ]]; then
            cp Experiments/FabricMechanics/Seams.md "$out/seams-plan.md"
            audit_args+=(-TRPFabricSeam)
        fi
        if [[ $1 == limit || $1 == seams ]]; then
            cp Experiments/FabricMechanics/StrainLimit.md "$out/strain-plan.md"
            audit_args+=(-TRPFabricStrain)
        fi
        if [[ $1 == bending || $1 == limit || $1 == seams ]]; then
            cp Experiments/FabricMechanics/Bending.md "$out/bending-plan.md"
            audit_args+=(-TRPFabricBending)
        fi
        if [[ $1 == shear ]]; then cp Experiments/FabricMechanics/Shear.md "$out/shear-plan.md"; fi
        if [[ $1 == tensile ]]; then cp Experiments/FabricMechanics/Tensile.md "$out/tensile-plan.md"; fi
        audit_args+=(-TRPFabricConvergence -ForceDPCVars=p.ChaosCloth.Solver.DisableTimeDependentNumIterations=1)
        cp Experiments/FabricMechanics/Convergence.md "$out/convergence-plan.md"
    fi
    if [[ $1 == rest ]]; then
        audit_args+=(-TRPFabricRestMetric)
        cp Experiments/FabricMechanics/RestMetric.md "$out/rest-plan.md"
    fi
    cp Experiments/FabricMechanics/SolverAudit.md "$out/audit-plan.md"
    python3 Experiments/FabricMechanics/engine_manifest.py "$out" "$UE_ROOT"
fi
git rev-parse HEAD >"$out/head"
sha256sum Experiments/FabricMechanics/{*.py,run.sh} Source/TRP/{TRP.cpp,Private/FabricMechanics.cpp,Private/FabricSubstep.inl,Private/FabricFold.inl,Private/FabricContactTiming.inl,Private/FabricSolverAudit.inl,Public/Garment/PatternCloth.h} >"$out/sources.sha256"
.venv-anny/bin/python Experiments/FabricMechanics/samples.py "$out" "$1" | tee "$out/analytic.log"
timeout -k 15s 600s "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" \
    -game "-TRPFabricMechanics=$out" "${audit_args[@]}" -nullrhi -nosound -unattended -nosplash -nop4 -NoCrashDialog \
    "-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False" \
    -stdout -FullStdOutLogOutput -NoLogTimes -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    >"$out/editor.log" 2>&1
grep -Fq 'TRP_FABRIC_COMPLETE' "$out/editor.log"
grep -Fq 'LogExit: Exiting.' "$out/editor.log"
if grep -m 1 -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$out/editor.log"; then exit 1; fi
(cd "$out" && shopt -s nullglob && sha256sum ./*.sample ./*.raw ./*.json ./*.stages ./*.npz ./*.fold ./*.fixture ./*.law ./*.predicted ./*.mix ./*.caps ./*.metric ./*.initial ./*.names ./*.ops ./*.contacts ./*.timing ./*.sample.*.csv >data.sha256)
if [[ $1 == audit ]]; then
    .venv-anny/bin/python Experiments/FabricMechanics/solver_audit.py "$out" 2>&1 | tee "$out/validation.log"
    (cd "$out" && sha256sum audit.csv manifest.json >analysis.sha256)
fi
if [[ $1 == rest ]]; then
    .venv-anny/bin/python Experiments/FabricMechanics/rest_metric.py "$out" 2>&1 | tee "$out/validation.log"
    (cd "$out" && sha256sum rest.csv manifest.json >analysis.sha256)
fi
if [[ $1 == convergence ]]; then
    .venv-anny/bin/python Experiments/FabricMechanics/convergence.py "$out" 2>&1 | tee "$out/validation.log"
    (cd "$out" && sha256sum convergence.csv manifest.json ./*.uv.npz ./*.curve.csv >analysis.sha256)
fi
if [[ $1 == tensile ]]; then
    .venv-anny/bin/python Experiments/FabricMechanics/tensile.py "$out" 2>&1 | tee "$out/validation.log"
    (cd "$out" && sha256sum tensile.csv manifest.json ./*.curve.csv >analysis.sha256)
fi
if [[ $1 == shear ]]; then
    .venv-anny/bin/python Experiments/FabricMechanics/shear.py "$out" 2>&1 | tee "$out/validation.log"
    (cd "$out" && sha256sum shear.csv manifest.json ./*.curve.csv ./*.map.npz >analysis.sha256)
fi
if [[ $1 == bending ]]; then
    .venv-anny/bin/python Experiments/FabricMechanics/bending.py "$out" 2>&1 | tee "$out/validation.log"
    (cd "$out" && sha256sum bending.csv manifest.json ./*.curve.csv >analysis.sha256)
fi
if [[ $1 == limit ]]; then
    .venv-anny/bin/python Experiments/FabricMechanics/strain_limit.py "$out" 2>&1 | tee "$out/validation.log"
    .venv-anny/bin/python Experiments/FabricMechanics/limit_replay.py "$out"
    (cd "$out" && sha256sum limit.csv limit-replay.csv manifest.json ./*.curve.csv >analysis.sha256)
fi
if [[ $1 == seams ]]; then
    .venv-anny/bin/python Experiments/FabricMechanics/seams.py "$out" 2>&1 | tee "$out/validation.log"
    (cd "$out" && sha256sum seams.csv ./*.curve.csv >analysis.sha256)
fi
