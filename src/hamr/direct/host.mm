// Direct Metal rendering. Only the trusted, bundled Metal source belongs here.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <MetalPerformanceShaders/MetalPerformanceShaders.h>

#include <algorithm>
#include <array>
#include <cfloat>
#include <cstdio>
#include <filesystem>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

namespace fs = std::filesystem;
using Row = std::array<float, 512>;  // constant float4[128] at buffer(0)
static_assert(sizeof(Row) == 2048);

static void require(bool ok, NSString *message, NSError *error = nil) {
    if (!ok) {
        if (error) message = [message stringByAppendingFormat:@": %@", error.localizedDescription];
        throw std::runtime_error(message.UTF8String);
    }
}

static double number(id n, double low, double high, NSString *name, bool integer = false) {
    auto msg = [@"invalid " stringByAppendingString:name];
    require([n isKindOfClass:NSNumber.class] &&
            CFGetTypeID((__bridge CFTypeRef)n) != CFBooleanGetTypeID(), msg);
    double value = [n doubleValue];
    require(low <= value && value <= high, msg);
    if (integer) require(!CFNumberIsFloatType((__bridge CFNumberRef)n), msg);
    return value;
}

static NSData *readFile(const fs::path &p, size_t limit) {
    require(fs::is_regular_file(p) && fs::file_size(p) <= limit, @"invalid input file or size");
    NSError *error = nil;
    NSData *data = [NSData dataWithContentsOfFile:@(p.c_str()) options:0 error:&error];
    require(data != nil && data.length <= limit, @"cannot read input", error);
    return data;
}

struct Job {
    int width, height, fps, start, count;
    float sigma;
    std::vector<Row> rows;

    explicit Job(const fs::path &path) {
        NSError *error = nil;
        NSDictionary *p = [NSJSONSerialization JSONObjectWithData:readFile(path, 16 << 20)
                                                          options:0 error:&error];
        require([p isKindOfClass:NSDictionary.class] && p.count == 7, @"invalid params JSON", error);
        width = number(p[@"width"], 64, 3840, @"width", true);
        height = number(p[@"height"], 64, 3840, @"height", true);
        require(width * height <= 2073600, @"pixel limit exceeded");
        fps = number(p[@"fps"], 1, 60, @"fps", true);
        start = number(p[@"start"], 0, 86399, @"start", true);
        count = number(p[@"count"], 1, 600, @"count", true);
        require(start + count <= 86400, @"frame range exceeds limit");
        sigma = number(p[@"sigma"], .5, 24, @"sigma");
        NSArray *params = p[@"uniforms"];
        require([params isKindOfClass:NSArray.class] && params.count == size_t(count),
                @"expected one uniforms row per frame");
        rows.resize(count);
        for (int i = 0; i < count; ++i) {
            NSArray *row = params[i];
            require([row isKindOfClass:NSArray.class] && row.count == rows[i].size(),
                    @"expected 512 floats per uniforms row");
            for (size_t j = 0; j < row.count; ++j)
                rows[i][j] = number(row[j], -FLT_MAX, FLT_MAX, @"uniform");
        }
    }
};

using Texture = id<MTLTexture>;
using Pipeline = id<MTLComputePipelineState>;
using Command = id<MTLCommandBuffer>;

static double complete(Command cmd) {
    [cmd commit];
    [cmd waitUntilCompleted];
    require(cmd.status == MTLCommandBufferStatusCompleted, @"Metal command failed", cmd.error);
    return (cmd.GPUEndTime - cmd.GPUStartTime) * 1000;
}

struct Renderer {
    id<MTLDevice> device = MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue> queue;
    NSMutableDictionary *report;

