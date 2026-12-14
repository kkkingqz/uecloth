# Source this file from bash before starting UnrealEditor or AutomationTool.
export UE_ROOT=${UE_ROOT:-$HOME/UE5/UnrealEngine-5.9.0}
for lib in "$UE_ROOT"/Engine/Source/ThirdParty/Intel/{Embree,TBB}/Deploy/*/Unix/x86_64-unknown-linux-gnu/lib; do
    if [[ -d "$lib" ]]; then
        export LD_LIBRARY_PATH="$lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    fi
done
