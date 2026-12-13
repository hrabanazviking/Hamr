#include "lake.hpp"
#include "reeds.hpp"

#include <charconv>
#include <cstdio>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <set>
#include <stdexcept>
#include <unistd.h>

namespace fs = std::filesystem;
using namespace hamr;

namespace {
constexpr auto usage = R"(hamr-shot --out DIRECTORY [options]
  --width 640 --height 360    Even integers, 16..4096
  --fps 24                    Integer, 1..60
  --start 0 --count 1         Absolute frame number 0..999999, count 1..3600
  --seed 7                    Integer, 0..4294967295
  --camera locked             locked | drift | push
  --wind 1                    0..2 (0 is still)
  --yaw 0 --pitch -2 --fov 38 Degrees, [-20,20] [-10,10] [30,70] vertical
  --scenario lake-v1          lake-v1 (classic) | lake-v2 (shared state)
Only with --scenario lake-v2:
  --epoch 0 --sim-rate 1      Initial seconds [0,86400], scale [0,8]
  --sample-offset 0           Frame fraction [-0.5,0.5]
  --sun-altitude 13           Initial elevation [-6,78] degrees
  --sun-azimuth 8             Initial bearing [-180,180] degrees
  --sun-rate -3               Degrees per simulation second [-10,10]
  --wind-heading 65           Bearing [-180,180] degrees
  --wind-rate 1               Wind clock scale [0,4]
  --trace jsonl               Optional per-frame diagnostics to stdout
Writes frame-%06d.ppm starting at --start. Existing frames are never replaced.
)";

template <class T>
T number(const std::string& key, const std::string& value, T lo, T hi) {
    T n{};
    auto end = value.data() + value.size();
    auto r = std::from_chars(value.data(), end, n);
    if (r.ec != std::errc{} || r.ptr != end || !(lo <= n && n <= hi))
        throw std::invalid_argument("invalid value for " + key + ": " + value);
    return n;
}

Shot parse(int argc, char** argv, fs::path& out, bool& trace) {
    Shot s;
    Scenario& world = s.scenario;
    bool needsV2 = false;
    std::set<std::string> keys;
    for (int i = 1; i < argc; i += 2) {
        std::string key = argv[i];
        if (i + 1 == argc || !keys.insert(key).second)
            throw std::invalid_argument("missing value or duplicate option: " + key);
        std::string v = argv[i + 1];
        if (key == "--out" && v.rfind("--", 0) != 0) out = v;
        else if (key == "--width") s.width = number(key, v, 16, 4096);
        else if (key == "--height") s.height = number(key, v, 16, 4096);
        else if (key == "--fps") s.fps = number(key, v, 1, 60);
        else if (key == "--start") s.start = number(key, v, 0, 999999);
        else if (key == "--count") s.count = number(key, v, 1, 3600);
        else if (key == "--seed") s.seed = number<uint32_t>(key, v, 0, UINT32_MAX);
        else if (key == "--wind") s.wind = number(key, v, 0., 2.);
        else if (key == "--yaw") s.yaw = number(key, v, -20., 20.);
        else if (key == "--pitch") s.pitch = number(key, v, -10., 10.);
        else if (key == "--fov") s.fov = number(key, v, 30., 70.);
        else if (key == "--camera" && (v == "locked" || v == "drift" || v == "push"))
            s.camera = v;
        else if (key == "--scenario" && (v == "lake-v1" || v == "lake-v2"))
            world.coupled = v == "lake-v2";
        else {
            needsV2 = true;
            if (key == "--epoch") world.epoch = number(key, v, 0., 86400.);
            else if (key == "--sim-rate") world.simRate = number(key, v, 0., 8.);
            else if (key == "--sample-offset") world.sampleOffset = number(key, v, -.5, .5);
            else if (key == "--sun-altitude") world.altitude = number(key, v, -6., 78.);
            else if (key == "--sun-azimuth") world.azimuth = number(key, v, -180., 180.);
            else if (key == "--sun-rate") world.sunRate = number(key, v, -10., 10.);
            else if (key == "--wind-heading") world.windHeading = number(key, v, -180., 180.);
            else if (key == "--wind-rate") world.windRate = number(key, v, 0., 4.);
            else if (key == "--trace" && v == "jsonl") trace = true;
            else throw std::invalid_argument("unknown option or value: " + key + " " + v);
        }
    }
    if (needsV2 && !world.coupled)
        throw std::invalid_argument("scenario controls require --scenario lake-v2");
    if (out.empty()) throw std::invalid_argument("--out DIRECTORY required");
    if (s.width % 2 || s.height % 2) throw std::invalid_argument("dimensions must be even");
    if (s.start + s.count > 1000000) throw std::invalid_argument("last frame exceeds 999999");
    return s;
}

