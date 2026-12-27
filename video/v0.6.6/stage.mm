// Light Ring. Offscreen Apple Metal studio using the released assembly triangles.
// No window, web service, plug-in, image assets or display capture is used.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <cmath>
#include <cstring>
#include <algorithm>
#include <simd/simd.h>
#include <vector>
#include <unordered_map>

using XYZ = simd_float3;
using V4 = simd_float4;
struct Vertex {
    V4 p, n;
};
struct Key {
    float x, y, z;
    bool operator==(const Key &b) const { return x == b.x && y == b.y && z == b.z; }
};
struct Hash {
    size_t operator()(const Key &p) const {
        return std::hash<float>{}(p.x) ^ std::hash<float>{}(p.y) * 13 ^ std::hash<float>{}(p.z) * 1777;
    }
};
struct Mesh {
    id<MTLBuffer> vertices, indices;
    uint32_t size;
};
static std::vector<Mesh> models;
static id<MTLDevice> device;
static id<MTLCommandQueue> queue;
static id<MTLRenderPipelineState> primary, depthAtlasPipe;
static id<MTLDepthStencilState> depthState;
static id<MTLComputePipelineState> background, reduce, film;
static id<MTLTexture> beauty, depth, depthAtlas, reflection, mirrorDepth, source, mapPCB[2], target, hdr,
    glow[6];
static int W, H, S;
static int LIGHT_MAP = 320;
static const int MAT = 24, VIEW = 64;

using Tex = id<MTLTexture>;
static Tex tex(MTLPixelFormat fmt, int w, int h, MTLTextureUsage usage, bool shared = false) {
    auto d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt width:w height:h mipmapped:NO];
    d.storageMode = shared ? MTLStorageModeShared : MTLStorageModePrivate;
    d.usage = usage;
    return [device newTextureWithDescriptor:d];
}

extern "C" int openStudio(const char *src, int w, int h, int ss) {
    @autoreleasepool {
        device = MTLCreateSystemDefaultDevice();
        if (!device)
            return -1;
        queue = [device newCommandQueue];
        W = w;
        H = h;
        S = ss;
        NSError *err = nil;
        auto lib = [device newLibraryWithSource:[NSString stringWithUTF8String:src]
                                        options:nil
                                          error:&err];
        if (!lib) {
            NSLog(@"%@", err);
            return -2;
        }
        auto pipeline = [&](bool z) {
            auto d = [MTLRenderPipelineDescriptor new];
            d.vertexFunction = [lib newFunctionWithName:z ? @"cast" : @"draw"];
            if (!z) {
                d.fragmentFunction = [lib newFunctionWithName:@"shade"];
                d.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA16Float;
            }
            d.depthAttachmentPixelFormat = MTLPixelFormatDepth32Float;
            auto state = [device newRenderPipelineStateWithDescriptor:d error:&err];
            if (!state)
                NSLog(@"%@", err);
            return state;
        };
        auto kernel = [&](NSString *name) {
            auto state = [device newComputePipelineStateWithFunction:[lib newFunctionWithName:name]
                                                               error:&err];
            if (!state)
                NSLog(@"%@", err);
            return state;
        };
        primary = pipeline(false);
        depthAtlasPipe = pipeline(true);
        background = kernel(@"resolve");
        reduce = kernel(@"down");
        film = kernel(@"finish");
        if (!primary || !depthAtlasPipe || !background || !reduce || !film)
            return -3;
        auto d = [MTLDepthStencilDescriptor new];
        d.depthCompareFunction = MTLCompareFunctionLess;
        d.depthWriteEnabled = YES;
        depthState = [device newDepthStencilStateWithDescriptor:d];
        const auto rt = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
        const auto rw = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
        const auto fp = MTLPixelFormatRGBA16Float;
        const auto z = MTLPixelFormatDepth32Float;
        depth = tex(z, w * ss, h * ss, rt);
        beauty = tex(fp, w * ss, h * ss, rt);
        depthAtlas = tex(z, 4096, 4096, rt);
        reflection = tex(fp, w / 2, h / 2, rt);
        mirrorDepth = tex(z, w / 2, h / 2, rt);
        hdr = tex(fp, w, h, rw);
        for (int i = 0; i < 6; i++)
            glow[i] = tex(fp, w >> (i + 1), h >> (i + 1), rw);
        target = tex(MTLPixelFormatRGBA8Unorm, w, h, MTLTextureUsageShaderWrite, true);
        source = tex(MTLPixelFormatRGBA32Float, LIGHT_MAP, LIGHT_MAP, MTLTextureUsageShaderRead, true);
        if (!target || !depth || !beauty || !hdr || !depthAtlas || !glow[5])
            return -4;
        return 0;
    }
}

