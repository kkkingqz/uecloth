// Reuse the existing non-adjacent triangle intersection test. Only a patch moves.
#include "contacts.cpp"
extern "C" int added(int nf,const int* tri,const V* pose,const V* actual,const float* changed){
    Surface base(nf,tri),deformed(nf,tri);
    base.update(pose,changed);
    deformed.update(actual,changed);
    Hits old_hits,new_hits;
    base.pairs(0,base,0,old_hits);
    deformed.pairs(0,deformed,0,new_hits);
    set<Pair> old(old_hits.begin(),old_hits.end());
    int count=0;
    for(auto h:new_hits)count+=!old.count(h);
    return count;
}

// Group penetrating pairs by location on the actual body.
extern "C" int locate(int nf,const int* tri,const V* actual,int nc,const int* cloth,
                      const V* tee,int* by_face)
{
    Surface skin(nf,tri),shirt(nc,cloth);
    skin.update(actual);
    shirt.update(tee);
    Hits hits;
    shirt.pairs(0,skin,0,hits);
    for(auto h:hits) ++by_face[h[1]];
    return hits.size();
}

extern "C" int folded(int nf,const int* tri,const V* tee,int* by_face)
{
    Surface shirt(nf,tri);
    shirt.update(tee);
    Hits hits;
    shirt.pairs(0,shirt,0,hits);
    for(auto h:hits)
    {
        ++by_face[h[0]];
        ++by_face[h[1]];
    }
    return hits.size();
}
