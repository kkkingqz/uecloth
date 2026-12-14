// Periodic tangent-space microrelief and roughness for a nominal 10 cm patch.
// Independent of the colour sample. The same scalar field drives both maps.
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include <stb_image_write.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <random>
#include <vector>

constexpr int N = 1024;
int pixel(int x, int y) { return ((y + N) % N) * N + (x + N) % N; }
using Byte = unsigned char;
Byte pack(double v) { return std::lround(std::clamp(v, 0., 1.) * 255.); }

int main() {
    std::mt19937 rng(2301);
    auto unit = [&]() { return double(rng()) / 4294967296.; };
    std::vector<double> h(N*N);
    // Positions, radii and heights in texels. Wrap splats across all boundaries.
    for (int i = 0; i < 90000; ++i) {
        const double u = unit()*N, v = unit()*N;
        const double r = 0.55 + unit()*1.35;
        const double amp = (unit()-0.66)*0.31;
        for (int y = int(v)-6; y <= int(v)+6; ++y)
            for (int x = int(u)-6; x <= int(u)+6; ++x) {
                const double d2 = (x-u)*(x-u) + (y-v)*(y-v);
                h[pixel(x,y)] += amp*std::exp(-d2/(2*r*r));
            }
    }
    std::vector<Byte> normal(3*N*N), rough(N*N);
    for (int y = 0; y < N; ++y)
        for (int x = 0; x < N; ++x) {
            int i = pixel(x,y);
            double dx = (h[pixel(x-1,y)]-h[pixel(x+1,y)])*0.5;
            double dy = (h[pixel(x,y-1)]-h[pixel(x,y+1)])*0.5;
            double scale = 0.5/std::sqrt(1+dx*dx+dy*dy);
            normal[3*i] = pack(0.5+dx*scale);
            normal[3*i+1] = pack(0.5+dy*scale); // +V down (DirectX)
            normal[3*i+2] = pack(0.5+scale);
            rough[i] = pack(0.49-0.45*h[i]);
        }
    return !(stbi_write_png("T_Skin_Normal_DX.png", N,N,3,normal.data(),3*N) &&
             stbi_write_png("T_Skin_Roughness.png", N,N,1,rough.data(),N));
}
