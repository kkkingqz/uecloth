// Count the original and newly introduced pairs separately, full mesh, fixed topology.
#include <contacts.cpp>
extern "C" void inspect(int nv,int nf,const int* faces,const int* affected,int variants,const V* pose,int* result)
{
    Surface skin(nf,faces);
    std::set<Pair> raw,control;
    for (int k=0;k<variants;++k)
    {
        skin.update(pose+nv*k);
        Hits hits;
        skin.pairs(0,skin,0,hits);
        if (k==0) raw.insert(hits.begin(),hits.end());
        if (k==1) control.insert(hits.begin(),hits.end());
        int* out=result+4*k;
        out[0]=int(hits.size());
        for (auto h:hits) {
            if (affected[h[0]] || affected[h[1]]) ++out[3];
            if (!raw.count(h)) ++out[1];
            if (k>1 && !control.count(h)) ++out[2];
        }
    }
}
