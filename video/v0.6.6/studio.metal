// Millimetres. +Z leaves the LED side. Display transfer is applied only at the end.
#include <metal_stdlib>
using namespace metal;
constant float PI = 3.14159265358979;
struct Vertex {
    float4 p, n;
};
struct Part {
    float4 tx, ty, tz, albedo, p, extra;
};
struct Frame {
    float4 r, u, e, aim, light, lx, ly, settings, sky, sky2, size, studio, geometry, bounce, more, detail;
};
struct Out {
    float4 pos [[position]];
    float3 world, n, local, eye;
    float channel [[flat]];
};

float3 safe(float3 v) { return v * rsqrt(max(dot(v, v), 1.e-12)); }
float3 point(Vertex a, constant Part &m) {
    float4 q = float4(a.p.xyz, 1.);
    // The hood mesh is in its latched pose. The clip arms relax only when separated.
    if (m.extra.x != 0. && q.z < 5.34) {
        float h = saturate((5.34 - q.z) / 9.14);
        float off = h * h * (3. - h) * .5 * m.extra.x;
        for (int i = 0; i < 3; i++) {
            float angle = float3(100., 242., 343.)[i] * PI / 180.;
            float2 dir = float2(cos(angle), sin(angle));
            float radius = dot(q.xy, dir);
            if (radius > 37.1 && radius < 39.02 && abs(dot(q.xy, float2(dir.y, -dir.x))) < 2.202)
                q.xy += dir * off;
        }
    }
    return float3(dot(m.tx, q), dot(m.ty, q), dot(m.tz, q));
}
float4 shadowUV(float3 w, constant Frame &f) {
    float3 a = w - f.geometry.xyz;
    return float4(dot(a, f.lx.xyz) / f.lx.w, dot(a, f.ly.xyz) / f.lx.w, .5 - dot(a, f.light.xyz) / 640.,
                  1.);
}
vertex float4 cast(uint i [[vertex_id]], device const Vertex *items [[buffer(0)]],
                   constant Frame &f [[buffer(1)]], constant Part &m [[buffer(2)]]) {
    return shadowUV(point(items[i], m), f);
}
vertex Out draw(uint i [[vertex_id]], device const Vertex *items [[buffer(0)]],
                constant Frame &f [[buffer(1)]], constant Part &m [[buffer(2)]],
                constant int &pass [[buffer(3)]]) {
    Vertex a = items[i];
    float3 w = point(a, m);
    float3 visible = w;
    if (pass == 1)
        visible.z = 2 * f.ly.w - w.z;
    float3 p = visible - f.aim.xyz;
    float k = 1. - dot(p, f.e.xyz) / f.e.w;
    Out o;
    float2 xy = float2(dot(p, f.r.xyz), dot(p, f.u.xyz));
    xy -= (1. - k) * f.detail.xy;
    o.pos = float4(2. * xy.x / f.aim.w + f.r.w * k, 2. * xy.y / f.light.w + f.u.w * k, k - .12, k);
    o.world = w;
    o.local = a.p.xyz;
    // Inverse transpose for nonuniform scales.
    float3 n = a.n.xyz;
    float3 m0 = cross(m.ty.xyz, m.tz.xyz);
    float3 m1 = cross(m.tz.xyz, m.tx.xyz);
    float3 m2 = cross(m.tx.xyz, m.ty.xyz);
    o.n = safe(float3(dot(m0, n), dot(m1, n), dot(m2, n)) * sign(dot(m0, m.tx.xyz)));
    o.eye = f.aim.xyz + f.e.w * f.e.xyz + f.r.xyz * f.detail.x + f.u.xyz * f.detail.y;
    if (pass == 1)
        o.eye.z = 2 * f.ly.w - o.eye.z;
    o.channel = a.p.w;
    return o;
}

float noise2(float2 p) {
    float3 p3 = fract(p.xyx * float3(.1031, .11369, .13787));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}
