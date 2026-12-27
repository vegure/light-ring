// v0.6.5. Based on the v0.6.4 film renderer.
// Offline orthographic STL rasterizer for the assembly film. All lengths in mm.
// Objective-C++ with Apple's Metal API. The only file input is binary STL.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <algorithm>
#include <cmath>
#include <fstream>
#include <unordered_map>
#include <vector>
#include <simd/simd.h>

using V = simd_float3;
using Q = simd_float4;
using std::vector;
struct Vertex { Q p,n,motion; };
struct Key {
    float x,y,z;
    bool operator==(const Key &b) const {return x==b.x && y==b.y && z==b.z;}
};
struct Hash { size_t operator()(const Key &p) const {
    return std::hash<float>{}(p.x)^std::hash<float>{}(p.y)*13^std::hash<float>{}(p.z)*1777;
}};
struct Mesh {
    id<MTLBuffer> vertices,indices;
    uint32_t size;
};
static vector<Mesh> meshes;
static id<MTLDevice> device;
static id<MTLCommandQueue> queue;
static id<MTLRenderPipelineState> primary,shadowPipe;
static id<MTLDepthStencilState> depthState;
static id<MTLComputePipelineState> compose;
static id<MTLTexture> color,depth,mapZ,target;
static int W,H,S;

