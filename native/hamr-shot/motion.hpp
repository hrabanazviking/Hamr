#pragma once

#include "scenario.hpp"
#include <array>
#include <string>

namespace hamr {
struct Shot {
    int width = 640, height = 360, fps = 24, start = 0, count = 1;
    uint32_t seed = 7;
    double wind = 1, yaw = 0, pitch = -2, fov = 38;
    std::string camera = "locked";
    Scenario scenario;
};

// Metres, Y up, looking towards positive Z. Camera and animation share an
// absolute clock. No integration, previous frame, or knowledge of shot length.
struct Camera {
    Vec eye, forward, right, up;
    double focal, cx, cy;

    Camera(const Shot& s, double t) {
        cx = s.width * .5;
        cy = s.height * .5;
        focal = cy / std::tan(s.fov * degree * .5);
        double yaw = s.yaw * degree, pitch = s.pitch * degree;
        eye = {0, 1.15, 0};
        if (s.camera == "drift") {
            eye.x = .28 * std::sin(.55 * t);
            yaw -= eye.x / 23;
        }
        if (s.camera == "push") eye.z = .55 * std::tanh(.35 * t);
        right = {std::cos(yaw), 0, -std::sin(yaw)};
        Vec azimuth{std::sin(yaw), 0, std::cos(yaw)};
        forward = azimuth * std::cos(pitch) + Vec{0, std::sin(pitch), 0};
        up = azimuth * -std::sin(pitch) + Vec{0, std::cos(pitch), 0};
    }

    Vec ray(double x, double y) const {
        return unit(forward * focal + right * (x - cx) + up * (cy - y));
    }
    Vec project(Vec point) const {
        Vec d = point - eye;
        double z = dot(d, forward);
        double k = focal / std::max(.01, z);
        return {cx + k * dot(d, right), cy - k * dot(d, up), k};
    }
};

// Surface slope from a band of travelling waves. Deep water dispersion,
// omega^2 = g*k. The normal changes while the mean intersection plane stays flat.
struct Waves {
    struct Wave { double k, kx, kz, phase, amplitude; };
    std::array<Wave, 12> waves;
    Breeze field;

    Waves(const Breeze& wind, uint32_t seed) : field(wind) {
        double heading = wind.coupled ? std::atan2(wind.direction.z, wind.direction.x) : -1.15;
        for (unsigned i = 0; i < waves.size(); ++i) {
            double k = 2 * pi / 1.35 * std::pow(1.37, i);
            double angle = heading + (hash(seed + i * 41) - .5) * 1.8;
            double phase = 2 * pi * hash(seed + 91 + i) - wind.time * std::sqrt(9.81 * k);
            waves[i] = {k, k * std::cos(angle), k * std::sin(angle), phase,
                        .028 * wind.strength / ((1 + .09 * i) * k)};
        }
    }

    Vec normal(Vec p, double footprint) const {
        Vec n{0, 1, 0};
        double envelope = field.coupled ? .35 + 1.15 * field.gust(p) : 1.;
        // Vary wavefronts gradually across the water to break up interference grids.
        p.x += .14 * std::sin(1.2 * p.z + 1.7 * p.x);
        p.z += .11 * std::sin(1.55 * p.z - 2.3 * p.x);
        for (auto w : waves) {
            // Fade bands too short for the footprint of a grazing pixel.
            double fade = 1 - smooth(1.2, 5.5, w.k * footprint);
            if (!fade) break;
            double d = fade * w.amplitude * std::cos(w.kx * p.x + w.kz * p.z + w.phase);
            n.x -= w.kx * d;
            n.z -= w.kz * d;
        }
        return unit({envelope * n.x, n.y, envelope * n.z});
    }
};
} // namespace hamr
