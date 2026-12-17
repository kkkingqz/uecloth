// Compare each frame against the *same* skeletal pose, including fixed skin.
#include "contacts.cpp"
#include <omp.h>
extern "C" void audit(int N,int nv,int nf,const int* f,const V* p,
    int cv,int cf,const int* c,const V* q,int count,const int* ids,const V* y,
    int nt,int ntf,const int* tf,const V* tool,double* out,const int* focus){
    #pragma omp parallel num_threads(8)
    {
        Surface skin(nf,f),inner(cf,c),object(ntf,tf);
        std::vector<V> v(nv);
        #pragma omp for schedule(static)
        for(int t=0;t<N;t++){
            auto r=out+t*16;
            std::copy_n(p+t*nv,nv,v.begin());
            skin.update(v.data());
            inner.update(q+t*cv);
            Hits ref,refcore,cc,self,core,contact,rigid,cloth;
            skin.pairs(0,skin,0,ref);
            skin.pairs(0,inner,0,refcore);
            inner.pairs(0,inner,0,cc);
            if(nt){
                object.update(tool+t*nt);
                skin.pairs(0,object,0,rigid);
                object.pairs(0,object,0,cloth);
            }
            for(int i=0;i<count;i++)v[ids[i]]=y[t*count+i];
            skin.update(v.data());
            skin.pairs(0,skin,0,self);
            skin.pairs(0,inner,0,core);
            std::set<Pair> known(ref.begin(),ref.end());
            for(auto pair:self) if(!known.count(pair)) {
                r[0]++;
                int group=focus[pair[0]]|focus[pair[1]];
                r[11]+=(group&1)!=0;
                r[12]+=(group&2)!=0;
            }
            for(auto pair:core) {
                r[13]+=(focus[pair[0]]&1)!=0;
                r[14]+=(focus[pair[0]]&2)!=0;
            }
            r[1]=core.size();
            r[2]=cc.size();
            r[3]=ref.size();
            r[4]=refcore.size();
            if(nt){
                skin.pairs(0,object,0,contact);
                r[5]=contact.size();
                for(auto pair:contact)r[15]+=focus[pair[0]]!=0;
                r[6]=cloth.size();
                r[7]=rigid.size();
                r[8]=1e6;
                for(int i=0;i<nt;i++){
                    Plane h; h.distance2=1.e12;
                    h.find(skin.b,0,tool[t*nt+i]);
                    double d=sqrt(h.distance2);
                    r[8]=min(r[8],d);
                    r[9]+=d<2.5;
                }
                for(int i=0;i<count;i++){
                    Plane h; h.distance2=1.e12;
                    h.find(object.b,0,y[t*count+i]);
                    r[10]+=h.distance2<6.25;
                }
            }
        }
    }
}
