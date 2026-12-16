// Offline, local measurements only. Use the project's double-precision triangle test.
#include "shirt-placement.cpp"
#include <set>
using Pair=array<int,2>;
using Hits=vector<Pair>;

struct Surface {
    vector<Patch> p;
    BodyTree b;
    vector<char> moving;
    int count;
    Surface(int n,const int* t):p((n+31)/32),b{p,{},{}},count(n) {
        for(int i=0;i<n;i++) {
            b.order.push_back(i);
            for(int k=0;k<3;k++) tri(i).index[k]=*t++;
        }
    }
    Tri& tri(int i) {return p[i/32].faces[i%32];}
    void update(const V* x,const float* depth=nullptr) {
        for(int i=0;i<count;i++) {
            Tri& t=tri(i);
            t.box={};
            for(int j=0;j<3;j++) {
                t.p[j]=x[t.index[j]];
                t.box.add(t.p[j]);
            }
        }
        if(b.nodes.empty()) {
            b.build(0,count);
            moving.resize(b.nodes.size(),1);
        }
        for(int i=int(b.nodes.size())-1;i>=0;i--) {
            auto& n=b.nodes[i];
            n.box={};
            if(n.left>=0) {
                moving[i]=moving[n.left] || moving[n.right];
                for(int k:{n.left,n.right}) {
                    n.box.add(b.nodes[k].box.lo);
                    n.box.add(b.nodes[k].box.hi);
                }
            } else {
                moving[i]=!depth;
                for(int j=n.begin;j<n.end;j++) {
                    Tri& t=tri(b.order[j]);
                    n.box.add(t.box.lo);
                    n.box.add(t.box.hi);
                    if(depth && !moving[i])
                        for(int k:t.index) if(depth[k]!=0) moving[i]=1;
                }
            }
        }
    }
    void pairs(int i,Surface& other,int j,Hits& hits) {
        bool same=this==&other;
        auto& a=b.nodes[i];
        auto& c=other.b.nodes[j];
        if((same && !moving[i] && !moving[j]) || !a.box.overlaps(c.box)) return;
        if(same && i==j && a.left>=0) {
            pairs(a.left,other,a.left,hits);
            pairs(a.left,other,a.right,hits);
            pairs(a.right,other,a.right,hits);
        } else if(a.left>=0 && (c.left<0 || a.end-a.begin>=c.end-c.begin)) {
            pairs(a.left,other,j,hits);
            pairs(a.right,other,j,hits);
        } else if(c.left>=0) {
            pairs(i,other,c.left,hits);
            pairs(i,other,c.right,hits);
        } else {
            for(int u=a.begin;u<a.end;u++) {
                int k=b.order[u];
                Tri& t=tri(k);
                if(!t.box.overlaps(c.box)) continue;
                for(int v=(same && i==j ? u+1:c.begin);v<c.end;v++) {
                    int l=other.b.order[v];
                    if(t.intersects(other.tri(l),same))
                        hits.push_back(same && k>l ? Pair{l,k} : Pair{k,l});
                }
            }
        }
    }
};

static double depth(V x,BodyTree& body) {
    Plane q;
    q.distance2=1e6;
    q.find(body,0,x);
    return -q.normal.dot(x-q.point);
}

// Output per frame: body pairs, area of hit fabric faces, sampled depth,
// fabric self-pairs, new skin pairs, body triangles rotated >90 degrees,
// baseline skin pairs, deepest fabric face, counts with the original body.
extern "C" void observe(int n,int m,int f,int g,int steps,int stride,const float* raw,
    const int* clothTri,const int* bodyTri,const V* body,const V* normal,const double* area,double* data) {
    Surface fixed(g,bodyTri),skin(g,bodyTri),cloth(f,clothTri);
    fixed.update(body);
    Hits initial;
    fixed.pairs(0,fixed,0,initial);
    set<Pair> existing(initial.begin(),initial.end());
    vector<V> x(n),v(m);
    for(int i=0;i<steps;i++,raw+=stride,data+=9) {
        const float* z=stride==3*n?nullptr:raw+3*n;
        for(int j=0;j<n;j++) x[j]={raw[3*j],raw[3*j+1],raw[3*j+2]};
        cloth.update(x.data());
        int flip=0;
        if(z) {
            for(int j=0;j<m;j++) {
                V q=body[j]-normal[j]*z[j];
                v[j]={float(q.x),float(q.y),float(q.z)};
            }
            skin.update(v.data(),z);
            for(int j=0;j<g;j++) {
                auto& s=skin.tri(j);
                if(!z[s.index[0]] && !z[s.index[1]] && !z[s.index[2]]) continue;
                auto norm=[](Tri& t){return (t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]);};
                flip+=norm(s).dot(norm(fixed.tri(j)))<0;
            }
        }
        auto& active=z?skin:fixed;
        Hits contact,fold,tissue;
        cloth.pairs(0,active,0,contact);
        cloth.pairs(0,cloth,0,fold);
        if(z) skin.pairs(0,skin,0,tissue);
        int added=0;
        for(auto q:tissue) added+=!existing.count(q);
        set<int> faces;
        for(auto q:contact) faces.insert(q[0]);
        int worst=-1;
        double mm=0,patch=0;
        for(int k:faces) {
            patch+=area[k];
            auto& t=cloth.tri(k);
            constexpr int div=6;
            for(int h=0;h<=div;h++) for(int l=0;l<=div-h;l++) {
                V q=(t.p[0]*h+t.p[1]*l+t.p[2]*(div-h-l))*(1./div);
                double d=10*depth(q,active.b);
                if(d>mm) {mm=d;worst=k;}
            }
        }
        data[0]=contact.size(); data[1]=patch; data[2]=mm; data[3]=fold.size();
        data[4]=added; data[5]=flip; data[6]=initial.size(); data[7]=worst;
        data[8]=-1;
        if(i==steps-1) {
            Hits rigid;
            cloth.pairs(0,fixed,0,rigid);
            data[8]=rigid.size();
        }
    }
}
