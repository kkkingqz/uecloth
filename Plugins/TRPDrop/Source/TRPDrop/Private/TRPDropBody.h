#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "TRPDropBody.generated.h"

UCLASS()
class ATRPDropBody final : public AActor
{
    GENERATED_BODY()

public:
    ATRPDropBody();
    virtual void NotifyHit(UPrimitiveComponent* MyComp, AActor* Other, UPrimitiveComponent* OtherComp,
        bool bSelfMoved, FVector Location, FVector Normal, FVector Impulse, const FHitResult& Hit) override;

    UPROPERTY()
    TObjectPtr<class UBoxComponent> Body;

    TWeakObjectPtr<AActor> Floor;
    bool bHitFloor = false;
};
