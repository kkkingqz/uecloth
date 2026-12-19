// Identify garment panels and nearby bone weights for one diagnostic pose.
#include "contacts.cpp"

extern "C" int locate(int nf,const int* f,const V* p,int nt,const int* t,const V* x,
                       int capacity,int* output)
{
    Surface skin(nf,f), cloth(nt,t);
    skin.update(p);
    cloth.update(x);
    Hits hits;
    skin.pairs(0,cloth,0,hits);
    if (int(hits.size())<=capacity)
    {
        for (size_t i=0;i<hits.size();++i)
        {
            output[2*i]=hits[i][0];
            output[2*i+1]=hits[i][1];
        }
    }
    return int(hits.size());
}
