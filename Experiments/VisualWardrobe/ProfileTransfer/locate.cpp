// Retrieve intersecting triangles without changing the project predicate.
#include "contacts.cpp"

extern "C" int locate_pairs(int nf,const int* f,const V* p,int ng,const int* g,const V* q,
                            int capacity,int* output) {
    Surface a(nf,f),b(ng,g);
    a.update(p);
    Hits hits;
    if(p==q) a.pairs(0,a,0,hits);
    else {
        b.update(q);
        a.pairs(0,b,0,hits);
    }
    if(int(hits.size())<=capacity)
        for(const auto& hit:hits) {
            *output++=hit[0];
            *output++=hit[1];
        }
    return int(hits.size());
}
