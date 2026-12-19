// Test exported triangles with the existing TRP double precision predicates.
#include "contacts.cpp"
extern "C" void measure(int frames,int nv,int nf,const int* f,const V* p,
 int ng,int nt,const int* t,const V* q,int* out) {
    #pragma omp parallel num_threads(6)
    {
        Surface skin(nf,f),cloth(nt,t);
        #pragma omp for schedule(static)
        for(int i=0;i<frames;i++) {
            skin.update(p+i*nv);
            cloth.update(q+i*ng);
            Hits contact,self;
            skin.pairs(0,cloth,0,contact);
            cloth.pairs(0,cloth,0,self);
            out[i*4]=int(contact.size());
            out[i*4+1]=int(self.size());
            out[i*4+2]=contact.empty()?-1:contact[0][1];
            out[i*4+3]=self.empty()?-1:self[0][0];
        }
    }
}
