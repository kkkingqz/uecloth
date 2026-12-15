#include "triangle-tree.h"

// Report actual face ids so an armpit contact can be distinguished from an
// elbow fold. Use a single tree with disjoint indices for skin and shirt.
int main(int argc,char** argv) {
    if(argc!=2) return 1;
    FILE* file=fopen("whole.bin","rb");
    int n,m;
    if(!file || fread(&n,4,1,file)!=1 || fread(&m,4,1,file)!=1 || n!=13348 || m!=26692 || fseek(file,16*n,SEEK_CUR)) return 1;
    vector<int> ids(m*3);
    if(fread(ids.data(),4,ids.size(),file)!=ids.size()) return 1;
    fclose(file);
    int info[9];
    file=fopen("shirt.bin","rb");
    if(!file || fread(info,4,9,file)!=9 || info[0]!=0x53485431 || info[1]<3 || info[1]>50000 || info[2]<1 || info[2]>100000) return 1;
    for(int i=0;i<info[2];i++){
        int f[4];
        if(fread(f,4,4,file)!=4) return 1;
        for(int k=0;k<3;k++) ids.push_back(n+f[k]);
    }
    fclose(file);
    int stride=(n+info[1])*3, total=m+info[2];
    for(int i:ids) if(i<0 || i>=stride/3) return 1;
    file=fopen(argv[1],"rb");
    if(!file || fseek(file,0,SEEK_END)) return 1;
    int frames=ftell(file)/(stride*4);
    if(frames<1 || frames>1560) return 1;
    rewind(file);
    vector<float> trace(frames*stride);
    if(fread(trace.data(),4,trace.size(),file)!=trace.size() || fgetc(file)!=EOF) return 1;
    fclose(file);
    vector<vector<array<int,2>>> hits(frames);
    #pragma omp parallel for
    for(int frame=0;frame<frames;frame++){
        auto data=trace.data()+frame*stride;
        vector<Patch> patches((total+31)/32);
        BodyTree tree{patches,{},{}};
        for(int i=0;i<total;i++){
            auto& tri=patches[i/32].faces[i%32];
            for(int k=0;k<3;k++){
                const int id=ids[3*i+k];
                auto p=data+3*id;
                tri.index[k]=id;
                tri.p[k]={p[0],p[1],p[2]};
                tri.box.add(tri.p[k]);
            }
            tree.order.push_back(i);
        }
        tree.build(0,total);
        tree.visit(0,0,hits[frame]);
        sort(hits[frame].begin(),hits[frame].end());
    }
    for(int frame=0;frame<frames;frame++)
        for(auto h:hits[frame]) printf("%d,%d,%d\n",frame,h[0],h[1]);
}