float smoothnoise(float2 q) {
    float2 u = fract(q), p = floor(q);
    u = u * u * (3. - 2. * u);
    return mix(mix(noise2(p), noise2(p + float2(1, 0)), u.x),
               mix(noise2(p + float2(0, 1)), noise2(p + 1.), u.x), u.y);
}
float peak(float3 a) { return max(max(a.x, a.y), a.z); }
float lum(float3 a) { return dot(a, float3(.2126, .7152, .0722)); }
float3 room(float3 v, constant Frame &f) {
    return float3(dot(v, f.r.xyz), dot(v, f.u.xyz), dot(v, f.e.xyz));
}

float shadowFactor(float3 w, float nl, constant Frame &f, depth2d<float> dm, float radius = 3.5) {
    constexpr sampler cmp(coord::normalized, address::clamp_to_edge, filter::linear,
                          compare_func::less_equal);
    float3 s = shadowUV(w, f).xyz;
    if (any(abs(s.xy) > .997))
        return 1.;
    float2 uv = .5 + s.xy * float2(.5, -.5);
    float2 dir = float2(.625, .7806);
    float result = 0.;
    float bias = (.022 + (.95 - saturate(nl)) * .082) * (f.lx.w / 68.);
    for (int i = 0; i < 12; i++) {
        dir = float2(-.73737 * dir.x + .67549 * dir.y, -.67549 * dir.x - .73737 * dir.y);
        result += dm.sample_compare(cmp, uv + dir * (radius / 4096.) * sqrt((float(i) + .5) / 12.),
                                    s.z - bias / 640.);
    }
    return result / 12.;
}

float boxLamp(float3 r, float3 target, float2 size, float softness) {
    float3 x = safe(cross(target, float3(0, 1, 0))), y = cross(x, target);
    float2 p = float2(dot(r, x), dot(r, y));
    float2 d = abs(p) - size;
    return smoothstep(.08, .35, dot(r, target)) * (1. - smoothstep(-.018, softness, max(d.x, d.y)));
}
float3 specular(float3 h, float rough, float3 rim, float3 back) {
    float soft = rough * rough * .49 + .025;
    float3 sum = float3(.019, .027, .035) + .06 * saturate(.4 + .6 * h.y);
    sum += float3(1, .95, .91) * 1.75 * boxLamp(h, safe(float3(-.68, .60, .55)), float2(.46, .116), soft);
    sum +=
        float3(.73, .88, 1.) * 1.92 * boxLamp(h, safe(float3(.71, .61, -.33)), float2(.072, .69), soft);
    sum +=
        float3(.63, .73, .93) * .58 * boxLamp(h, safe(float3(-.28, -.66, .57)), float2(.53, .043), soft);
    sum += mix(float3(1.), rim, .38) * 1.18 *
           boxLamp(h, safe(float3(-.94, .15, -.57)), float2(.105, .9), soft);
    sum += mix(float3(.57, .76, 1.), back, .6) * 2.6 *
           boxLamp(h, safe(float3(.15, .34, -.94)), float2(.92, .23), soft);
    return sum * (1. - rough * .73);
}

