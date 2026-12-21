// Same predicates and pair ordering as StaticCompression/inspect.cpp.
#include <audit.cpp>
extern "C" int new_pairs(int nf,const int* faces,const V* rest,const V* loaded,
                         int capacity,int* pairs) {
    Surface free_skin(nf,faces),skin(nf,faces);
    free_skin.update(rest);
    skin.update(loaded);
    Hits ref,found;
    free_skin.pairs(0,free_skin,0,ref);
    skin.pairs(0,skin,0,found);
    const set<Pair> known(ref.begin(),ref.end());
    int n=0;
    for (const auto& p:found) if (!known.count(p)) {
        if (n==capacity) return -1;
        pairs[2*n]=p[0];
        pairs[2*n+1]=p[1];
        ++n;
    }
    return n;
}
