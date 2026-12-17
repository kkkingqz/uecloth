// Geometry diagnostics for a static bone pose. Coordinates are in mm.
#include "contacts.cpp"
extern "C" void test_frames(int n, int nf, int nc, int frames, const int* f, const int* c,
                            const V* rest, const V* core, const float* mobile,
                            int count, const int* index, const V* trajectory, double* out) {
    Surface skin(nf,f), inner(nc,c);
    inner.update(core);
    vector<V> p(rest,rest+n);
    set<Pair> known;
    for (int k=0; k<frames; ++k,trajectory+=count,out+=4) {
        for (int i=0; i<count; ++i) p[index[i]]=trajectory[i];
        skin.update(p.data(),mobile);
        Hits hits,crossing;
        skin.pairs(0,skin,0,hits);
        if (!k) known.insert(hits.begin(),hits.end());
        skin.pairs(0,inner,0,crossing);
        int added=0;
        for (auto h:hits) added+=!known.count(h);
        out[0]=added;
        out[1]=crossing.size();
        out[2]=1.e6;
        for (int i=0;i<count;++i) if(mobile[index[i]]>0) {
            Plane q;
            q.distance2=out[2]*out[2];
            q.find(inner.b,0,trajectory[i]);
            out[2]=min(out[2],sqrt(q.distance2));
        }
        out[3]=known.size();
    }
}
