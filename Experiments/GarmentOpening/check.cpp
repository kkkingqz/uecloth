// Recheck exported positions in double precision using TRP's triangle test.
#include "triangle-pairs.h"
static vector<Patch> mesh(int n,const V* v,const int* ids) {
    vector<Patch> p((n+31)/32);
    for(int i=0;i<n;i++) {
        Patch& block=p[i/32];
        Tri& t=block.faces[block.size++];
        for(int k=0;k<3;k++) {
            t.index[k]=*ids++;
            t.p[k]=v[t.index[k]];
            t.box.add(t.p[k]);
            block.box.add(t.p[k]);
        }
    }
    return p;
}
extern "C" int crossings(int n,const V* x,const int* tri,int m,const V* b,const int* faces) {
    auto cloth=mesh(n,x,tri);
    return pairs(cloth,cloth)+pairs(cloth,mesh(m,b,faces));
}
