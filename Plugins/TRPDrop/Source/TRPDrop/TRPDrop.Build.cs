using UnrealBuildTool;

public class TRPDrop : ModuleRules
{
    public TRPDrop(ReadOnlyTargetRules target) : base(target)
    {
        PCHUsage = PCHUsageMode.NoPCHs;
        PrivateDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine", "Json", "PhysicsCore" });
    }
}
