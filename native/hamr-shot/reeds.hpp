#pragma once

#include "motion.hpp"
#include <vector>

namespace hamr {
// Subpixel coverage for slender tapered strokes, composited in linear light.
// A projected point stores screen x/y and the scale in pixels per metre.
struct Bank {
    const Shot& shot;
    const Camera& camera;
    const SceneState& scene;
    std::vector<Vec>& film;

    void stroke(Vec a, Vec b, double r1, double r2, Vec color, double opacity = 1) {
        double dx = b.x - a.x, dy = b.y - a.y;
        double length2 = dx * dx + dy * dy + 1e-10;
        double pad = 1 + std::max(r1, r2);
        int x0 = std::max(0, int(std::min(a.x, b.x) - pad));
        int y0 = std::max(0, int(std::min(a.y, b.y) - pad));
        int x1 = std::min(shot.width, int(std::max(a.x, b.x) + pad + 1));
        int y1 = std::min(shot.height, int(std::max(a.y, b.y) + pad + 1));
        for (int y = y0; y < y1; ++y) {
            for (int x = x0; x < x1; ++x) {
                double u = x + .5 - a.x, v = y + .5 - a.y;
                double t = saturate((dx * u + dy * v) / length2);
                u -= t * dx;
                v -= t * dy;
                double r = r1 + (r2 - r1) * t;
                double coverage = saturate(.5 + r - std::sqrt(u * u + v * v));
                Vec& pixel = film[y * shot.width + x];
                pixel = mix(pixel, color, coverage * std::min(1., 2 * r) * opacity);
            }
        }
    }

    void clump(Vec anchor, double height, int count, uint32_t id) {
        const auto& breeze = scene.wind;
        for (int i = 0; i < count; ++i) {
            uint32_t key = shot.seed + id * 13007 + i * 127;
            auto rand = [&](int n) { return hash(key + n); };
            Vec root = anchor + Vec{.66 * (rand(0) - .5), 0, .25 * (rand(1) - .5)};
            bool plume = (i % 9 == 0);
            double h = height * (plume ? .86 + .24 * rand(2) : .23 + .64 * rand(2));
            double lean = (rand(3) - .5) * (plume ? .51 : 1.2);
            double sag = plume ? .1 : .35 + .36 * rand(4);
            auto stem = [&](double u) {
                double bend = lean * u * (u + .17);
                if (!breeze.coupled) bend += breeze.bend(root.x + rand(5), u);
                Vec point = root + Vec{h * bend, h * u * (1 - sag * u * u),
                                       h * (rand(6) - .5) * .25 * u};
                return breeze.coupled ? point + breeze.displacement(root, u, h) : point;
            };
            double light = rand(7);
            Vec shade = mix({.003, .003, .011}, {.024, .027, .029}, light);
            Vec rim{1, 1, 1};
            if (breeze.coupled) {
                rim = scene.light.direct * 1.15 + scene.light.beam * .25 + scene.light.ambient * .12;
                shade = shade * scene.light.ambient;
            }
            Vec a = camera.project(root);
            // A short contact reflection where each stalk meets the shallows.
            Vec mirrored = stem(.23);
            mirrored.y *= -1;
            stroke(a, camera.project(mirrored), .013 * a.z, 0, shade, .45);
            for (int j = 1; j <= 12; ++j) {
                double u = j / 12.;
                Vec b = camera.project(stem(u));
                auto radius = [&](double t) {
                    return a.z * (plume ? .004 : .014 * (1 - t) * (.7 + .3 * light));
                };
                Vec color = shade + Vec{.23, .089, .018} * rim * (u * u * std::pow(light, 5));
                stroke(a, b, radius((j - 1) / 12.), radius(u), color);
                a = b;
            }
            if (!plume) continue;
            // Feathered seed heads catch transmitted light along one edge.
            Vec gold = mix({.21, .078, .024}, {.94, .47, .12}, light * light) * rim;
            for (int j = 0; j < 38; ++j) {
                double f = j / 38.;
                double u = .81 + .19 * f;
                double side = j % 2 ? 1 : -1;
                double spread = (.009 + .044 * rand(8 + j)) * h * (1 - f * f);
                Vec base = camera.project(stem(u));
                Vec tuft = stem(u + .023 + .058 * rand(71 + j));
                Vec tip = camera.project(tuft + Vec{side * spread, 0, 0});
                stroke(base, tip, .0035 * base.z, .00045 * base.z, gold, .78);
            }
        }
    }

    void draw() {
        clump({-2.05, 0, 4.75}, .83, 43, 1);
        clump({2.45, 0, 4.7}, 1.20, 47, 2);
        clump({-1.54, 0, 3.07}, 1.34, 81, 3);
        clump({1.47, 0, 2.7}, .95, 74, 4);
        clump({-1.09, 0, 2.19}, .89, 43, 5);
    }
};
} // namespace hamr
