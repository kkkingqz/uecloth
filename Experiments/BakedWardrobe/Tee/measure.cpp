// Reuse the project's triangle predicate and sampled penetration diagnostic.
#include "contacts.cpp"

extern "C" void tee_frame(int n,int m,int nf,int mf,const int* skinIds,const int* teeIds,
                          const float* coordinates,double* result)
{
    Surface skin(nf,skinIds), shirt(mf,teeIds);
    vector<V> pts(n+m*4);
    for (int i=0;i<int(pts.size());i++)
        pts[i]={coordinates[3*i],coordinates[3*i+1],coordinates[3*i+2]};
    skin.update(pts.data());
    for (int mode=0;mode<4;mode++,result+=4)
    {
        shirt.update(pts.data()+n+mode*m);
        Hits contact,fold;
        shirt.pairs(0,skin,0,contact);
        shirt.pairs(0,shirt,0,fold);
        set<int> faces;
        for (auto q:contact) faces.insert(q[0]);
        double mm=0;
        int worst=-1;
        for (int k:faces)
        {
            auto& t=shirt.tri(k);
            constexpr int div=6;
            for (int i=0;i<=div;i++) for (int j=0;j<=div-i;j++)
            {
                V q=(t.p[0]*i+t.p[1]*j+t.p[2]*(div-i-j))*(1./div);
                double d=10*depth(q,skin.b);
                if (d>mm) { mm=d; worst=k; }
            }
        }
        result[0]=contact.size(); result[1]=fold.size(); result[2]=mm; result[3]=worst;
    }
}
