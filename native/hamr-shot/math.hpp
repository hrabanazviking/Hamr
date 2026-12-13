#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

namespace hamr {
constexpr double pi = 3.141592653589793;
constexpr double degree = pi / 180;

inline double saturate(double x) { return std::clamp(x, 0., 1.); }
inline double smooth(double a, double b, double x) {
    double t = saturate((x - a) / (b - a));
    return t * t * (3 - 2 * t);
}

struct Vec {
    double x, y, z;
    Vec operator+(Vec b) const { return {x + b.x, y + b.y, z + b.z}; }
    Vec operator-(Vec b) const { return {x - b.x, y - b.y, z - b.z}; }
    Vec operator*(double w) const { return {x * w, y * w, z * w}; }
    Vec operator*(Vec b) const { return {x * b.x, y * b.y, z * b.z}; }
};

inline double dot(Vec a, Vec b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline Vec unit(Vec v) { return v * (1 / std::sqrt(dot(v, v))); }
inline Vec mix(Vec a, Vec b, double t) { return a + (b - a) * t; }

// Integer hash avoids library-dependent random distributions and evaluation order.
inline double hash(uint32_t n) {
    n ^= n >> 16;
    n *= 0x7feb352du;
    n ^= n >> 15;
    n *= 0x846ca68bu;
    n ^= n >> 16;
    return n / 4294967296.;
}
inline double noise(double x, double y, uint32_t seed) {
    double ix = std::floor(x), iy = std::floor(y);
    uint32_t k = seed + uint32_t(int64_t(ix)) + 65537u * uint32_t(int64_t(iy));
    double u = smooth(0, 1, x - ix), v = smooth(0, 1, y - iy);
    return (1 - v) * ((1 - u) * hash(k) + u * hash(k + 1)) +
           v * ((1 - u) * hash(k + 65537) + u * hash(k + 65538));
}
} // namespace hamr
