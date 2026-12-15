using UnrealBuildTool;

public class TRPCylinder : ModuleRules
{
    public TRPCylinder(ReadOnlyTargetRules target) : base(target)
    {
        PCHUsage = PCHUsageMode.NoPCHs;
        PrivateDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine", "Chaos", "ChaosCore", "PhysicsCore", "TRP", "ChaosFlesh", "ChaosFleshEngine" });
        PrivateDependencyModuleNames.AddRange(new[] { "ChaosCloth", "ChaosClothAsset", "ChaosClothAssetEngine", "ChaosClothAssetDataflowNodes", "DataflowCore", "ClothingSystemRuntimeCommon" });
    }
}
