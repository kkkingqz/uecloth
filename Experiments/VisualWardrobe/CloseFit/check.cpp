#include <audit.cpp>
// Compare the very same triangles on all alternatives for one pose.
extern "C" void evaluate(int nb,const int* body,int nc,const int* cloth,int nr,const int* inner,
    const V* guard,const unsigned char* hold,const int* region,int n,int nv,int ny,
    const V* skin,const V* garment,int* result,double* gaps)
{
    Surface b(nb,body),c(nc,cloth),r(nr,inner);
    r.update(guard);
    set<Pair> known,contact;
    for(int i=0;i<n;i++){
        int* row=result+12*i;
        b.update(skin+nv*i);
        c.update(garment+ny*i);
        Hits bb,bc,cc,br;
        b.pairs(0,b,0,bb);
        c.pairs(0,b,0,bc);
        c.pairs(0,c,0,cc);
        b.pairs(0,r,0,br);
        if(!i){
            known.insert(bb.begin(),bb.end());
            contact.insert(bc.begin(),bc.end());
        }
        row[0]=bb.size();
        row[1]=br.size();
        for(auto pair:bb) if(!known.count(pair)){
            ++row[2];
            int a=region[pair[0]],d=region[pair[1]];
            row[3]+=(a==1&&d==2)||(a==2&&d==1);
            row[4]+=a==3||d==3;
        }
        for(auto pair:bc){
            ++row[5+hold[pair[0]]];
            if(hold[pair[0]]==2&&!contact.count(pair)) ++row[8];
        }
        for(auto pair:cc) ++row[9+max(hold[pair[0]],hold[pair[1]])];
        for(int j=0;j<ny;j++){
            V q=garment[ny*i+j];
            Closest a;
            a.find(b.b,0,q);
            auto& t=b.tri(a.index);
            V normal=(t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]);
            gaps[ny*i+j]=sqrt(a.d)*(normal.dot(q-a.point)<0?-1:1);
        }
    }
}
