#include "contacts.cpp"
extern "C" int touches(int n,const int* faces,const V* x,int capacity,int* data)
{
    Surface skin(n,faces);
    skin.update(x);
    Hits hits;
    skin.pairs(0,skin,0,hits);
    if (int(hits.size())<=capacity) {
        for(auto p:hits) { *data++=p[0]; *data++=p[1]; }
    }
    return hits.size();
}
