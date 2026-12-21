#pragma once

// Synchronous, opt-in transport for the Linux editor study only.
// Both phases acknowledge the same case, tick, phase and vertex counts.
#if PLATFORM_LINUX
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#endif

namespace TRPRoom::Free
{
struct FFrameStudyBridge
{
    int Handle=-1;
    TArray<FVector3f> Body;
    int32 Adaptive=1000;
    ~FFrameStudyBridge()
    {
#if PLATFORM_LINUX
        if (Handle>=0) ::close(Handle);
#endif
    }
    bool Open()
    {
        const FString Path=FPlatformMisc::GetEnvironmentVariable(TEXT("TRP_FRAME_SOCKET"));
        if (Path.IsEmpty()) return true;
#if PLATFORM_LINUX
        sockaddr_un Addr{};
        Addr.sun_family=AF_UNIX;
        FTCHARToUTF8 Name(*Path);
        if (Name.Length()>=int(sizeof(Addr.sun_path))) return false;
        FMemory::Memcpy(Addr.sun_path,Name.Get(),Name.Length());
        Handle=::socket(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0);
        const timeval Timeout{120,0};
        return Handle>=0 && ::setsockopt(Handle,SOL_SOCKET,SO_RCVTIMEO,&Timeout,sizeof(Timeout))==0 &&
            ::setsockopt(Handle,SOL_SOCKET,SO_SNDTIMEO,&Timeout,sizeof(Timeout))==0 &&
            ::connect(Handle,reinterpret_cast<sockaddr*>(&Addr),sizeof(Addr))==0;
#else
        return false;
#endif
    }
    bool Transfer(void* Buffer,int32 Bytes,bool Send=false)
    {
#if PLATFORM_LINUX
        auto* Ptr=static_cast<uint8*>(Buffer);
        while (Bytes)
        {
            const auto N=Send?::send(Handle,Ptr,Bytes,MSG_NOSIGNAL) : ::recv(Handle,Ptr,Bytes,0);
            if (N<0 && errno==EINTR) continue;
            if (N<=0) return false;
            Bytes-=N;
            Ptr+=N;
        }
        return true;
#else
        return false;
#endif
    }
    bool Exchange(int32 Index,int32 Step,bool After,TArray<FVector3f>& X,TArray<FVector3f>& G)
    {
        static_assert(sizeof(FVector3f)==12);
        int32 Tag[]={0x39505254,Index,Step,int32(After),X.Num(),G.Num()};
        int32 Ack[UE_ARRAY_COUNT(Tag)]{};
        const int32 Size=G.Num()*sizeof(FVector3f);
        if (!Transfer(Tag,sizeof(Tag),true) || (After && !Transfer(G.GetData(),Size,true)) ||
            !Transfer(Ack,sizeof(Ack)) || FMemory::Memcmp(Tag,Ack,sizeof(Tag))) return false;
        if (!After)
        {
            // X holds the collision envelope during the solve. Restore visible skin before submission.
            int32 Layer=0;
            if (!Transfer(&Adaptive,4) || Adaptive<0 || Adaptive>1000 ||
                !Transfer(&Layer,4) || (Layer!=0 && Layer!=1) ||
                !Transfer(X.GetData(),X.Num()*sizeof(FVector3f))) return false;
            Body.Reset();
            if (Layer)
            {
                Body.SetNumUninitialized(X.Num());
                if (!Transfer(Body.GetData(),Body.Num()*sizeof(FVector3f))) return false;
            }
        }
        else if (!Body.IsEmpty()) Swap(X,Body);
        return Transfer(G.GetData(),Size);
    }
};
}