fragment half4 shade(Out o [[stage_in]], constant Frame &f [[buffer(1)]], constant Part &m [[buffer(2)]],
                     constant float4 *led [[buffer(3)]], depth2d<float> dm [[texture(0)]],
                     texture2d<float> field [[texture(1)]], texture2d<float> topPCB [[texture(2)]],
                     texture2d<float> backPCB [[texture(3)]]) {
    constexpr sampler tap(coord::normalized, address::clamp_to_edge, filter::linear);
    constexpr sampler ink(coord::normalized, address::clamp_to_edge, filter::linear, mip_filter::linear,
                          max_anisotropy(4));
    float3 w = o.world, n = normalize(o.n), look = safe(o.eye - w), a = o.local;
    // The CAD tessellation shares the perimeter with a fine chamfer. The
    // broad planar face has its own normal, independent of that chamfer.
    if ((m.p.z == 1. && a.z > 7.3398) || (m.p.z == 2. && a.z > 8.3398))
        n = safe(float3(m.tx.z, m.ty.z, m.tz.z));
    float metal = m.albedo.a, rough = m.p.x;
    float3 base = m.albedo.xyz, emit = base * m.p.y;
    int id = int(m.p.z + .5);
    float r = length(a.xy);
    float nv = saturate(dot(n, look));
    float nl = saturate(dot(n, f.light.xyz));
    float3 q = room(n, f);
    float3 re = room(reflect(-look, n), f);
    float3 edge = f.sky.xyz, edge2 = f.sky2.xyz;
    if (id == 1) { // Real lid. No mathematical light rings. Read the 76-source radiance map.
        float2 uv = .5 + a.xy * float2(1, -1) / 80.;
        float3 irradiance = field.sample(tap, uv).xyz * f.settings.y;
        float throat = smoothstep(6.4, 7.32, a.z) * smoothstep(9.5, 9.77, r);
        // One global response curve for every diffuser shot. Preserve spatial
        // variation and hue from the Monte Carlo transport, including the duct.
        float vmax = peak(irradiance);
        float3 light = irradiance * pow(max(min(vmax, 1.56), .001), .54);
        emit += light * throat * (.91 + .09 * nv);
        float3 spill = field.sample(tap, .5 + safe(float3(a.xy, 0.)).xy * float2(1, -1) * .479).xyz;
        emit += spill * .118 * f.settings.y * smoothstep(3.7, 7.35, a.z) * smoothstep(36., 40., r) *
                (1. - throat);
        // A soft strip light sweeps across the satin finish.
        float2 p = float2(dot(w - f.aim.xyz, f.r.xyz), dot(w - f.aim.xyz, f.u.xyz));
        base *= .67 + .37 * smoothstep(-38., 36., p.y - .6 * p.x);
        base *= mix(.65, 1., smoothstep(-.001, 6., a.z));
        // Very fine satin scatter. It is fixed to the part in object space.
        base *= .982 + .036 * smoothnoise(44. * a.xy + float2(a.z));
    } else if (id == 2) { // Same translucent material and 76-source field, on the raised key cap.
        float3 b = field.sample(tap, .5 + a.xy * float2(1, -1) / 80.).xyz * f.settings.y;
        emit +=
            b * pow(max(min(peak(b), 1.56), .001), .54) * (.91 + .09 * nv) * smoothstep(7.30, 8.08, a.z);
    } else if (id == 3) {
        base *= 1. + .036 * sin(a.z * 62.8319) * (1. - smoothstep(.08, .30, fwidth(a.z)));
    } else if (id == 4) {
        if (a.z > -.01 || a.z < -1.59) {
            float2 p = .5 + a.xy * float2(1., -1.) / 74.;
            float4 g = (a.z > -.01) ? topPCB.sample(ink, p) : backPCB.sample(ink, p);
            g.b *= g.r;
            base = mix(base * .46, base * 1.26, g.r);
            base = mix(base, float3(.72, .87, .83), g.g);
            base = mix(base, float3(.77, .48, .105), g.b);
            rough = mix(.46, .26, g.b);
            metal = mix(.19, .85, g.b);
            base = mix(base, float3(.004, .006, .007), g.a);
        } else {
            base = float3(.075, .151, .09);
        }
    } else if (id == 5 || id == 6) {
        float3 c = led[clamp(int(o.channel + .5), 0, 75)].xyz;
        emit += c * f.more.y * (id == 5 ? 6.4 : .34);
    } else if (id == 7) {
        // Bare anodised shell / electronics. Register a rotating soft strip.
        base *= .978 + .044 * smoothnoise(33. * a.xy + float2(a.z));
    } else if (id == 8) { // Charging cell envelope, pouch laminate reference.
        base *= .990 + .02 * smoothnoise(a.xy * float2(.3, 35.));
        if (a.x > 22.8) {
            base = float3(.56, .234, .022);
            metal = .46;
            rough = .35;
        }
    } else if (id == 9) { // Warm grained surface of a notebook.
        float lines = abs(fract((a.y + 2.2) / 3.8) - .5);
        base *= .97 + .06 * smoothnoise(a.xy * 7);
        base *= 1. - .17 * (1. - smoothstep(0., .025, lines));
    } else if (id ==
               11) { // Speaker envelope. Terminations face the PCB. Diaphragm faces the grille (-Z).
        float2 p = a.xy - float2(32.2, .28);
        float rr = length(p);
        if (a.z > -4.94) {
            float2 edge = abs(p) - float2(3.9, 6.9);
            base = mix(float3(.035, .057, .072), float3(.48, .47, .46),
                       smoothstep(-.04, .09, max(edge.x, edge.y)));
            base += float3(.085, .095, .116) * (1. - smoothstep(.035, .095, abs(rr - 2.83)));
            base = mix(base, float3(.22, .28, .32), 1. - smoothstep(2.49, 2.6, rr));
            base *= 1. - .75 * (1. - smoothstep(.62, .67, rr));
            metal = .56;
            rough = .36;
        } else if (a.z < -8.59 && abs(p.y) < 6.5) {
            base = float3(.022, .031, .046);
            base += .32 * (1. - smoothstep(.06, .16, abs(rr - 3.33)));
            base += .10 * (1. - smoothstep(2.5, 3., rr));
            base += .36 * (1. - smoothstep(.88, 1.15, rr));
            rough = .42;
            metal = .55;
        }
    } else if (id == 12) {
        float2 uv = (a.xy - float2(0, 27.4)) / float2(15.4, 15.4);
        base *= 1. - .125 * smoothstep(.396, .41, max(abs(uv.x), abs(uv.y)));
    }
    float shadow = shadowFactor(w, nl, f, dm);
    if (f.studio.x == 0. && f.lx.w > 110.) {
        shadow = mix(shadow, shadowFactor(w, nl, f, dm, 25.), .71);
        shadow = .40 + .60 * shadow;
    }
    float3 spec = specular(re, rough, edge, edge2);
    if (id == 7) {
        float strip = exp(-pow(abs(.35 - re.x + .31 * re.y) * 4., 2.));
        spec += float3(1., .94, .82) * (.58 * strip + .145);
    }
    float key = mix(.26, 1., shadow);
    float3 fill = mix(float3(.62, .74, .89), float3(1., 1., 1.), .5 + .5 * q.y);
    float f0 = pow(saturate(1. - nv), 4.);
    float3 fresnel = mix(float3(.045), base, metal);
    fresnel = mix(fresnel, float3(1.), f0 * (1. - rough * .63));
    float3 rimA = mix(float3(.66, .83, 1.), edge, .65);
    float3 rimB = mix(float3(.87, .83, 1.), edge2, .6);
    float k1 = saturate(dot(q, safe(float3(-1., .51, -.54))));
    float k2 = saturate(dot(q, safe(float3(.95, .25, -.66))));
    float3 diff = fill * (.152 + .065 * q.y + .05 * nv) + nl * key * float3(1.08, 1.05, .985);
    diff += k1 * k1 * rimA * .49 + k2 * k2 * rimB * .38;
    float3 c = base * diff * (1. - metal * .78);
    c += spec * fresnel * (.5 + .5 * shadow);
    c += base * (1. - metal) * .22 * f.bounce.xyz * saturate(n.z);
    c += rimA * (.035 + .36 * metal) * pow(k1, 8.) + rimB * (.042 + .27 * metal) * pow(k2, 10.);
    c += mix(rimA, rimB, .5 + .5 * q.x) * (.08 + .26 * metal) * pow(1. - nv, 3.8);
    if (id == 1 || id == 2) {
        float lidLight = f.settings.x;
        if (id == 2)
            lidLight = max(.135, lidLight);
        if (id == 1)
            lidLight = mix(max(.26, lidLight), lidLight, smoothstep(6.6, 7.34, a.z));
        float rim = smoothstep(37., 40., r);
        float fall = saturate((a.z + 1.) / 8.);
        float3 kick = mix(float3(.52, .71, 1.), edge, .33);
        c +=
            kick * rim * fall * fall * (.22 + .54 * pow(abs(q.x), 3.)) * (1. - smoothstep(.53, .99, q.y));
        float night = 1. - smoothstep(.064, .32, lidLight);
        float3 tint = mix(float3(.46, .61, .82), rimA, .21);
        c *= lidLight * mix(float3(1.), tint, night * .88);
        // Soft broad reflections along the key and the edge of the diffuser.
        if (id == 2)
            c += .025 * rimA * (.51 + .49 * saturate(q.y)) * smoothstep(7.71, 8.22, a.z);
        if (id == 1 && a.z > 5.3)
            c += .018 * rimA * smoothstep(32., 39., r) * smoothstep(5.3, 7.34, a.z);
        c += pow(1. - nv, 3.2) * (.036 + .035 * shadow) * rimA;
    } else {
        if (id == 3 || id == 7) {
            float k = saturate(-a.z / 11.);
            // Grazing strip lights run down the radius of the lower housing.
            c *= max(f.settings.x, .66) * (id == 3 ? 1.08 : 1.);
            float strip =
                .13 + .38 * smoothstep(.22, .70, abs(q.x)) + .53 * exp(-pow(abs(q.x + .44) * 5., 2.));
            float3 side = mix(rimA, rimB, smoothstep(-.3, .42, q.x));
            if (id == 3)
                c += side * (.078 - .063 * k) * strip * (1. - abs(n.z)) * smoothstep(38.8, 40., r);
        } else
            c *= f.settings.x;
    }
    if (id == 14)
        c *= f.detail.z;
    if (id == 15 || id == 9) {
        float3 localWarm = float3(1., .81, .63);
        float bounce = saturate(dot(n, safe(float3(-w.x, -w.y, 12. - w.z))));
        c *= 3.11 * localWarm;
        c += base * localWarm * (.112 + .31 * bounce) * min(1., .29 + .77 * f.bounce.x);
    }
    if (f.studio.x == 0. && f.lx.w > 110.) {
        float3 eyeSpace = room(w - f.aim.xyz, f);
        float grazing = saturate(.34 + eyeSpace.y * .011 - eyeSpace.z * .002);
        c *= .62 + .73 * grazing;
        c += float3(.087, .14, .24) * pow(max(0., dot(q, safe(float3(.82, .89, .39)))), 4.);
        c += float3(.069, .083, .117) * pow(max(0., dot(q, safe(float3(-.77, .91, -.08)))), 4.);
        if (id == 4)
            c *= float3(.23, .50, .47);
    }
    c += emit;
    return half4(half3(max(c, 0.)), 1);
}