static NSString *program = @R"metal(
#include <metal_stdlib>
using namespace metal;
struct Point { float4 p,n,motion; };
struct Move {float4 shift, pivot, tint, cut, flex;};
struct View {float4 x,y,z,sx,sy,sz,screen,ambient;};
struct Out {float4 position [[position]]; float3 n, world,eye; float4 shade;};
float3 pose(Point point, constant Move& m) {
    float3 p=point.p.xyz;
    // Only the pads are compressed. Keep their top surface fixed to the hood.
    if(m.shift.w>1.) p.z=m.flex.x+(p.z-m.flex.x)*m.shift.w;
    if(point.n.w>.5){
        uint b=uint(point.n.w)-1;
        // Per-vertex unit movement in the local radial direction.
        p.xy+=point.motion.xy*m.flex[b];
    }
    p.xy -= m.pivot.xy;
    p.xy = float2x2(float2(m.pivot.z,m.pivot.w),float2(-m.pivot.w,m.pivot.z))*p.xy;
    p.xy += m.pivot.xy;
    return p + m.shift.xyz;
}
float4 projectLight(float3 w,constant View &v) {
    float4 p=float4(w,1);
    return float4(dot(p,v.sx),dot(p,v.sy),dot(p,v.sz),1);
}
vertex Out draw(uint i [[vertex_id]], device const Point *a [[buffer(0)]],
                constant View &v [[buffer(1)]],constant Move &m [[buffer(2)]]) {
    Out o;
    float4 w=float4(pose(a[i],m), 1);
    float3 n=a[i].n.xyz;
    n.z/=m.shift.w;
    if(a[i].n.w>.5) {
        uint b=uint(a[i].n.w)-1;
        n.z-=m.flex[b]*a[i].motion.z;
    }
    n.xy=float2x2(float2(m.pivot.z,m.pivot.w),float2(-m.pivot.w,m.pivot.z))*n.xy;
    o.position=float4(dot(w,v.x),dot(w,v.y),dot(w,v.z),1);
    o.eye=float3(o.position.xy, (0.5-o.position.z)*384.);
    o.n=float3(dot(n,v.x.xyz)*v.screen.x,dot(n,v.y.xyz)*v.screen.y,-384.*dot(n,v.z.xyz));
    o.shade=projectLight(w.xyz,v);
    o.world=w.xyz;
    return o;
}
vertex float4 cast(uint i [[vertex_id]], device const Point *a [[buffer(0)]],
                 constant View &v [[buffer(1)]],constant Move &m [[buffer(2)]]) {
    return projectLight(pose(a[i],m),v);
}
fragment float4 paint(Out o [[stage_in]],constant Move &m [[buffer(2)]],
                      depth2d<float> sm [[texture(0)]]) {
    float clip=dot(m.cut,float4(o.world,1));
    if(clip<0. || (m.flex.w>0. && clip>m.flex.w)) discard_fragment();
    float3 n=normalize(o.n);
    float3 key=normalize(float3(-.48,.55,1.48));
    float3 rim=normalize(float3(.92,.28,-.27));
    float3 look=float3(0,0,1);
    const float metal=m.tint.a;
    float3 tint=m.tint.rgb;
    float2 uv=float2(.5,-.5)*o.shade.xy+.5;
    constexpr sampler cmp(coord::normalized,address::clamp_to_edge,filter::linear,compare_func::less_equal);
    float shadow=0.;
    float2 dir=float2(.83,.56);
    float reach=3./float(sm.get_width());
    float d=o.shade.z-(.055+.08*(1.-saturate(dot(key,n))))/384.;
    for(int k=0;k<10;k++) {
        dir=float2(-.7374*dir.x+.6755*dir.y,-.6755*dir.x-.7374*dir.y);
        shadow+=sm.sample_compare(cmp,uv+dir*reach*sqrt((float(k)+.5)/10.),d);
    }
    shadow=.1*shadow;
    const float facing=saturate(n.z);
    float3 sheen=float3(.75,.89,1.);
    float3 environment=mix(float3(.88,.92,1.),float3(1.,.995,.988),.5+.5*n.y);
    float exposure=.515+.13*facing+.362*saturate(dot(n,key))+.19*saturate(dot(n,rim))+.045*n.y;
    exposure+=clamp(dot(o.eye.xy,float2(-.05,.07)),-.11,.12);
    float3 c=(tint*.84+.16*sqrt(tint))*environment*(exposure+.07);
    float spec=pow(saturate(dot(n,normalize(key+look))),mix(31.,18.,metal));
    float spec2=pow(saturate(dot(n,normalize(rim+look))),35.);
    float sparkle=(.065+metal*.35)*spec + (.08+metal*.32)*spec2;
    float fres=pow(1.-facing,3.);
    c+=sheen*(sparkle+.10*fres+.012);
    c*=mix(float3(.75,.78,.83),float3(1),shadow);
    c-=max(c-.92,0.)*.72;
    if(m.flex.w>0.) {
        // Slice faces are solid. Desaturate geometry behind the section.
        if(m.cut.w>0.5) {
            c=mix(c,tint,.65);
            float stripes=.5+.5*sin((o.world.z+.43*o.world.x+.9*o.world.y)*19.);
            c*=1.-.04*stripes;
        } else {
            c=mix(c*.83,float3(.022,.061,.091),smoothstep(0.,m.flex.w,clip)*.85);
        }
    }
    return float4(c,1.);
}
float3 background(float2 uv,constant View& v) {
    float2 c=uv-float2(.675,.42);
    float a=exp(-dot(c,c)*5.4);
    float3 b=float3(.026,.051,.092)+a*float3(.102,.153,.174);
    b-=.031*smoothstep(.7,1.,uv.y);
    return b;
}
kernel void finish(texture2d<float,access::read> scene [[texture(0)]],
                   depth2d<float,access::read> dep [[texture(1)]],
                   texture2d<float,access::write> output [[texture(2)]],
                   constant View& v [[buffer(0)]],uint2 pixel [[thread_position_in_grid]]) {
    if(pixel.x>=output.get_width()||pixel.y>=output.get_height())return;
    uint s=uint(v.screen.w);
    float2 uv=float2(pixel)/float2(output.get_width(),output.get_height());
    float3 bg=background(uv,v);
    float3 base=0.;
    float near=1.;
    uint2 center=pixel*s;
    uint2 p=center;
    float alpha=0.;
    for(uint i=0;i<s;i++) for(uint j=0;j<s;j++){
        uint2 k=center+uint2(i,j);
        float d=dep.read(k);
        if(d<1.) {
            base+=scene.read(k).rgb;
            alpha+=1.;
            if(d<near){near=d;p=k;}
        }
    }
    float ao=0.;
    if(alpha>0.) {
        float scale=v.screen.z*s;
        float2 dir=float2(.913,.408);
        float2 mx=float2(dep.get_width()-1,dep.get_height()-1);
        float2 u=float2(p);
        float2 ax=float2(near-dep.read(uint2(clamp(u+float2(1,0),0.,mx))),
                         near-dep.read(uint2(clamp(u+float2(0,1),0.,mx))));
        float2 bx=float2(dep.read(uint2(clamp(u-float2(1,0),0.,mx)))-near,
                         dep.read(uint2(clamp(u-float2(0,1),0.,mx)))-near);
        float2 slope=select(bx,ax,abs(ax)<abs(bx))*384.;
        for(int i=0;i<24;i++){
            dir=float2(-.7374*dir.x+.6755*dir.y,-.6755*dir.x-.7374*dir.y);
            float r=(float(i)+1.)/24.;
            float2 jump=round(dir*(2.+r*r*min(182.,4.0*scale)));
            float dz=384.*(near-dep.read(uint2(clamp(u+jump,0.,mx))));
            float len=length(jump)/scale;
            float corr=clamp(dot(slope,jump),-len,len);
            ao+=smoothstep(.05,.67,(dz-corr-.01)/(len+.01))*(1.-smoothstep(1.5,11.,abs(dz)));
        }
    }
    float dither=fract(52.982*fract(dot(float2(pixel),float2(.06711,.00584))))-.5;
    float3 c=(base*max(.49,1.-.039*ao)+bg*(float(s*s)-alpha))/float(s*s);
    c=mix(bg,c,v.ambient.x);
    output.write(float4(c+dither*.0036,1.),pixel);
}
)metal";

