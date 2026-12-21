// Exact intersections and closest points use the same predicates as SF7.
// The legacy geometric placement pass is linked through contacts.cpp.
#include <audit.cpp>

extern "C" void compare_placement(int nf,const int* faces,const V* skin,int nv,int nt,
                                  const int* tri,int count,const V* points,int* pairs) {
    Surface body(nf,faces),cloth(nt,tri);
    body.update(skin);
    set<Pair> old_contact,old_self;
    for(int i=0;i<count;i++) {
        cloth.update(points+i*nv);
        Hits hits,folds;
        cloth.pairs(0,body,0,hits);
        cloth.pairs(0,cloth,0,folds);
        if(i==0) {
            old_contact.insert(hits.begin(),hits.end());
            old_self.insert(folds.begin(),folds.end());
        }
        int* row=pairs+i*4;
        row[0]=int(hits.size());
        row[1]=int(folds.size());
        row[2]=row[3]=0;
        for(auto p:hits) row[2]+=!old_contact.count(p);
        for(auto p:folds) row[3]+=!old_self.count(p);
    }
}
