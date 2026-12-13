#pragma once

#include "math.hpp"

namespace hamr {
// The command line is the serialized scenario. V1 remains the original look.
struct Scenario {
    bool coupled = false;
    double epoch = 0, simRate = 1, sampleOffset = 0;
    double altitude = 13, azimuth = 8, sunRate = -3;
    double windHeading = 65, windRate = 1;
};

struct FrameTime {
    int index;
    double sample, simulation;

    FrameTime(const Scenario& s, int frame, int fps) : index(frame) {
        sample = (frame + s.sampleOffset) / fps;
        simulation = s.epoch + sample * s.simRate;
    }
};

// The silhouettes used for visibility and for drawing must be identical.
// Shape is locked to the landscape, even when the sun changes direction.
inline double ridgeHeight(double x, double glow, unsigned i, uint32_t seed) {
    double u = x * (7 - i) + 17 * i;
    auto ridge = [&](double f) { return noise(u * f, i, seed + 50) - .5; };
    double n = ridge(1) + .45 * ridge(2.4) + .2 * ridge(5)
             + .10 * ridge(12) + .05 * ridge(27);
    double h = .008 + .026 * i + .051 * (1 - glow) + (.061 + .018 * i) * n;
    // Leave space for the gate silhouette against the bright sky.
    h -= (.02 + .015 * i) * (1 - smooth(.08, .25, std::abs(x + .19)));
    if (i == 0) {
        double tree = x * 185 + .7 * noise(x * 90, 0, seed);
        double tip = 1 - std::abs(std::remainder(tree, 1.) * 2);
        double size = hash(uint32_t(2000 + std::round(tree)) + seed);
        h += tip * (.003 + .013 * size);
        h -= .036 * glow;
    }
    return h;
}

// Unitless RGB light. One angular trajectory controls both the direct beam
// and atmospheric color. A finite air column avoids a singularity at sunset.
struct Sunlight {
    double altitude, azimuth, daylight;
    Vec direction, beam, ambient, direct;

    Sunlight(const Scenario& s, double t, uint32_t seed) {
        altitude = std::clamp(s.altitude + s.sunRate * t, -6., 78.);
        azimuth = (s.azimuth + .55 * (s.altitude - altitude)) * degree;
        double a = altitude * degree;
        direction = {std::sin(azimuth) * std::cos(a), std::sin(a),
                     std::cos(azimuth) * std::cos(a)};
        double sine = std::max(0., direction.y);
        double path = 1 / std::sqrt(.0025 + sine * sine);
        daylight = smooth(-6, 10, altitude);
        // Beer attenuation with increasing optical thickness towards blue.
        beam = Vec{std::exp(-.048 * path), std::exp(-.104 * path),
                   std::exp(-.218 * path)} * smooth(-1.5, .65, altitude);
        // Approximate disc visibility at its centre longitude. Keep the sky
        // and haze illuminated after the ridge blocks direct light on the bank.
        double x = std::atan2(direction.x, direction.z);
        double shape = 1 / (1 + 17 * (x - .201) * (x - .201));
        double horizon = 0;
        for (unsigned i = 0; i < 4; ++i)
            horizon = std::max(horizon, ridgeHeight(x, shape, i, seed));
        direct = beam * smooth(-.029, .029, direction.y - horizon);
        ambient = mix({.12, .16, .33}, {.7, .83, 1.}, daylight);
    }

    Vec sky(Vec ray, double cloud) const {
        double mu = std::clamp(dot(ray, direction), -1., 1.);
        double distance2 = 2 - 2 * mu;
        // Relative single scatter terms. The molecular phase is symmetric,
        // while the aerosol lobe concentrates radiance close to the sun.
        double molecular = .75 * (1 + mu * mu);
        constexpr double g = .86;
        double h = 1 + g * g - 2 * g * mu;
        double aerosol = (1 - g * g) / (h * std::sqrt(h));
        double haze = std::exp(-8.4 * std::max(0., ray.y));
        Vec high = mix({.009, .013, .055}, {.026, .076, .22}, daylight);
        Vec low = mix({.16, .031, .071}, {.68, .21, .091}, daylight);
        Vec sky = mix(high, low, haze) * (.64 + .36 * molecular);
        Vec gold = beam * Vec{1., .69, .40};
        Vec scatter = gold * (.022 * aerosol + 1.6 * haze);
        Vec litCloud = Vec{.12, .055, .079} * ambient + gold * (.48 + .014 * aerosol);
        Vec color = mix(sky + scatter, litCloud, .62 * smooth(.42, .73, cloud));
        double disc = 1 - smooth(.00076, .00086, distance2);
        return color + beam * (disc * 24.);
    }
};

// The same travelling field is sampled at real water and reed coordinates.
// Wind heading and sun azimuth both measure degrees from +Z towards +X.
struct Breeze {
    double time, strength;
    bool coupled = false;
    Vec direction{1, 0, 0};
    double phase = 0;

    double gust(Vec p, double lag = 0) const {
        double d = dot(p, direction);
        double cross = p.x * direction.z - p.z * direction.x;
        double a = 2.5 * time - 1.15 * d - lag + phase;
        return .54 + .33 * std::sin(a) + .13 * std::sin(1.65 * a + .73 * cross);
    }

    Vec displacement(Vec root, double u, double height) const {
        return direction * (.18 * strength * height * u * u * gust(root, .9 * u));
    }

    double bend(double x, double u) const {
        double legacy = .45 + .40 * std::sin(2.5 * time - x - .9 * u)
                            + .15 * std::sin(4.2 * time + x);
        return .18 * strength * u * u * legacy;
    }
};

struct SceneState {
    FrameTime clock;
    Sunlight light;
    Breeze wind;

    SceneState(const Scenario& s, int frame, int fps, uint32_t seed, double strength)
        : clock(s, frame, fps), light(s, clock.simulation, seed),
          wind{clock.simulation * s.windRate, strength, s.coupled,
               {std::sin(s.windHeading * degree), 0, std::cos(s.windHeading * degree)},
               2 * pi * hash(seed + 983)} {}
};
} // namespace hamr
