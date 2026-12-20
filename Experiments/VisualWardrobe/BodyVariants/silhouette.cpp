// Orthographic coverage. Sample horizontal rows every 0.5 mm and merge exact
// horizontal triangle intervals. Keeps holes between limbs and avoids X rounding.
#include <algorithm>
#include <cmath>
#include <utility>
#include <vector>

namespace {
using Interval=std::pair<double,double>;
using Rows=std::vector<std::vector<Interval>>;
constexpr double Step=0.5;
constexpr int Half=4096;

bool Project(const int* index,int count,const double* xyz,int axis,Rows& rows)
{
    for (int i=0;i<count;++i)
    {
        const double* p[3]={xyz+3*index[3*i],xyz+3*index[3*i+1],xyz+3*index[3*i+2]};
        double z[3]={p[0][2]*10,p[1][2]*10,p[2][2]*10};
        int lo=int(std::ceil(*std::min_element(z,z+3)/Step-0.5));
        int hi=int(std::ceil(*std::max_element(z,z+3)/Step-0.5));
        if (lo < -Half || hi>Half) return false;
        for (int r=lo;r<hi;++r)
        {
            double y=(r+0.5)*Step, x[3];
            int n=0;
            for (int a=0;a<3;++a)
            {
                int b=(a+1)%3;
                if ((z[a]<=y)!=(z[b]<=y))
                    x[n++]=10*(p[a][axis]+(p[b][axis]-p[a][axis])*(y-z[a])/(z[b]-z[a]));
            }
            if (n!=2) return false;
            rows[r+Half].emplace_back(std::min(x[0],x[1]),std::max(x[0],x[1]));
        }
    }
    return true;
}

double Area(Rows& rows)
{
    double sum=0;
    for (auto& row:rows)
    {
        std::sort(row.begin(),row.end());
        double end=-1.e30;
        for (auto [x,y]:row)
        {
            sum+=std::max(0.,y-std::max(x,end));
            end=std::max(end,y);
        }
    }
    return sum*Step;
}
}

extern "C" double silhouette(const int* index,int count,const double* ref,const double* test,int axis)
{
    Rows a(2*Half), b(2*Half);
    if (!Project(index,count,ref,axis,a) || !Project(index,count,test,axis,b)) return -1;
    const double total=Area(a)+Area(b);
    for (size_t i=0;i<a.size();++i) a[i].insert(a[i].end(),b[i].begin(),b[i].end());
    const double combined=Area(a);
    return 100*std::max(0.,2-total/combined);
}
