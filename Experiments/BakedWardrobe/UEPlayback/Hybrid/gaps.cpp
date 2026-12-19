// Read-only distance query on exported surfaces, in metres.
#include "contacts.cpp"
extern "C" void distances(int n, const V* p, int count, const int* f, const V* x, double* result)
{
    Surface mesh(count,f);
    mesh.update(x);
    #pragma omp parallel for num_threads(4)
    for(int i=0;i<n;i++)
    {
        Plane plane;
        plane.find(mesh.b,0,p[i]);
        result[i]=sqrt(plane.distance2);
    }
}

// Classify any pair touching the transition, including triangles straddling its boundaries.
extern "C" void classify(int nf,const int* f,const V* p,int nt,const int* t,const V* q,
                         const double* h,int* counts)
{
    Surface skin(nf,f),cloth(nt,t);
    skin.update(p);
    cloth.update(q);
    Hits contact,self;
    skin.pairs(0,cloth,0,contact);
    cloth.pairs(0,cloth,0,self);
    auto band=[&](int i)
    {
        const int* face=t+3*i;
        return h[face[0]]<220 || h[face[1]]<220 || h[face[2]]<220;
    };
    for(const auto& pair:contact) ++counts[band(pair[1])?0:1];
    for(const auto& pair:self) ++counts[band(pair[0]) || band(pair[1])?2:3];
}
