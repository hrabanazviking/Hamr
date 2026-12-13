#pragma once

#include "motion.hpp"
#include <optional>

namespace hamr {
inline double fresnel(double cosine) {
    constexpr double r = (1.333 - 1) / (1.333 + 1);
    double x = 1 - saturate(cosine);
    return r * r + (1 - r * r) * x * x * x * x * x;
}

// Sun and landscape are distant radiance, shared by primary and reflected rays.
// Keep the skyline fixed in world space even during a camera move.
struct Lake {
    uint32_t seed;
    std::optional<Sunlight> light;
    Waves waves;
    Lake(uint32_t seed, const SceneState& state)
        : seed(seed), waves(state.wind, seed) {
        if (state.wind.coupled) light = state.light;
    }

    Vec sky(Vec ray, double x) const {
        double y = ray.y;
        // Wispy, vertically compressed layers catching the low sun.
        double u = x * 6, v = y * 43 + .95 * std::sin(4 * x);
        double cloud = .53 * noise(u, v, seed) + .26 * noise(u * 2, v * 2, seed + 2)
                     + .14 * noise(u * 5, v * 5, seed + 4)
                     + .07 * noise(u * 13, v * 13, seed + 6);
        if (light) return light->sky(ray, cloud);
        Vec sun = unit({.204, .126, 1});
        double angle2 = std::max(0., 2 - 2 * dot(sun, ray));
        double aureole = 1 / (1 + angle2 * 110);
        Vec base = mix({1.9, .55, .17}, {.38, .125, .215}, smooth(0, .22, y));
        base = mix(base, {.028, .046, .138}, smooth(.12, .34, y));
        base = base + Vec{2.5, 1.32, .32} * aureole;
        Vec tint = mix({1.1, .26, .086}, {.11, .064, .16}, smooth(.11, .36, y));
        tint = tint + Vec{2.8, .84, .20} * aureole;
        base = mix(base, tint, .74 * smooth(.41, .7, cloud));
        // The disc is deliberately enlarged for this stylized establishing shot.
        double disc = 1 - smooth(.0011, .00128, angle2);
        return base + Vec{7., 5.5, 2.9} * disc + Vec{3., 1.6, .36} * (aureole * aureole);
    }

    Vec landscape(Vec ray) const {
        double x = std::atan2(ray.x, ray.z);
        double y = std::max(0., ray.y);
        if (y > .25) return sky(ray, x);
        double glow = 1 / (1 + 17 * (x - .201) * (x - .201));
        // Nested headlands recede into sunlit mist. Fine tree tips on the near bank.
        for (unsigned i = 0; i < 4; ++i) {
            double h = ridgeHeight(x, glow, i, seed);
            if (y < h || (y <= 0 && i == 3)) {
                Vec colors[] = {{.018, .023, .056}, {.056, .044, .092},
                                {.126, .068, .109}, {.29, .107, .118}};
                double mist = std::exp(-20 * std::max(0., y));
                if (light) {
                    // Keep terrain fixed while moving the sunward haze.
                    double delta = x - light->azimuth;
                    double forward = 1 / (1 + 17 * delta * delta);
                    Vec indirect = colors[i] * light->ambient;
                    return indirect + light->beam * ((.04 + .13 * i) * forward
                           + (.024 + .34 * forward) * mist);
                }
                return colors[i] + Vec{1., .34, .108} *
                    ((.038 + .09 * i) * glow + (.025 + .27 * glow) * mist);
            }
        }
        return sky(ray, x);
    }

