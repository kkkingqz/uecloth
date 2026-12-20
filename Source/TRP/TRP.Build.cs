using UnrealBuildTool;

public class TRP : ModuleRules
{
    public TRP(ReadOnlyTargetRules target) : base(target)
    {
        if (Target.bBuildEditor) PrivateDependencyModuleNames.AddRange(new[] { "Eigen", "MeshDescription", "StaticMeshDescription", "SkeletalMeshDescription", "SkeletalMeshUtilitiesCommon", "AnimationCore", "AnimGraphRuntime", "Json" });
        PrivateDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine", "Chaos", "ChaosCore", "RHI", "ChaosCloth", "PhysicsCore", "ProceduralMeshComponent", "InputCore", "Slate", "SlateCore" });
    }
}
