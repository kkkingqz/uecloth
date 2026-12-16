// Same triangle predicate, sample grid and area as 8.3, with a fresh reference each frame.
#include "contacts.cpp"

static V normal(const Tri& t) { return (t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]); }
static double tetra(const V& a,const V& b,const V& c) {return a.dot(b.cross(c))/6.;}
static V read3(const float* p){ return {p[0],p[1],p[2]}; }
static V rounded(V v){return {float(v.x),float(v.y),float(v.z)};}

extern "C" void motion(int n,int m,int f,int g,int a,int frames,int stride,int sliding,
 const float* raw,const int* clothTri,const int* bodyTri,const double* area,
 const float* pose,const float* freeDelta,const int* active,const float* mask,double* out) {
    Surface ref(g,bodyTri),skin(g,bodyTri),cloth(std::max(1,f),clothTri);
    vector<V> x(n),base(m),original(m),actual(m),inside(m);
    vector<float> changed(m);
    for(int t=0;t<frames;t++,raw+=stride,out+=14){
        const float* z=raw+3*n+(sliding?28:0);
        const float* q=(sliding?raw:raw+3*n+m)+7;
        const float* body=raw+3*n+m+28;
        for(int j=0;j<m;j++) {
            original[j]=base[j]=read3(pose+3*(m*t+j));
            actual[j]=read3(body+3*j);
            changed[j]=z[j];
        }
        for(int j=0;j<a;j++){
            int k=active[j];
            original[k]=rounded(original[k]+read3(freeDelta+3*(a*t+j)));
            V v{};
            for(int l=0;l<7;l++)v=v+read3(q+3*l)*mask[7*j+l];
            base[k]=rounded(base[k]+rounded(v));
            changed[k]=1;
        }
        for(int j=0;j<m;j++){
            inside[j]=z[j]<0?base[j]:actual[j];
            V u=base[j]-actual[j];
            out[13]=max(out[13],abs(sqrt(u.dot(u))-abs(double(z[j])))*10);
        }
        ref.update(original.data(),changed.data());
        skin.update(actual.data(),changed.data());
        Hits before,after;
        ref.pairs(0,ref,0,before);
        skin.pairs(0,skin,0,after);
        set<Pair> existing(before.begin(),before.end());
        for(auto pair:after)out[4]+=!existing.count(pair);
        out[6]=double(before.size())+out[4]-after.size();
        for(int j=0;j<g;j++) {
            const auto& s=skin.tri(j);
            int i=s.index[0],k=s.index[1],l=s.index[2];
            if(!(changed[i]||changed[k]||changed[l]))continue;
            out[5]+=normal(s).dot(normal(ref.tri(j)))<0;
            double b=tetra(base[i],base[k],base[l]),v=tetra(actual[i],actual[k],actual[l]);
            double in=tetra(inside[i],inside[k],inside[l]);
            out[7]+=b-in;
            out[8]+=v-in;
            out[9]+=b-v;
            out[10]+=tetra(original[i],original[k],original[l])-v;
        }
        if(sliding) continue;
        for(int i=0;i<n;i++)x[i]=read3(raw+3*i);
        cloth.update(x.data());
        Hits contact,fold;
        cloth.pairs(0,skin,0,contact);
        cloth.pairs(0,cloth,0,fold);
        out[0]=contact.size();out[3]=fold.size();
        set<int> touched;
        for(auto h:contact)touched.insert(h[0]);
        out[11]=-1;out[12]=-1;
        for(int k:touched) {
            out[1]+=area[k];
            auto& face=cloth.tri(k);
            for(int i=0;i<=6;i++)for(int j=0;j<=6-i;j++){
                V p=(face.p[0]*i+face.p[1]*j+face.p[2]*(6-i-j))*(1./6);
                const double d=10*depth(p,skin.b);
                if(d>out[2]){out[2]=d;out[11]=k;}
            }
            if(out[12]<0)out[12]=k;
        }
    }
}
