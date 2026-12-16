// Return the original offline test's pair indices for an individual disagreement.
#include "contacts.cpp"
extern "C" int self_pairs(int count,const int* faces,const V* x,int limit,int* output) {
    Surface mesh(count,faces);
    mesh.update(x);
    Hits pairs;
    mesh.pairs(0,mesh,0,pairs);
    if (pairs.size()>size_t(limit)) return -1;
    for (Pair p:pairs) {
        *output++=p[0];
        *output++=p[1];
    }
    return int(pairs.size());
}
