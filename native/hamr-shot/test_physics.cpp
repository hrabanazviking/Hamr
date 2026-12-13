#include "lake.hpp"
#include <cassert>

using namespace hamr;

double squared(Vec v) { return dot(v, v); }

void sharedState() {
    Scenario s;
    s.coupled = true;
    SceneState start(s, 0, 24, 7, 1), later(s, 72, 24, 7, 1);
    s.sunRate = 0;
    SceneState windOnly(s, 72, 24, 7, 1);
    s.sunRate = -3;
    s.windRate = 0;
    SceneState sunOnly(s, 72, 24, 7, 1);
    Vec probe{-1.54, 0, 3.07};
    auto tip = [probe](const SceneState& a) { return a.wind.displacement(probe, 1, 1); };
    auto normal = [probe](const SceneState& a) { return Waves(a.wind, 7).normal(probe, .01); };
    assert(squared(tip(start) - tip(sunOnly)) == 0);
    assert(squared(normal(start) - normal(sunOnly)) == 0);
    assert(squared(normal(windOnly) - normal(later)) == 0);
    assert(squared(tip(windOnly) - tip(later)) == 0);
    assert(squared(tip(start) - tip(windOnly)) > 1e-5);
    assert(squared(normal(start) - normal(windOnly)) > 1e-5);
    assert(squared(later.wind.displacement(probe, 0, 1)) == 0);
    assert(squared(tip(later)) <= .18 * .18);
    // A crest travels 2.5 / 1.15 metres in one second along the wind vector.
    auto shifted = probe + start.wind.direction * (2.5 / 1.15 * 3);
    assert(std::abs(start.wind.gust(probe) - later.wind.gust(shifted)) < 1e-12);
    assert(squared(start.light.direction - windOnly.light.direction) == 0);
    assert(squared(later.light.direct - sunOnly.light.direct) == 0);
    assert(start.light.direct.x > .5 && later.light.direct.x < .1);
    assert(start.light.beam.z / start.light.beam.x > later.light.beam.z / later.light.beam.x);
    Lake a(7, start), b(7, sunOnly), c(7, windOnly);
    Vec column{-2.55, 0, 20};
    assert(a.shadow(column) > .95 && b.shadow(column) < .05);
    assert(a.shadow(column) == c.shadow(column));
    Vec ray = unit({.5, .3, 1});
    assert(squared(a.landscape(ray) - c.landscape(ray)) == 0);
    assert(squared(a.landscape(ray) - b.landscape(ray)) > 1e-4);
    Camera camera(Shot{}, 0);
    Vec paint = unit(Vec{-2.22, 2, 23} - camera.eye);
    assert(squared(a.shade(camera, paint) - b.shade(camera, paint)) > 1e-5);
    assert(squared(a.shade(camera, paint) - c.shade(camera, paint)) == 0);
    // The reflected solar disc on calm water must leave its original pixel.
    Vec d = start.light.direction;
    Vec specular{d.x, -d.y, d.z};
    Lake noon(7, SceneState(s, 0, 24, 7, 0)), dusk(7, SceneState(s, 72, 24, 7, 0));
    assert(noon.shade(camera, specular).x > dusk.shade(camera, specular).x + 1);
}

int main() {
    sharedState();
    // Air to water at normal incidence, oblique and grazing angles.
    assert(std::abs(fresnel(1) - .02037318784) < 1e-10);
    assert(fresnel(1) < fresnel(.5) && fresnel(.5) < fresnel(.1));
    assert(fresnel(.1) < fresnel(0) && fresnel(0) == 1);

    for (int index = 0; index < 96; ++index) {
        Breeze wind{index / 24., 2.};
        assert(wind.bend(2., 0.) == 0.);
        assert(std::abs(wind.bend(2., .01)) <= .36 * .01 * .01);
        assert(std::abs(wind.bend(2., 1.)) <= .36);
        Vec n = Waves(wind, 7).normal({-.5, 0, 4}, .02);
        assert(std::abs(dot(n, n) - 1) < 1e-12 && n.y > 0);
    }

    // A level surface, independent of time. Scale and angular projection
    // must agree for the stems and the primary rays behind them.
    Vec flat = Waves({2., 0.}, 7).normal({1, 0, 2}, .001);
    assert(flat.x == 0 && flat.z == 0 && flat.y == 1);
    Shot shot;
    shot.camera = "drift";
    shot.yaw = 12;
    Camera camera(shot, 1.25);
    Vec point{-1.5, 1., 4.};
    Vec pixel = camera.project(point);
    Vec ray = camera.ray(pixel.x, pixel.y);
    assert(dot(ray, unit(point - camera.eye)) > 1 - 1e-12);
}
