#include "oodle2.h"
extern "C" long long unpack(const void *compressed, long long size, void *out, long long length) {
    return OodleLZ_Decompress(compressed, size, out, length, OodleLZ_FuzzSafe_Yes);
}