float grid2(float2 p, float px) {
    float2 h = abs(fract(p + .5) - .5);
    return (1. - smoothstep(.022, .022 + px, min(h.x, h.y))) * clamp(.54 / (px + .0001), 0., 1.);
}
float dashRing(float r, float at, float width, float px) {
    return 1. - smoothstep(width, width + px, abs(r - at));
}
float ridges(float2 a, float amplitude) {
    return sin(a.x * 1.2 + a.y * .52) + amplitude * sin(a.y * 1.93 + a.x * .41) +
           sin(a.x * .86 - a.y * 1.73) * .45 + .11 * sin(3.24 * a.x - a.y * 2.32);
}
float3 environment(float2 uv, constant Frame &f, texture2d<half> mr, depth2d<float> dm) {
    constexpr sampler tap(coord::normalized, filter::linear, address::clamp_to_edge);
    float2 d = (uv - float2(.5 + .5 * f.r.w, .5 - .5 * f.u.w)) * float2(f.aim.w, f.light.w);
    float2 coord = d / f.light.w;
    float2 p = coord;
    float style = f.studio.x;
    float3 a = f.sky.xyz, b = f.sky2.xyz;
    float3 bg = float3(.0011, .00195, .0041);
    float2 hotspot = p + float2(.11, .16);
    float2 cold = p - float2(.19, -.03);
    bg += f.sky.w * a * exp(-dot(hotspot, hotspot) * 5.1) + f.sky2.w * b * exp(-dot(cold, cold) * 4.7);
    bg += .0026 * a * exp(-pow(abs(p.x + .05 - p.y * .24), 2.) * 1.4);
    if (f.studio.x == 0. && f.lx.w > 110.) {
        bg += mix(a, b, .5 + .45 * sin(p.x * 2.)) *
              exp(-2.42 * p.x * p.x - 17. * (p.y + .06) * (p.y + .06)) * .054;
    }
    float beam = p.y + .26 - .22 * p.x;
    bg += a * float(.24) * f.sky.w * exp(-14. * beam * beam - 2.4 * p.x * p.x);
    float3 origin = f.aim.xyz + f.e.xyz * f.e.w;
    float3 ray = f.r.xyz * d.x - f.u.xyz * d.y - f.e.xyz * f.e.w;
    float3 pupil = f.r.xyz * f.detail.x + f.u.xyz * f.detail.y;
    origin += pupil;
    ray -= pupil;
    float t = (f.ly.w - origin.z) / min(-.001, ray.z);
    if (style > .5 && t > 0. && t < 6. && ray.z < -.001) {
        float3 loc = origin + t * ray;
        float2 xy = loc.xy;
        float rr = length(xy);
        float px = max(.001, f.aim.w / f.size.x * t);
        float angle = atan2(xy.y, xy.x);
        float radial = exp(-.000156 * rr * rr);
        float vign = exp(-4.5 * dot(coord, coord));
        float3 floorLight = bg;
        if (style == 2.) { // oiled walnut, warm lamp fall-off, oblique window light
            float2 q = xy * float2(.012, .19);
            q.y += .26 * sin(q.x * 4. + q.y * .474) + .43 * smoothnoise(q * float2(2, .3));
            float grain = smoothnoise(q) + .32 * smoothnoise(q * float2(4., 9.)) +
                          .125 * smoothnoise(q * float2(7., 27.));
            float strip = smoothstep(-28., -13., xy.x * .63 + xy.y + 16.);
            floorLight = float3(.102, .049, .028) * (.52 + .39 * grain) * (.50 + .71 * strip);
            floorLight +=
                float3(.42, .235, .088) * exp(-.00042 * pow(length(xy - float2(-66., 32.)), 2.));
        } else {
            floorLight += mix(float3(.001, .002, .004), a, .03) * radial * .19;
            if (style == 3.) {
                float2 g = xy / 10.;
                float v = grid2(g, px / 10.) + .48 * grid2(g * .2, px / 50.);
                floorLight += .067 * v * a * radial;
                floorLight += .07 * a * dashRing(rr, 47., .028, px) * radial;
            }
            if (style == 4.) {
                // A graphic level indicator on the desk, driven by the same music frame.
                float id = floor((angle + PI) * 108. / PI);
                float cell = abs(fract((angle + PI) * 108. / PI) - .5);
                float beat = f.more.z;
                float amp =
                    .76 * noise2(float2(id, 9.23)) + .24 * (.5 + .5 * sin(id * .2599 - 3. * f.size.w));
                float drive = max(.1, beat * (.23 + .8 * amp));
                float outBar = 43.3 + 13. * drive;
                float mask = (1. - smoothstep(.21, .265, cell)) * smoothstep(43., 43. + px, rr) *
                             (1. - smoothstep(outBar, outBar + px, rr));
                floorLight += mix(a, b, saturate(.5 + .5 * sin(angle * 2.3 + f.size.w))) * mask *
                              (.12 + beat * .33);
            }
            if (style == 5.) {
                float slots = .12 + 1. - smoothstep(.099, .119, abs(fract(angle * 36. / PI) - .5));
                floorLight +=
                    a * (dashRing(rr, 44.8, .04, px) * .36 + (dashRing(rr, 48., .6, px) * .162 * slots));
                floorLight += b * (.5 + .5 * sin(angle * 3. + f.size.w * 1.1)) * .023 *
                              exp(-pow(abs(rr - 47.) * .12, 2.));
            }
            if (style == 6.) {
                float2 path = (xy + float2(13., -31.)) * .055;
                float ht = ridges(path, .76);
                float z = abs(fract(ht * 4.) - .5);
                float line = (1. - smoothstep(.002, .055, z)) * .04 * radial;
                float major = 1. - smoothstep(.011, .02, abs(fract(angle * 6. / PI + .5) - .5));
                float tooth = 1. - smoothstep(.064, .098, abs(fract(angle * 90. / PI + .5) - .5));
                float ticks = (max(.23 * tooth * dashRing(rr, 45.5, .88, px),
                                   .52 * major * dashRing(rr, 45., 1.9, px)));
                floorLight += mix(a, float3(.7, .86, .96), .19) *
                              (line + ticks + .18 * dashRing(rr, 43., .029, px));
            }
        }
        float occ = smoothstep(28., 55., rr);
        float shadow = shadowFactor(loc, f.light.z, f, dm, 24.);
        float floorContact = mix(.58, 1., shadow) * mix(.10, 1., occ);
        float3 floorColor = floorLight * mix(1., floorContact, f.geometry.w);
        floorColor +=
            .037 * f.bounce.xyz * exp(-pow(abs(rr - 41.) * .078, 2.)) * f.geometry.w * max(.24, occ);
        if (f.studio.w > 0.) {
            float3 reflected = 0.;
            float2 vec = float2(.231, .973);
            float width = .0023 + .023 * saturate((rr - 40.) * .05);
            for (int j = 0; j < 16; j++) {
                vec = float2(-.73737 * vec.x + .67549 * vec.y, -.67549 * vec.x - .73737 * vec.y);
                float2 off = width * sqrt((j + .5) / 16.) * vec * float2(.54, 1.);
                reflected += float3(mr.sample(tap, uv + off).xyz);
            }
            floorColor += reflected * (f.studio.w / 16.) * (.45 + .55 * radial);
        }
        bg =
            mix(bg, floorColor, smoothstep(.0, .18, -ray.z / length(ray)) * (1. - smoothstep(2., 6., t)));
    }
    if (style == 7.) {
        // Pinpoint stars in the background plane of the three miniature scenes.
        float2 cell = uv * float2(f.size.x / f.size.y, 1.) * 14. + float2(-f.size.w * .019, 0);
        float2 id = floor(cell);
        float h = noise2(id);
        float2 u = fract(cell) - .22 - .56 * float2(h, noise2(id - 11.));
        float dist = length(u);
        if (h > .52)
            bg += mix(a, b, h) * (.08 + .24 * h) * (.56 + .41 * sin(f.size.w * 2.34 + 91. * h)) *
                  (.18 * exp(-dist * 25.) + exp(-dist * dist * 3500.));
    }
    return bg;
}

