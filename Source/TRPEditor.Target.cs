using UnrealBuildTool;

public class TRPEditorTarget : TargetRules
{
    public TRPEditorTarget(TargetInfo target) : base(target)
    {
        Type = TargetType.Editor;
        DefaultBuildSettings = BuildSettingsVersion.V8;
        IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_9;
        ExtraModuleNames.Add("TRP");
        ExtraModuleNames.Add("TRPCylinder");
    }
}
