// Sample the same body tree and closest triangles used by TRP placement.
#include "../Tee/measure.cpp"
extern "C" void closest_planes(int nf, const int* tri, const V* skin, int count,
                               const V* probes, V* point, V* normal)
{
    Surface surface(nf,tri);
    surface.update(skin);
    for (int i=0;i<count;i++)
    {
        Plane p;
        p.distance2=1.e6;
        p.find(surface.b,0,probes[i]);
        point[i]=p.point;
        normal[i]=p.normal;
    }
}