kernel void resolve(texture2d<half, access::read_write> dst [[texture(0)]],
                    texture2d<half, access::read> pixels [[texture(1)]],
                    depth2d<float, access::read> depth [[texture(2)]], depth2d<float> dm [[texture(3)]],
                    texture2d<half> mr [[texture(4)]], constant Frame &f [[buffer(0)]],
                    uint2 pix [[thread_position_in_grid]]) {
    uint s = uint(f.size.z);
    float2 uv = (float2(pix) + .5) / f.size.xy;
    float4 sum = 0.;
    uint2 sel = pix * s;
    float minz = 1.;
    for (uint i = 0; i < s; i++)
        for (uint j = 0; j < s; j++) {
            uint2 idx = pix * s + uint2(i, j);
            float4 c = float4(pixels.read(idx));
            float z = depth.read(idx);
            if (z < minz) {
                minz = z;
                sel = idx;
            }
            sum += c;
        }
    sum /= float(s * s);
    if (sum.a > .0) {
        float scale = f.e.w * .12 / max(1.e-6, 1. - minz);
        float ppm = f.size.x * s / f.aim.w * f.e.w / scale;
        float2 limit = f.size.xy * s - 1.;
        float ao = 0.;
        float2 vec = float2(.79, .613);
        for (int i = 0; i < 16; i++) {
            vec = float2(-.73737 * vec.x + .67549 * vec.y, -.67549 * vec.x - .73737 * vec.y);
            float delta = (i + 1.) / 16.;
            float jump = 2.5 + delta * delta * min(200., 6. * ppm);
            uint2 idx = uint2(clamp(float2(sel) + round(vec * jump), float2(0), limit));
            float wz = .12 * f.e.w / max(.000001, 1. - depth.read(idx));
            float d = scale - wz;
            float len = jump / ppm;
            ao += smoothstep(.06, .32, d - .76 * len) * (1. - smoothstep(1.4, 7.1, d));
        }
        sum.rgb *= 1. - .042 * ao;
    }
    if (sum.a < .999)
        sum.rgb += (1. - sum.a) * environment(uv, f, mr, dm);
    float3 integrated = max(sum.rgb, 0.) * f.studio.y;
    if (f.studio.z > .5)
        integrated += float3(dst.read(pix).rgb);
    dst.write(half4(half3(integrated), 1), pix);
}