extern "C" void boardTexture(int side, size_t n, const void *pixels) {
    @autoreleasepool {
        auto d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
                                                                    width:n
                                                                   height:n
                                                                mipmapped:YES];
        d.storageMode = MTLStorageModeShared;
        d.usage = MTLTextureUsageShaderRead;
        auto obj = [device newTextureWithDescriptor:d];
        [obj replaceRegion:MTLRegionMake2D(0, 0, n, n) mipmapLevel:0 withBytes:pixels bytesPerRow:4 * n];
        auto buf = [queue commandBuffer];
        auto blit = [buf blitCommandEncoder];
        [blit generateMipmapsForTexture:obj];
        [blit endEncoding];
        [buf commit];
        [buf waitUntilCompleted];
        mapPCB[side] = obj;
    }
}

extern "C" int addModel(int count, const float *tri, const float *channels) {
    @autoreleasepool {
        if (count <= 0)
            return -5;
        std::vector<Vertex> points;
        std::vector<uint32_t> indices;
        std::unordered_map<Key, std::vector<uint32_t>, Hash> same;
        for (int i = 0; i < count; i++) {
            const float *t = tri + 9 * i;
            XYZ a = {t[0], t[1], t[2]}, b = {t[3], t[4], t[5]}, c = {t[6], t[7], t[8]};
            XYZ n = simd_cross(b - a, c - a);
            if (simd_length(n) < 1.e-11f)
                n = {0, 0, 1};
            n = simd_normalize(n);
            for (int j = 0; j < 9; j += 3) {
                Key k = {t[j], t[j + 1], t[j + 2]};
                auto &list = same[k];
                bool match = false;
                for (auto index : list) {
                    auto old = points[index].n.xyz;
                    if (simd_dot(old, n) > .875f * simd_length(old)) {
                        points[index].n.xyz = old + n;
                        match = true;
                        indices.push_back(index);
                        break;
                    }
                }
                if (!match) {
                    list.push_back(points.size());
                    indices.push_back(points.size());
                    points.push_back({{k.x, k.y, k.z, channels ? channels[i] : 0.f}, {n.x, n.y, n.z, 0}});
                }
            }
        }
        for (auto &p : points)
            p.n.xyz = simd_normalize(p.n.xyz);
        models.push_back({[device newBufferWithBytes:points.data()
                                              length:points.size() * sizeof(Vertex)
                                             options:MTLResourceStorageModeShared],
                          [device newBufferWithBytes:indices.data()
                                              length:indices.size() * sizeof(uint32_t)
                                             options:MTLResourceStorageModeShared],
                          (uint32_t)indices.size()});
        return (int)models.size() - 1;
    }
}