    // A small vermilion gate in the shallows. Analytic relief on a vertical plane,
    // with rounded posts, curved lintel and a hanging rope. Test both ray paths.
    Vec gate(Vec origin, Vec ray, Vec background) const {
        if (ray.z < .01 || origin.z > 23) return background;
        Vec p = origin + ray * ((23 - origin.z) / ray.z);
        double x = p.x + 4.35, ax = std::abs(x), y = p.y;
        if (y < 0 || y > 5.2 || ax > 3.85) return background;
        Vec red{.224, .02, .009}, ink{.011, .008, .023}, edge{1.25, .37, .057};
        if (light) {
            red = red * (light->ambient * .52 + light->direct * .64);
            edge = light->direct * Vec{1.7, .85, .21} + light->ambient * .05;
            ink = ink * light->ambient;
        }
        double arch = y - .027 * ax * ax;
        if (ax < 3.8 && arch > 4.5 && arch < 4.73)
            return arch > 4.69 ? edge : ink;
        if (ax < 3.63 && arch > 4.29 && arch <= 4.5) return red * .66;
        double post = ax - (2.25 - .055 * y);
        if (y < 4.49 && std::abs(post) < (y < .71 ? .28 : .206)) {
            if (y < .71 || y > 4.16) return ink;
            if (y < .76 || y > 4.095) return edge * .48;
            double side = (x < 0 ? -post : post) / .206;
            if (light) {
                Vec normal{side, 0, -std::sqrt(std::max(0., 1 - side * side))};
                double diffuse = saturate(dot(normal, light->direction));
                return red * (.49 + .27 * side * light->direction.x)
                     + edge * (2.1 * diffuse);
            }
            return mix(red * (.32 + .5 * smooth(-1, .75, side)), edge, smooth(.84, 1, side));
        }
        if (ax < 3.03 && y > 3.52 && y < 3.75) return y > 3.71 ? edge : red;
        if (ax < .273 && y > 3.57 && y < 4.4) {
            double motif = std::abs(y - 4.01) + 1.6 * ax;
            if (motif < .17 && motif > .06) return edge * .5;
            return ax > .23 ? red : ink;
        }
        double rope = y - (2.88 + .092 * x * x);
        if (ax < 2.1 && (std::abs(rope) < .031 ||
            (rope < 0 && rope > -.24 && std::abs(std::remainder(x, .69)) < .044)))
            return ink;
        return background;
    }

    // Cast from the mean water plane towards the light. Broaden the projected
    // posts and beams with distance to approximate a finite sun. No rope shadow.
    double shadow(Vec p) const {
        if (!light || light->direction.y <= 0 || std::abs(light->direction.z) < .001)
            return 0;
        double t = (23 - p.z) / light->direction.z;
        if (t <= 0) return 0;
        Vec hit = p + light->direction * t;
        double x = std::abs(hit.x + 4.35), y = hit.y;
        if (x > 4.5 || y > 6) return 0;
        double blur = .018 + .008 * t;
        auto mask = [blur](double distance) { return 1 - smooth(-blur, blur, distance); };
        double post = std::max(std::abs(x - 2.25 + .055 * y) - .21, y - 4.49);
        double roof = std::max(std::abs(y - .027 * x * x - 4.51) - .22, x - 3.8);
        double crossbar = std::max(std::abs(y - 3.635) - .115, x - 3.03);
        return mask(std::min({post, roof, crossbar}));
    }

    Vec shade(const Camera& cam, Vec ray) const {
        if (ray.y >= -.006)
            return gate(cam.eye, ray, landscape(ray));
        double distance = -cam.eye.y / ray.y;
        Vec p = cam.eye + ray * distance;
        // Approximate the projected half-pixel in metres. Broad ripples persist
        // beyond the capillary detail, which would alias close to the horizon.
        double footprint = .26 * distance / (-ray.y * cam.focal);
        Vec n = waves.normal(p, footprint);
        double cosine = saturate(-dot(ray, n));
        Vec reflection = ray + n * (2 * cosine);
        Vec incoming = gate(p, reflection, landscape(reflection));
        Vec body = mix({.003, .069, .09}, {.028, .064, .117}, smooth(3, 18, distance));
        if (light) {
            double visibility = 1 - shadow(p);
            double incidence = saturate(dot(n, light->direction));
            body = body * (light->ambient * .52 + light->direct * (3.5 * incidence * visibility));
            // A rough unresolved lobe around the reflected sun complements
            // the resolved disc already sampled along the reflection ray.
            double alignment = saturate(dot(reflection, light->direction));
            incoming = incoming + light->direct * (visibility * 1.8 * std::pow(alignment, 610.));
        }
        Vec water = mix(body, incoming, fresnel(cosine));
        // Blend into the thin band of luminous haze across the far waterline.
        if (distance > 58)
            water = mix(water, landscape({ray.x, 0, ray.z}), smooth(58, 192, distance));
        return p.z >= 23 ? gate(cam.eye, ray, water) : water;
    }
};
} // namespace hamr
