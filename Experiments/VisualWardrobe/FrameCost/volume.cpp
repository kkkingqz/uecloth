// Same signed determinant as StaticCompression.geometry.volume, without gathering
// three copies of every position into a temporary array for each root evaluation.
extern "C" void determinants(int n, const int* f, const double* x, double* out) {
    for (int j = 0; j < n; ++j, f += 3) {
        const double* a = x + 3*f[0];
        const double* b = x + 3*f[1];
        const double* c = x + 3*f[2];
        out[j] = a[0]*(b[1]*c[2]-b[2]*c[1]) +
                 a[1]*(b[2]*c[0]-b[0]*c[2]) +
                 a[2]*(b[0]*c[1]-b[1]*c[0]);
    }
}