extern "C" int shoot(const float *camera, const float *moves, const float *light, const float *leds,
                     unsigned char *result) {
    @autoreleasepool {
        [source replaceRegion:MTLRegionMake2D(0, 0, LIGHT_MAP, LIGHT_MAP)
                  mipmapLevel:0
                    withBytes:light
                  bytesPerRow:16 * LIGHT_MAP];
        auto command = [queue commandBuffer];
        id<MTLComputeCommandEncoder> e;
        auto launch = [&](id<MTLComputePipelineState> pipe, Tex out) {
            [e setComputePipelineState:pipe];
            [e setTexture:out atIndex:0];
            [e dispatchThreads:MTLSizeMake(out.width, out.height, 1)
                threadsPerThreadgroup:MTLSizeMake(16, 16, 1)];
        };
        // Integrate a thin lens over a deterministic sunflower aperture. Re-use
        // the light-space shadow map for every ray through the same film pixel.
        float view[VIEW];
        int samples = std::max(1, int(camera[46]));
        if (samples > 64)
            return -10;
        for (int j = 0; j < samples; j++) {
            std::memcpy(view, camera, VIEW * sizeof(float));
            view[45] = 1.f / samples;
            view[46] = float(j);
            if (samples > 1) {
                float radius = camera[45] * std::sqrt((j + .5f) / samples);
                float angle = 2.39996323f * j;
                view[60] = radius * std::cos(angle);
                view[61] = radius * std::sin(angle);
                view[3] += 1.9f * (std::fmod(j * .75487766f + .5f, 1.f) - .5f) / W;
                view[7] += 1.9f * (std::fmod(j * .56984029f + .5f, 1.f) - .5f) / H;
            }
            for (int pass = (j ? 1 : 0); pass < 3; pass++) {
                if (pass == 1 && view[47] <= 0.)
                    continue;
                auto desc = [MTLRenderPassDescriptor renderPassDescriptor];
                desc.depthAttachment.texture = pass == 0 ? depthAtlas : pass == 1 ? mirrorDepth : depth;
                desc.depthAttachment.clearDepth = 1.;
                desc.depthAttachment.loadAction = MTLLoadActionClear;
                desc.depthAttachment.storeAction = MTLStoreActionStore;
                if (pass) {
                    desc.colorAttachments[0].texture = pass == 1 ? reflection : beauty;
                    desc.colorAttachments[0].clearColor = MTLClearColorMake(0., 0., 0., 0.);
                    desc.colorAttachments[0].loadAction = MTLLoadActionClear;
                    desc.colorAttachments[0].storeAction = MTLStoreActionStore;
                }
                auto e = [command renderCommandEncoderWithDescriptor:desc];
                [e setRenderPipelineState:pass ? primary : depthAtlasPipe];
                [e setDepthStencilState:depthState];
                [e setVertexBytes:view length:VIEW * 4 atIndex:1];
                [e setVertexBytes:&pass length:4 atIndex:3];
                if (pass) {
                    [e setFragmentTexture:depthAtlas atIndex:0];
                    [e setFragmentTexture:source atIndex:1];
                    [e setFragmentTexture:mapPCB[0] atIndex:2];
                    [e setFragmentTexture:mapPCB[1] atIndex:3];
                    [e setFragmentBytes:view length:VIEW * 4 atIndex:1];
                    [e setFragmentBytes:leds length:76 * 16 atIndex:3];
                }
                int i = 0;
                for (auto &m : models) {
                    auto a = moves + i++ * MAT;
                    if (a[19] < 0.5f || (!pass && a[21] > .5f))
                        continue;
                    [e setVertexBuffer:m.vertices offset:0 atIndex:0];
                    [e setVertexBytes:a length:MAT * 4 atIndex:2];
                    if (pass)
                        [e setFragmentBytes:a length:MAT * 4 atIndex:2];
                    [e drawIndexedPrimitives:MTLPrimitiveTypeTriangle
                                  indexCount:m.size
                                   indexType:MTLIndexTypeUInt32
                                 indexBuffer:m.indices
                           indexBufferOffset:0];
                }
                [e endEncoding];
            }
            e = [command computeCommandEncoder];
            [e setBytes:view length:VIEW * 4 atIndex:0];
            [e setTexture:beauty atIndex:1];
            [e setTexture:depth atIndex:2];
            [e setTexture:depthAtlas atIndex:3];
            [e setTexture:reflection atIndex:4];
            launch(background, hdr);
            [e endEncoding];
        }
        e = [command computeCommandEncoder];
        [e setBytes:camera length:VIEW * 4 atIndex:0];
        for (int i = 0; i < 6; i++) {
            [e setTexture:i ? glow[i - 1] : hdr atIndex:1];
            launch(reduce, glow[i]);
        }
        [e setTexture:hdr atIndex:1];
        for (int i = 0; i < 6; i++)
            [e setTexture:glow[i] atIndex:i + 2];
        launch(film, target);
        [e endEncoding];
        [command commit];
        [command waitUntilCompleted];
        if (command.error) {
            NSLog(@"%@", command.error);
            return -9;
        }
        [target getBytes:result bytesPerRow:W * 4 fromRegion:MTLRegionMake2D(0, 0, W, H) mipmapLevel:0];
        return 0;
    }
}
