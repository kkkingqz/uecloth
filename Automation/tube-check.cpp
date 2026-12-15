// Triangle intersections on the two fixed tube topologies at arbitrary rates.
#include <string>
#include "triangle-pairs.h"
int main(int argc,char** argv){
    if(argc!=3)return 1;
    bool cuff=string(argv[1])=="hold";
    int n=cuff?13:29,m=cuff?5:21,w=cuff?32:24;
    if(string(argv[1])=="waist"){n=13;m=5;w=64;}
    if(string(argv[1])=="elbow-refined")n=57;
    if(string(argv[1])=="cuff-refined"){n=25;m=5;w=32;}
    FILE* f=fopen(argv[2],"rb");
    if(!f||fseek(f,0,SEEK_END))return 1;
    int stride=(n+m)*w*3;
    long bytes=ftell(f);
    if(bytes<=0||bytes%(stride*sizeof(float)))return 1;
    int count=bytes/(stride*sizeof(float));
    rewind(f);
    vector<float> x(count*stride);
    if(fread(x.data(),4,x.size(),f)!=x.size())return 1;
    fclose(f);
    vector<array<int,3>> hits(count);
    #pragma omp parallel for
    for(int i=0;i<count;i++){
        auto p=x.data()+i*stride;
        auto a=surface(p,0,n,w),b=surface(p,n,m,w);
        hits[i]={pairs(a,b),pairs(a,a),pairs(b,b)};
    }
    for(auto row:hits)printf("%d %d %d\n",row[0],row[1],row[2]);
}
