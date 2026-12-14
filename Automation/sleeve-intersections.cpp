// Offline diagnostic for recorded Chaos triangles. No simulation or correction.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>
using namespace std;

struct V {
    double x,y,z;
    V operator-(V b) const {return {x-b.x,y-b.y,z-b.z};}
    V cross(V b) const {return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    double dot(V b) const {return x*b.x+y*b.y+z*b.z;}
};
struct Box {
    V lo{1e9,1e9,1e9}, hi{-1e9,-1e9,-1e9};
    void add(V v) {
        lo={min(lo.x,v.x),min(lo.y,v.y),min(lo.z,v.z)};
        hi={max(hi.x,v.x),max(hi.y,v.y),max(hi.z,v.z)};
    }
    bool overlaps(const Box& b) const {
        return lo.x<=b.hi.x && hi.x>=b.lo.x && lo.y<=b.hi.y &&
               hi.y>=b.lo.y && lo.z<=b.hi.z && hi.z>=b.lo.z;
    }
};
struct Tri {
    int index[3];
    V p[3];
    Box box;
    bool cut(V a,V b) const {
        V d=b-a, e=p[1]-p[0], f=p[2]-p[0], h=d.cross(f);
        double det=e.dot(h);
        if(abs(det)<1e-11) return false;
        V s=a-p[0], q=s.cross(e);
        double u=s.dot(h)/det, v=d.dot(q)/det, t=f.dot(q)/det;
        return u>=0 && v>=0 && u+v<=1 && t>0 && t<1;
    }
    bool intersects(const Tri& b,bool same) const {
        if(!box.overlaps(b.box)) return false;
        if(same) for(int i:index) for(int j:b.index) if(i==j) return false;
        for(int i=0;i<3;i++) {
            int j=(i+1)%3;
            if(cut(b.p[i],b.p[j]) || b.cut(p[i],p[j])) return true;
        }
        return false;
    }
};
struct Patch {Box box; Tri faces[32]; int size=0;};
vector<Patch> surface(const float* x,int first,int rows,int sides=24) {
    const int span=sides/4;
    vector<Patch> patches((rows-1)*4);
    for(int r=0;r<rows-1;r++) for(int i=0;i<sides;i++) {
        int a=(r+first)*sides+i, b=(r+first)*sides+(i+1)%sides;
        int ids[]={a,b,b+sides,a,b+sides,a+sides};
        auto& group=patches[4*r+i/span];
        group.size=2*span;
        for(int j=0;j<6;j++) {
            auto& tri=group.faces[2*(i%span)+j/3];
            int k=ids[j];
            V v{x[k*3],x[k*3+1],x[k*3+2]};
            tri.index[j%3]=k;
            tri.p[j%3]=v;
            tri.box.add(v);
            group.box.add(v);
        }
    }
    return patches;
}
int pairs(const vector<Patch>& a,const vector<Patch>& b) {
    int count=0;
    bool same=&a==&b;
    for(const auto& s:a) for(const auto& t:b) {
        if((same && &s>&t) || !s.box.overlaps(t.box)) continue;
        for(int i=0;i<s.size;i++) if(s.faces[i].box.overlaps(t.box))
            for(int j=(&s==&t?i+1:0);j<t.size;j++) if(s.faces[i].intersects(t.faces[j],same)) ++count;
    }
    return count;
}
int main(int argc,char** argv) {
    const bool layers=argc>1 && strcmp(argv[1],"--layers")==0;
    const bool zones=argc>1 && strcmp(argv[1],"--zones")==0;
    const int frames=zones?421:356;
    for(int arg=(layers||zones)?2:1;arg<argc;arg++) {
        FILE* file=fopen(argv[arg],"rb");
        if(!file || fseek(file,0,SEEK_END)) return 1;
        const bool inner=layers && ftell(file)==356*1704*3*sizeof(float);
        const int cols=zones && ftell(file)==421*18*64*3*sizeof(float)?64:32;
        rewind(file);
        const int stride=(zones?18*cols:inner?1704:1200)*3;
        vector<float> points(frames*stride);
        if(!file || fread(points.data(),sizeof(float),points.size(),file)!=points.size() || fgetc(file)!=EOF) return 1;
        fclose(file);
        vector<array<int,6>> result(frames);
        #pragma omp parallel for
        for(int frame=0;frame<frames;frame++) {
            auto data=&points[frame*stride];
            auto skin=zones?surface(data,0,13,cols):surface(data,0,29);
            auto cloth=zones?surface(data,13,5,cols):surface(data,29,21);
            result[frame]={pairs(skin,cloth),pairs(cloth,cloth),pairs(skin,skin)};
            if(inner) {
                auto liner=surface(data,50,21);
                result[frame][3]=pairs(skin,liner);
                result[frame][4]=pairs(liner,cloth);
                result[frame][5]=pairs(liner,liner);
            }
        }
        for(auto& n:result) {
            printf("%s,%d,%d,%d",argv[arg],n[0],n[1],n[2]);
            if(layers) printf(",%d,%d,%d",n[3],n[4],n[5]);
            putchar('\n');
        }
    }
}