uint8_t display(double x) {
    // Filmic shoulder followed by approximate display gamma.
    double y = x * (2.51 * x + .03) / (x * (2.43 * x + .59) + .14);
    return uint8_t(255 * std::pow(saturate(y), 1 / 2.2) + .5);
}

std::vector<uint8_t> render(const Shot& s, const SceneState& scene, const Camera& camera,
                            const Lake& lake) {
    std::vector<Vec> film(s.width * s.height);
    for (int y = 0; y < s.height; ++y) {
        for (int x = 0; x < s.width; ++x) {
            Vec c{};
            // Stable subpixel positions for fine silhouettes and sun glitter.
            for (double v : {.25, .75})
                for (double u : {.25, .75})
                    c = c + lake.shade(camera, camera.ray(x + u, y + v));
            film[y * s.width + x] = c * .25;
        }
    }
    Bank{s, camera, scene, film}.draw();
    std::vector<uint8_t> rgb;
    rgb.reserve(film.size() * 3);
    for (auto c : film) {
        rgb.push_back(display(c.x));
        rgb.push_back(display(c.y));
        rgb.push_back(display(c.z));
    }
    return rgb;
}

void report(const SceneState& scene, const Camera& camera, const Lake& lake) {
    auto vector = [](Vec v) {
        std::cout << '[' << v.x << ',' << v.y << ',' << v.z << ']';
    };
    constexpr Vec point{-1.54, 0, 3.07};
    std::cout << std::setprecision(17) << R"({"scenario":"lake-v2","frame":)" << scene.clock.index
              << R"(,"sample_s":)" << scene.clock.sample
              << R"(,"simulation_s":)" << scene.clock.simulation
              << R"(,"altitude_deg":)" << scene.light.altitude
              << R"(,"post_shadow":)" << lake.shadow({-2.55, 0, 20});
    std::cout << R"(,"sun":)";
    vector(scene.light.direction);
    std::cout << R"(,"beam":)";
    vector(scene.light.beam);
    std::cout << R"(,"direct":)";
    vector(scene.light.direct);
    std::cout << R"(,"normal":)";
    vector(lake.waves.normal(point, .01));
    std::cout << R"(,"tip_m":)";
    vector(scene.wind.displacement(point, 1., 1.));
    std::cout << R"(,"eye_m":)";
    vector(camera.eye);
    std::cout << R"(,"bank_projection":)";
    vector(camera.project(point));
    std::cout << R"(,"gate_projection":)";
    vector(camera.project({-4.35, 4., 23}));
    std::cout << "}\n";
}

fs::path frame(const fs::path& out, int index) {
    char name[32];
    std::snprintf(name, sizeof(name), "frame-%06d.ppm", index);
    return out / name;
}

void publish(const fs::path& path, const Shot& s, const std::vector<uint8_t>& rgb) {
    // Publish each complete frame atomically. A competing writer can never
    // replace a frame between preflight and publication.
    auto temp = path.string() + ".part." + std::to_string(getpid());
    auto f = std::fopen(temp.c_str(), "wbx");
    if (!f) throw std::runtime_error("cannot create " + temp);
    bool ok = std::fprintf(f, "P6\n%d %d\n255\n", s.width, s.height) > 0 &&
              std::fwrite(rgb.data(), 1, rgb.size(), f) == rgb.size();
    if (std::fclose(f) || !ok) {
        std::remove(temp.c_str());
        throw std::runtime_error("failed to write " + temp);
    }
    std::error_code ec;
    fs::create_hard_link(temp, path, ec);
    fs::remove(temp);
    if (ec) throw fs::filesystem_error("cannot publish", path, ec);
}
} // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 2 && std::string(argv[1]) == "--help") {
            std::cout << usage;
            return 0;
        }
        fs::path out;
        bool trace = false;
        Shot s = parse(argc, argv, out, trace);
        fs::create_directories(out);
        if (fs::is_symlink(out)) throw std::invalid_argument("symlink output directory");
        int end = s.start + s.count;
        for (int i = s.start; i < end; ++i) {
            auto path = frame(out, i);
            if (fs::exists(fs::symlink_status(path)))
                throw std::runtime_error("frame already exists: " + path.string());
        }
        std::error_code ec;
        auto free = fs::space(out, ec).available;
        auto needed = (3ull * s.width * s.height + 32) * s.count;
        if (!ec && free < needed) throw std::runtime_error("insufficient space for sequence");
        for (int i = s.start; i < end; ++i) {
            const SceneState scene(s.scenario, i, s.fps, s.seed, s.wind);
            const Camera camera(s, scene.clock.sample);
            const Lake lake(s.seed, scene);
            publish(frame(out, i), s, render(s, scene, camera, lake));
            if (trace) report(scene, camera, lake);
        }
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "hamr-shot: " << e.what() << "\n";
        return 1;
    }
}