constexpr sampler bilinear(coord::normalized, address::clamp_to_edge, filter::linear);
kernel void down(texture2d<half, access::write> dst [[texture(0)]], texture2d<half> src [[texture(1)]],
                 uint2 pix [[thread_position_in_grid]]) {
    float2 wh = float2(dst.get_width(), dst.get_height());
    float2 uv = (float2(pix) + .5) / wh;
    float2 d = .515 / wh;
    half4 s = src.sample(bilinear, uv) * .28h;
    s += (src.sample(bilinear, uv + d) + src.sample(bilinear, uv - d) +
          src.sample(bilinear, uv + float2(d.x, -d.y)) + src.sample(bilinear, uv + float2(-d.x, d.y))) *
         .105h;
    s += (src.sample(bilinear, uv + float2(d.x, 0)) + src.sample(bilinear, uv - float2(d.x, 0)) +
          src.sample(bilinear, uv + float2(0, d.y)) + src.sample(bilinear, uv - float2(0, d.y))) *
         .075h;
    dst.write(s, pix);
}
float3 halo(half4 c) {
    float3 a = float3(c.xyz);
    return a * smoothstep(.035, .7, peak(a));
}
kernel void finish(texture2d<half, access::write> out [[texture(0)]], texture2d<half> hdr [[texture(1)]],
                   texture2d<half> b1 [[texture(2)]], texture2d<half> b2 [[texture(3)]],
                   texture2d<half> b3 [[texture(4)]], texture2d<half> b4 [[texture(5)]],
                   texture2d<half> b5 [[texture(6)]], texture2d<half> b6 [[texture(7)]],
                   constant Frame &f [[buffer(0)]], uint2 pix [[thread_position_in_grid]]) {
    float2 uv = (float2(pix) + .5) / f.size.xy;
    float3 c = float3(hdr.sample(bilinear, uv).rgb);
    float3 glow = halo(b1.sample(bilinear, uv)) * .035 + halo(b2.sample(bilinear, uv)) * .035 +
                  halo(b3.sample(bilinear, uv)) * .046 + halo(b4.sample(bilinear, uv)) * .06 +
                  halo(b5.sample(bilinear, uv)) * .089 + halo(b6.sample(bilinear, uv)) * .17;
    c += glow * f.settings.z;
    c = mix(c, float3(b4.sample(bilinear, uv).rgb), f.more.w);
    float2 q = (uv - .5) * 1.55;
    c *= f.settings.w * (1. - .42 * smoothstep(.12, 1.1, dot(q, q)));
    c = 1. - exp(-max(c, 0.));
    c = select(1.055 * pow(max(c, .000001), float3(1. / 2.4)) - .055, c * 12.92, c <= .0031308);
    float dither = fract(52.982 * fract(dot(float2(pix), float2(.06711, .00584)))) - .5;
    out.write(half4(half3(saturate(c * f.more.x + dither * .0038)), 1), pix);
}