extern "C" int studio(int w,int h,int ss) {
    @autoreleasepool {
        device=MTLCreateSystemDefaultDevice();
        if (!device) return -1;
        W=w; H=h; S=ss;
        NSError *err=nil;
        auto lib=[device newLibraryWithSource:program options:nil error:&err];
        if(!lib){ NSLog(@"%@",err);return -2;}
        auto pipe=[&](bool source) {
            auto d=[MTLRenderPipelineDescriptor new];
            d.vertexFunction=[lib newFunctionWithName:source?@"draw":@"cast"];
            if(source) {
                d.fragmentFunction=[lib newFunctionWithName:@"paint"];
                d.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
            }
            d.depthAttachmentPixelFormat=MTLPixelFormatDepth32Float;
            auto p=[device newRenderPipelineStateWithDescriptor:d error:&err];
            if(!p) NSLog(@"%@",err);
            return p;
        };
        primary=pipe(true);shadowPipe=pipe(false);
        compose=[device newComputePipelineStateWithFunction:[lib newFunctionWithName:@"finish"] error:&err];
        if(!compose||!primary||!shadowPipe){NSLog(@"%@",err);return -3;}
        auto d=[MTLDepthStencilDescriptor new];
        d.depthCompareFunction=MTLCompareFunctionLess;
        d.depthWriteEnabled=YES;
        depthState=[device newDepthStencilStateWithDescriptor:d];
        auto texture=[](bool z,int x,int y,bool result) {
            auto a=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:
                z?MTLPixelFormatDepth32Float:MTLPixelFormatRGBA8Unorm width:x height:y mipmapped:NO];
            a.storageMode=result?MTLStorageModeShared:MTLStorageModePrivate;
            a.usage=result?MTLTextureUsageShaderWrite:(MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget);
            return [device newTextureWithDescriptor:a];
        };
        color=texture(false,w*ss,h*ss,false);
        depth=texture(true,w*ss,h*ss,false);
        mapZ=texture(true,4096,4096,false);
        target=texture(false,w,h,true);
        queue=[device newCommandQueue];
        return 0;
    }
}

