// Standalone raster consumer of the evaluated portrait stream. No image inputs.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <stdexcept>

static double now() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}
static void need(bool ok, NSString *msg, NSError *err = nil) {
    if (!ok) throw std::runtime_error((err ? [msg stringByAppendingString:err.localizedDescription] : msg).UTF8String);
}
struct Camera { float rows[16]; uint32_t mask; uint32_t pad[3]; };
static id<MTLTexture> texture(id<MTLDevice> gpu, int w,int h,int count,bool depth) {
    auto format=depth ? MTLPixelFormatDepth32Float : MTLPixelFormatRGBA8Unorm_sRGB;
    auto t=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:w height:h mipmapped:NO];
    t.usage=MTLTextureUsageRenderTarget;
    t.storageMode=(count>1 || depth) ? MTLStorageModePrivate : MTLStorageModeShared;
    t.sampleCount=count;
    if(count>1) t.textureType=MTLTextureType2DMultisample;
    auto tex=[gpu newTextureWithDescriptor:t];
    need(tex!=nil,@"texture allocation failed");
    return tex;
}
int main(int argc,char **argv) {
    @autoreleasepool { try {
        need(argc==3,@"shader and job needed");
        auto base=[NSString stringWithUTF8String:argv[2]];
        auto dest=[base stringByAppendingPathComponent:@"metal"];
        NSError *err=nil;
        auto file=[NSData dataWithContentsOfFile:[base stringByAppendingPathComponent:@"geometry.json"]];
        NSArray *frames=[NSJSONSerialization JSONObjectWithData:file options:0 error:&err][@"frames"];
        need(frames.count>0 && frames.count<=48,@"invalid frame count",err);
        id<MTLDevice> gpu=MTLCreateSystemDefaultDevice();
        need(gpu && [gpu supportsTextureSampleCount:4],@"Metal 4x MSAA unavailable");
        auto queue=[gpu newCommandQueue];
        auto shader=[NSString stringWithContentsOfFile:[NSString stringWithUTF8String:argv[1]] encoding:NSUTF8StringEncoding error:&err];
        need(shader!=nil,@"missing shader",err);
        auto lib=[gpu newLibraryWithSource:shader options:nil error:&err];
        need(lib!=nil,@"MSL compile: ",err);
        id<MTLRenderPipelineState> pipe[2];
        for(int i=0;i<2;i++){
            auto p=[MTLRenderPipelineDescriptor new];
            p.vertexFunction=[lib newFunctionWithName:@"evaluated"];
            p.fragmentFunction=[lib newFunctionWithName:@"surface"];
            p.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm_sRGB;
            p.depthAttachmentPixelFormat=MTLPixelFormatDepth32Float;
            p.rasterSampleCount=i ? 1 : 4;
            pipe[i]=[gpu newRenderPipelineStateWithDescriptor:p error:&err];
            need(pipe[i]!=nil,@"pipeline: ",err);
        }
        auto depth=[MTLDepthStencilDescriptor new];
        depth.depthCompareFunction=MTLCompareFunctionLess;depth.depthWriteEnabled=YES;
        auto state=[gpu newDepthStencilStateWithDescriptor:depth];
        auto proof=[NSMutableArray array];
        for(int i=0;i<(int)frames.count;i++) @autoreleasepool {
            double started=now();
            auto path=[base stringByAppendingFormat:@"/%03d.bin",i];
            NSData *d=[NSData dataWithContentsOfFile:path options:NSDataReadingMappedIfSafe error:&err];
            need(d.length>80,@"short frame",err);
            uint32_t header[4];memcpy(header,d.bytes,16);
            unsigned w=header[0],h=header[1],n=header[2],t=header[3];
            need(w>=64 && w<=2048 && h>=64 && h<=2048 && n>0 && n<=2500000 && t>0 && t<=1500000,@"frame limits");
            need(d.length==80+12*n+112*t,@"incorrect stream length");
            const auto ptr=(const uint8_t*)d.bytes;
            Camera cam={};memcpy(cam.rows,ptr+16,64);
            const auto ix=(const uint32_t*)(ptr+80+12*n);
            for(unsigned j=0;j<t;j++) need(ix[4*j]<n && ix[4*j+1]<n && ix[4*j+2]<n && ix[4*j+3]<224,@"index out of bounds");
            auto stream=[gpu newBufferWithBytes:d.bytes length:d.length options:MTLResourceStorageModeShared];
            need(stream!=nil,@"vertex allocation");
            NSUInteger offsets[]={80,80+12*n,80+12*n+16*t,80+12*n+64*t};
            double loaded=now(),gpuMs=0,drawMs=0,seconds=0;
            auto tex=texture(gpu,w,h,1,false);
            for(unsigned mask=0;mask<=(unsigned)[frames[i][@"shot"][@"ids"] boolValue];mask++){
                cam.mask=mask;
                int count=mask ? 1 : 4;
                auto pass=[MTLRenderPassDescriptor renderPassDescriptor];
                auto c=pass.colorAttachments[0];
                c.texture=mask ? tex : texture(gpu,w,h,count,false);
                if(!mask)c.resolveTexture=tex;
                c.loadAction=MTLLoadActionClear;
                c.clearColor=mask ? MTLClearColorMake(0,0,0,1) : MTLClearColorMake(.043,.032,.088,1);
                c.storeAction=mask ? MTLStoreActionStore : MTLStoreActionMultisampleResolve;
                pass.depthAttachment.texture=texture(gpu,w,h,count,true);
                pass.depthAttachment.loadAction=MTLLoadActionClear;
                pass.depthAttachment.storeAction=MTLStoreActionDontCare;
                pass.depthAttachment.clearDepth=1;
                auto cmd=[queue commandBuffer];
                auto enc=[cmd renderCommandEncoderWithDescriptor:pass];
                [enc setRenderPipelineState:pipe[mask]];
                [enc setDepthStencilState:state];
                [enc setCullMode:MTLCullModeNone];
                for(int j=0;j<4;j++)[enc setVertexBuffer:stream offset:offsets[j] atIndex:j];
                [enc setVertexBytes:&cam length:sizeof(cam) atIndex:4];
                [enc setFragmentBytes:&cam length:sizeof(cam) atIndex:4];
                [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:t*3];
                [enc endEncoding];[cmd commit];[cmd waitUntilCompleted];
                need(cmd.status==MTLCommandBufferStatusCompleted,@"Metal failed: ",cmd.error);
                if(!mask){
                    gpuMs=(cmd.GPUEndTime-cmd.GPUStartTime)*1000.0;
                    drawMs=(now()-loaded)*1000.0;
                    need(gpuMs>0 && isfinite(gpuMs),@"missing command timer");
                }
                auto bytes=[NSMutableData dataWithLength:w*h*4];
                [tex getBytes:bytes.mutableBytes bytesPerRow:w*4 fromRegion:MTLRegionMake2D(0,0,w,h) mipmapLevel:0];
                auto out=[dest stringByAppendingFormat:@"/%03d%@.rgba",i,mask?@"-id":@""];
                need([bytes writeToFile:out options:NSDataWritingWithoutOverwriting error:&err],@"write pixels",err);
                if(!mask)seconds=now()-loaded;
            }
            [proof addObject:@{@"index":@(i),@"status":@"completed",@"gpu_ms":@(gpuMs),@"submit_to_finish_ms":@(drawMs),@"seconds":@(seconds),@"load_s":@(loaded-started),@"mask_s":@(now()-loaded-seconds),@"triangles":@(t)}];
        }
        auto report=@{@"device":gpu.name,@"engine":@"metal",@"frames":proof,@"samples":@4,@"registry":@(gpu.registryID)};
        auto json=[NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted error:&err];
        need([json writeToFile:[dest stringByAppendingPathComponent:@"proof.json"] options:NSDataWritingWithoutOverwriting error:&err],@"write evidence",err);
        return 0;
    } catch(const std::exception& e) {fprintf(stderr,"%s\n",e.what());return 1;}}
}