    Texture texture(int w, int h, MTLPixelFormat format, bool shared) {
        auto desc = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
                                              width:w height:h mipmapped:NO];
        desc.storageMode = shared ? MTLStorageModeShared : MTLStorageModePrivate;
        desc.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
        auto image = [device newTextureWithDescriptor:desc];
        require(image != nil, @"Metal texture allocation failed");
        return image;
    }

    Renderer() {
        require(device != nil, @"No Metal GPU available. Check local GPU access.");
        require(device.hasUnifiedMemory && MPSSupportsMTLDevice(device),
                @"Metal GPU requires unified memory and Metal Performance Shaders");
        queue = [device newCommandQueue];
        require(queue != nil, @"Metal command queue unavailable");

        // Measure diffusion of an isolated unit impulse independently of scene brightness.
        auto src = texture(16, 16, MTLPixelFormatRGBA16Float, true);
        auto dst = texture(16, 16, MTLPixelFormatRGBA16Float, true);
        _Float16 values[16][16][4]{};
        values[8][8][0] = 1;
        auto region = MTLRegionMake2D(0, 0, 16, 16);
        [src replaceRegion:region mipmapLevel:0 withBytes:values bytesPerRow:sizeof(values[0])];
        auto gaussian = [[MPSImageGaussianBlur alloc] initWithDevice:device sigma:1];
        auto cmd = [queue commandBuffer];
        require(gaussian && cmd, @"MPS probe unavailable");
        [gaussian encodeToCommandBuffer:cmd sourceTexture:src destinationTexture:dst];
        double ms = complete(cmd);
        [dst getBytes:values bytesPerRow:sizeof(values[0]) fromRegion:region mipmapLevel:0];
        float center = values[8][8][0], neighbor = values[8][9][0];
        require(center < 1 && center > neighbor && neighbor > 0 && values[0][0][0] == 0,
                @"MPS Gaussian impulse readback failed");
        report = [@{@"device": device.name, @"mps": @YES, @"frames": @0, @"gpu_ms": @(ms),
                    @"command_status": @"completed", @"probe_gpu_ms": @(ms),
                    @"mps_center": @(center), @"mps_neighbor": @(neighbor)} mutableCopy];
    }

    Pipeline compile(id<MTLLibrary> library, NSString *entry) {
        auto function = [library newFunctionWithName:entry];
        require(function != nil, [@"missing kernel " stringByAppendingString:entry]);
        NSError *error = nil;
        auto pipeline = [device newComputePipelineStateWithFunction:function error:&error];
        require(pipeline != nil, @"Metal pipeline creation failed", error);
        return pipeline;
    }

    static void dispatch(Command cmd, Pipeline pipeline, const Row &row,
                         Texture a, Texture b, Texture c = nil) {
        auto enc = [cmd computeCommandEncoder];
        require(enc != nil, @"Metal encoder creation failed");
        [enc setComputePipelineState:pipeline];
        [enc setBytes:row.data() length:sizeof(row) atIndex:0];
        [enc setTexture:a atIndex:0];
        [enc setTexture:b atIndex:1];
        if (c) [enc setTexture:c atIndex:2];
        NSUInteger w = pipeline.threadExecutionWidth;
        NSUInteger h = std::min<NSUInteger>(8, pipeline.maxTotalThreadsPerThreadgroup / w);
        [enc dispatchThreads:MTLSizeMake(a.width, a.height, 1)
              threadsPerThreadgroup:MTLSizeMake(w, h, 1)];
        [enc endEncoding];
    }

    void render(const Job &j, NSData *source, const fs::path &out) {
        NSString *text = [[NSString alloc] initWithData:source encoding:NSUTF8StringEncoding];
        require(text.length > 0, @"expected UTF-8 Metal source");
        NSError *error = nil;
        auto library = [device newLibraryWithSource:text options:nil error:&error];
        require(library != nil, @"MSL compilation failed", error);
        auto trace = compile(library, @"traceScene");
        auto finish = compile(library, @"finishScene");
        auto hdr = texture(j.width, j.height, MTLPixelFormatRGBA16Float, false);
        auto bright = texture(j.width, j.height, MTLPixelFormatRGBA16Float, false);
        auto blurred = texture(j.width, j.height, MTLPixelFormatRGBA16Float, false);
        auto result = texture(j.width, j.height, MTLPixelFormatRGBA8Unorm, true);
        auto blur = [[MPSImageGaussianBlur alloc] initWithDevice:device sigma:j.sigma];
        require(blur != nil, @"MPSImageGaussianBlur unavailable");
        blur.edgeMode = MPSImageEdgeModeClamp;
        std::vector<uint8_t> rgba(j.width * j.height * 4);
        std::vector<uint8_t> rgb(j.width * j.height * 3);
        require(fs::create_directory(out), @"output directory must be new");
        double total = 0;
        for (int i = 0; i < j.count; ++i) @autoreleasepool {
            auto cmd = [queue commandBuffer];
            require(cmd != nil, @"Metal command creation failed");
            dispatch(cmd, trace, j.rows[i], hdr, bright);
            [blur encodeToCommandBuffer:cmd sourceTexture:bright destinationTexture:blurred];
            dispatch(cmd, finish, j.rows[i], hdr, blurred, result);
            total += complete(cmd);
            [result getBytes:rgba.data() bytesPerRow:j.width * 4
                  fromRegion:MTLRegionMake2D(0, 0, j.width, j.height) mipmapLevel:0];
            for (size_t k = 0; k < rgb.size() / 3; ++k)
                std::copy_n(&rgba[4 * k], 3, &rgb[3 * k]);
            char name[32];
            std::snprintf(name, sizeof(name), "frame-%06d.ppm", j.start + i);
            auto path = out / name;
            auto f = std::fopen(path.c_str(), "wbx");
            require(f != nullptr, @"cannot create frame");
            bool ok = std::fprintf(f, "P6\n%d %d\n255\n", j.width, j.height) > 0 &&
                      std::fwrite(rgb.data(), 1, rgb.size(), f) == rgb.size();
            if (std::fclose(f) || !ok) {
                std::remove(path.c_str());
                throw std::runtime_error("frame write failed");
            }
        }
        report[@"frames"] = @(j.count);
        report[@"gpu_ms"] = @(total);
        report[@"sigma"] = @(j.sigma);
    }
};

int main(int argc, char **argv) {
    @autoreleasepool {
        try {
            NSMutableDictionary *report;
            if (argc == 2 && std::string(argv[1]) == "--probe") {
                report = Renderer().report;
            } else {
                std::map<std::string, fs::path> args;
                for (int i = 1; i + 1 < argc; i += 2) args.emplace(argv[i], argv[i+1]);
                require(argc == 7 && !args["--shader"].empty() && !args["--params"].empty()
                        && !args["--out"].empty(), @"use --probe or --shader FILE --params FILE --out FRESH_DIR");
                Job job(args["--params"]);
                auto source = readFile(args["--shader"], 4 << 20);
                require(!fs::exists(args["--out"]), @"output directory must be new");
                Renderer gpu;
                gpu.render(job, source, args["--out"]);
                report = gpu.report;
            }
            auto json = [NSJSONSerialization dataWithJSONObject:report options:0 error:nil];
            require(json != nil, @"cannot serialize report");
            std::fwrite(json.bytes, 1, json.length, stdout);
            std::puts("");
            return 0;
        } catch (const std::exception &e) {
            std::fprintf(stderr, "direct: %s\n", e.what());
            return 1;
        }
    }
}
