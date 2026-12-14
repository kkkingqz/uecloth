#include "triangle-pairs.h"

// Input: the original body connectivity, then one 60 Hz whole-skin trace.
int main(int argc,char** argv) {
    if(argc!=2) return 1;
    FILE* file=fopen("whole.bin","rb");
    int n,m;
    if(!file || fread(&n,4,1,file)!=1 || fread(&m,4,1,file)!=1 || n!=13348 || m!=26692 || fseek(file,16*n,SEEK_CUR)) return 1;
    vector<int> ids(m*3);
    if(fread(ids.data(),4,ids.size(),file)!=ids.size()) return 1;
    for(int i:ids) if(i<0 || i>=n) return 1;
    fclose(file);
    file=fopen(argv[1],"rb");
    constexpr int frames=721;
    int stride=3*(n+640);
    vector<float> trace(frames*stride);
    if(!file || fread(trace.data(),4,trace.size(),file)!=trace.size() || fgetc(file)!=EOF) return 1;
    fclose(file);
    vector<array<int,7>> result(frames);
    #pragma omp parallel for
    for(int frame=0;frame<frames;frame++) {
        const auto data=trace.data()+frame*stride;
        vector<Patch> skin((m+31)/32);
        for(int i=0;i<m;i++) {
            auto& patch=skin[i/32];
            auto& tri=patch.faces[patch.size++];
            for(int k=0;k<3;k++){
                int id=ids[3*i+k];
                auto p=data+3*id;
                V v{p[0],p[1],p[2]};
                tri.p[k]=v; tri.index[k]=id;
                tri.box.add(v); patch.box.add(v);
            }
        }
        auto waist=surface(data+3*n,0,5,64);
        auto arm=surface(data+3*(n+320),0,5,32);
        auto leg=surface(data+3*(n+480),0,5,32);
        result[frame]={pairs(skin,waist),pairs(skin,arm),pairs(skin,leg),
            pairs(waist,waist),pairs(arm,arm),pairs(leg,leg),
            pairs(waist,arm)+pairs(waist,leg)+pairs(arm,leg)};
    }
    for(auto& row:result) {
        for(int i=0;i<7;i++) printf("%d%c",row[i],i==6?'\n':',');
    }
}