// Intersect the STL with a vertical plane. Reconstruct each cap as trapezoids
// between adjacent Z levels so even narrow ledges retain their true depth.
static void section(vector<Vertex>& pts,vector<uint32_t>& idx, double angle, double plane) {
    double cs=cos(angle),sn=sin(angle);
    struct Line {
        double x1,z1,x2,z2;
        double at(double z)const {return x1+(z-z1)*(x2-x1)/(z2-z1);}
    };
    vector<Line> lines;
    vector<double> zs;
    for(size_t i=0;i<idx.size();i+=3) {
        double a[2],b[2]; int n=0;
        for(int j=0;j<3;j++){
            V p=pts[idx[i+j]].p.xyz, q=pts[idx[i+(j+1)%3]].p.xyz;
            double u=p.y*cs-p.x*sn-plane,v=q.y*cs-q.x*sn-plane;
            if((u>0)==(v>0))continue;
            double t=u/(u-v);
            a[n]=(p.x+t*(q.x-p.x))*cs+(p.y+t*(q.y-p.y))*sn;
            b[n]=p.z+t*(q.z-p.z);
            ++n;
        }
        if(n==2 && std::abs(b[0]-b[1])>1e-9) {
            lines.push_back({a[0],b[0],a[1],b[1]});
            zs.push_back(b[0]);zs.push_back(b[1]);
        }
    }
    std::sort(zs.begin(),zs.end());
    pts.clear();idx.clear();
    auto emit=[&](double x,double z) {
        pts.push_back({{float(x*cs-plane*sn),float(x*sn+plane*cs),float(z),1},{float(sn),float(-cs),0,0}});
    };
    for(size_t i=1;i<zs.size();i++){
        double lo=zs[i-1],hi=zs[i],mid=(lo+hi)/2;
        if(hi-lo<1e-6)continue;
        vector<Line> active;
        for(auto l:lines)if((l.z1<mid)!=(l.z2<mid))active.push_back(l);
        std::sort(active.begin(),active.end(),[=](Line a,Line b){return a.at(mid)<b.at(mid);});
        if(active.size()%2)throw std::runtime_error("Open cut contour");
        for(size_t j=0;j<active.size();j+=2){
            Line a=active[j],b=active[j+1];
            uint32_t k=pts.size();
            emit(a.at(lo),lo);emit(a.at(hi),hi);emit(b.at(hi),hi);emit(b.at(lo),lo);
            idx.insert(idx.end(),{k,k+1,k+2,k,k+2,k+3});
        }
    }
}
extern "C" int mesh(const char *name, int quadrant, bool capped, double angle, double plane, const float* joints) {
    @autoreleasepool {
        std::ifstream f(name,std::ios::binary);
        f.seekg(80);
        uint32_t count=0;
        f.read((char*)&count,4);
        if(!f||!count||count>10000000) return -1;
        vector<Vertex> points;
        vector<uint32_t> indices;
        std::unordered_map<Key,vector<uint32_t>,Hash> same;
        for(uint32_t i=0;i<count;i++){
            float t[12];
            f.read((char*)t,48);f.ignore(2);
            if(!f) return -2;
            if(quadrant>=0 && quadrant!=int(t[3]<0)+2*int(t[4]<0))continue;
            V n={t[0],t[1],t[2]};
            if(simd_length(n)<.5) {
                V a={t[6]-t[3],t[7]-t[4],t[8]-t[5]}, b={t[9]-t[3],t[10]-t[4],t[11]-t[5]};
                n=simd_cross(a,b);
                if(simd_length(n)<1e-10)n={0,0,1};
            }
            n=simd_normalize(n);
            for(int j=3;j<12;j+=3) {
                Key k={t[j],t[j+1],t[j+2]};
                auto &list=same[k];
                bool matched=false;
                for(auto a:list) {
                    V prev=points[a].n.xyz;
                    if(simd_dot(prev,n)>.928*simd_length(prev)) {
                        points[a].n.xyz=prev+n;
                        indices.push_back(a); matched=true;break;
                    }
                }
                if(!matched){
                    list.push_back(points.size());indices.push_back(points.size());
                    points.push_back({{k.x,k.y,k.z,1},{n.x,n.y,n.z,0}});
                }
            }
        }
        if(indices.empty())return -3;
        for(auto &a:points) a.n.xyz=simd_normalize(a.n.xyz);
        if(capped) {
            try{section(points,indices,angle,plane);}catch(...){return -4;}
            if(indices.empty())return -5;
        }
        // The supplied geometry and the motion profile share the axial datum.
        // A zero profile means a rigid part.
        if(joints) for(auto &v:points){
            for(int n=0;n<3;n++){
                const float* j=joints+8*n;
                float c=cos(j[0]),s=sin(j[0]);
                float x=v.p.x*c+v.p.y*s,y=-v.p.x*s+v.p.y*c;
                if(x<j[1]||x>j[2]||y<j[3]||y>j[4]||v.p.z<j[5]||v.p.z>j[6])continue;
                float u=std::clamp((j[6]-v.p.z)/(j[6]-j[7]),0.f,1.f);
                float f=u*u*(3.f-u)*.5f;
                float df=(u<=0.f||u>=1.f)?0.f:-1.5f*u*(2.-u)/(j[6]-j[7]);
                v.motion={c*f,s*f,df*(c*v.n.x+s*v.n.y),0};
                v.n.w=float(n+1);
            }
        }
        meshes.push_back({
            [device newBufferWithBytes:points.data() length:points.size()*sizeof(Vertex) options:MTLResourceStorageModeShared],
            [device newBufferWithBytes:indices.data() length:indices.size()*4 options:MTLResourceStorageModeShared],
            (uint32_t)indices.size()});
        return int(indices.size()/3);
    }
}
extern "C" int render(const float *view,const float *moves,unsigned char *frame) {
    @autoreleasepool {
        auto cmd=[queue commandBuffer];
        for(int pass=0;pass<2;pass++){
            auto rp=[MTLRenderPassDescriptor renderPassDescriptor];
            rp.depthAttachment.texture=pass?depth:mapZ;
            rp.depthAttachment.clearDepth=1;
            rp.depthAttachment.loadAction=MTLLoadActionClear;
            rp.depthAttachment.storeAction=MTLStoreActionStore;
            if(pass){
                rp.colorAttachments[0].texture=color;
                rp.colorAttachments[0].loadAction=MTLLoadActionDontCare;
                rp.colorAttachments[0].storeAction=MTLStoreActionStore;
            }
            auto e=[cmd renderCommandEncoderWithDescriptor:rp];
            [e setRenderPipelineState:pass?primary:shadowPipe];
            [e setDepthStencilState:depthState];
            [e setVertexBytes:view length:128 atIndex:1];
            if(pass)[e setFragmentTexture:mapZ atIndex:0];
            int j=0;
            for(auto &m:meshes) {
                auto a=moves+20*j++;
                if(a[3]<.5||(!pass&&a[19]>0.)) continue;
                [e setVertexBuffer:m.vertices offset:0 atIndex:0];
                [e setVertexBytes:a length:80 atIndex:2];
                if(pass)[e setFragmentBytes:a length:80 atIndex:2];
                [e drawIndexedPrimitives:MTLPrimitiveTypeTriangle indexCount:m.size
                    indexType:MTLIndexTypeUInt32 indexBuffer:m.indices indexBufferOffset:0];
            }
            [e endEncoding];
        }
        auto c=[cmd computeCommandEncoder];
        [c setComputePipelineState:compose];
        [c setTexture:color atIndex:0];
        [c setTexture:depth atIndex:1];
        [c setTexture:target atIndex:2];
        [c setBytes:view length:128 atIndex:0];
        [c dispatchThreads:MTLSizeMake(W,H,1) threadsPerThreadgroup:MTLSizeMake(16,16,1)];
        [c endEncoding]; [cmd commit]; [cmd waitUntilCompleted];
        if(cmd.error){NSLog(@"%@",cmd.error);return -1;}
        [target getBytes:frame bytesPerRow:W*4 fromRegion:MTLRegionMake2D(0,0,W,H) mipmapLevel:0];
        return 0;
    }
}
