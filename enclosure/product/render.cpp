// Light Ring: orthographic CPU renderer for the assembled STL set from build.py.
// All geometry and offsets use mm. LED shading is an illustrative colourway.
#include <cairo.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <string>
#include <thread>
#include <vector>
using namespace std;
struct V {
    double x = 0, y = 0, z = 0;
    double operator[](int i) const { return i == 0 ? x : (i == 1 ? y : z); }
    V operator+(V b) const { return {x + b.x, y + b.y, z + b.z}; }
    V operator-(V b) const { return {x - b.x, y - b.y, z - b.z}; }
    V operator*(V b) const { return {x * b.x, y * b.y, z * b.z}; }
    V operator*(double t) const { return {x * t, y * t, z * t}; }
    double dot(V b) const { return x * b.x + y * b.y + z * b.z; }
    V cross(V b) const { return {y * b.z - z * b.y, z * b.x - x * b.z, x * b.y - y * b.x}; }
    V unit() const { return *this * (1 / sqrt(max(dot(*this), 1e-30))); }
};
constexpr double PI = 3.141592653589793;
V white{1, 1, 1};
double sat(double x) { return clamp(x, 0., 1.); }
double bell(double x) { return exp(-x * x); }
V mix(V a, V b, double t) { return a + (b - a) * sat(t); }
struct Material {
    string name;
    V albedo;
    double gloss;
    double lift;
};
const Material materials[] = {
    {"front", {.66, .76, .83}, .16, 83},    {"button", {.52, .62, .71}, .23, 51},
    {"baffle", {.81, .85, .90}, .06, 26},   {"tube", {.14, .22, .26}, .09, 37},
    {"nuts", {.72, .41, .085}, .9, 54},     {"pcb", {.014, .143, .127}, .12, -4},
    {"switch", {.046, .059, .067}, .3, -4}, {"leds", {.88, .86, .79}, .1, -4},
    {"lenses", {.97, .63, .18}, .32, -4},   {"capacitors", {.63, .43, .23}, .3, -4},
    {"usb", {.36, .43, .5}, 1.05, -4},      {"usb_tongue", {.012, .017, .027}, .07, -4},
    {"module", {.43, .47, .51}, .67, -4},   {"electronics", {.048, .061, .08}, .1, -4},
    {"pads", {.95, .47, .10}, .7, -4},      {"battery", {.43, .5, .57}, .62, -31},
    {"rear", {.032, .056, .096}, .11, -65}, {"screws", {.75, .41, .088}, .9, -102}};
struct Facet {
    V a, b, c, n, na, nb, nc;
    int mat;
    V center() const { return (a + b + c) * (1. / 3); }
};
struct Box {
    V lo{1e6, 1e6, 1e6}, hi{-1e6, -1e6, -1e6};
    int begin, end, left = -1, right = -1;
    void add(V p) {
        lo = {min(lo.x, p.x), min(lo.y, p.y), min(lo.z, p.z)};
        hi = {max(hi.x, p.x), max(hi.y, p.y), max(hi.z, p.z)};
    }
    bool hit(V o, V inv, double dist) const {
        V a = (lo - o) * inv, b = (hi - o) * inv;
        return max({0., min(a.x, b.x), min(a.y, b.y), min(a.z, b.z)}) <=
               min({dist, max(a.x, b.x), max(a.y, b.y), max(a.z, b.z)}) + 1e-7;
    }
};
vector<Facet> facets;
vector<Box> tree;
bool exploded, underside, interior;
double tilt, azimuth, faceZ, rearH;
V eye, horizontal, vertical;

// Median-split BVH. Keep sharp creases and smooth the tessellated fillets.
int build(int a, int b) {
    Box box;
    box.begin = a;
    box.end = b;
    for (int i = a; i < b; i++) {
        auto &t = facets[i];
        box.add(t.a);
        box.add(t.b);
        box.add(t.c);
    }
    int id = tree.size();
    tree.push_back(box);
    if (b - a > 6) {
        V s = box.hi - box.lo;
        int axis = s.x > s.y ? 0 : 1;
        if (s.z > s[axis])
            axis = 2;
        int mid = a + (b - a) / 2;
        nth_element(facets.begin() + a, facets.begin() + mid, facets.begin() + b,
                    [=](const Facet &u, const Facet &v) { return u.center()[axis] < v.center()[axis]; });
        tree[id].left = build(a, mid);
        tree[id].right = build(mid, b);
    }
    return id;
}
void load(const string &dir, int id) {
    const auto &m = materials[id];
    if (interior && m.name != "front" && m.name != "rear")
        return;
    if (!exploded && m.name != "front" && m.name != "button" && m.name != "rear" && m.name != "screws" &&
        m.name != "usb" && m.name != "usb_tongue" && m.name != "tube" && m.name != "pcb")
        return;
    ifstream f(dir + "/" + m.name + ".stl", ios::binary);
    f.exceptions(ios::failbit | ios::badbit);
    f.seekg(80);
    uint32_t count;
    f.read((char *)&count, 4);
    auto key = [](V v) {
        return array<int, 3>{int(round(v.x * 10000)), int(round(v.y * 10000)), int(round(v.z * 10000))};
    };
    map<array<int, 3>, vector<V>> normals;
    int begin = facets.size();
    for (uint32_t i = 0; i < count; i++) {
        float q[12];
        f.read((char *)q, 48);
        f.ignore(2);
        auto point = [&](int j) {
            V v{q[j], q[j + 1], q[j + 2] + (exploded ? m.lift / cos(tilt) : 0.)};
            if (interior) {
                if (m.name == "front")
                    return V{-v.x, v.y, -v.z - 3.26} - horizontal * 45;
                return v + horizontal * 45;
            }
            return v;
        };
        V a = point(3), b = point(6), c = point(9), n = (b - a).cross(c - a).unit();
        if (n.dot(n) < .99)
            continue;
        facets.push_back({a, b, c, n, n, n, n, id});
        for (auto p : {a, b, c})
            normals[key(p)].push_back(n);
    }
    for (size_t i = begin; i < facets.size(); i++) {
        auto &t = facets[i];
        auto normal = [&](V p) {
            V sum{};
            for (auto n : normals[key(p)])
                if (t.n.dot(n) > .89)
                    sum = sum + n;
            return sum.unit();
        };
        t.na = normal(t.a);
        t.nb = normal(t.b);
        t.nc = normal(t.c);
    }
}
struct Hit {
    double d = 1e4;
    int id = -1;
    double u = 0, v = 0;
};
Hit trace(V o, V dir, double far = 1e4) {
    V inv{1 / (dir.x + 1e-30), 1 / (dir.y + 1e-30), 1 / (dir.z + 1e-30)};
    Hit h;
    h.d = far;
    int stack[64] = {0}, n = 1;
    while (n) {
        const Box &box = tree[stack[--n]];
        if (!box.hit(o, inv, h.d))
            continue;
        if (box.left >= 0) {
            stack[n++] = box.left;
            stack[n++] = box.right;
            continue;
        }
        for (int i = box.begin; i < box.end; i++) {
            const auto &t = facets[i];
            V ab = t.b - t.a, ac = t.c - t.a, p = dir.cross(ac), s = o - t.a;
            double det = ab.dot(p);
            if (abs(det) < 1e-12)
                continue;
            double u = s.dot(p) / det;
            if (u < 0 || u > 1)
                continue;
            V q = s.cross(ab);
            double v = dir.dot(q) / det;
            if (v < 0 || u + v > 1)
                continue;
            double d = ac.dot(q) / det;
            if (d > .0001 && d < h.d)
                h = {d, i, u, v};
        }
    }
    return h;
}
thread_local uint32_t seed;
double rnd() {
    seed ^= seed << 13;
    seed ^= seed >> 17;
    seed ^= seed << 5;
    return seed / 4294967296.;
}
V randomBall() {
    double a = rnd() * 2 * PI, z = 2 * rnd() - 1, r = sqrt(1 - z * z);
    return {r * cos(a), r * sin(a), z};
}
V halo(V p, V n) {
    double r = hypot(p.x, p.y), a = atan2(p.y, p.x);
    const V colors[] = {{.11, .26, 1.}, {.03, .78, 1.}, {.035, .95, .80}, {.10, .54, 1.}, {.45, .16, 1.},
                        {1., .18, .41}, {1., .51, .11}, {1., .26, .39},   {.55, .18, 1.}};
    V l{};
    for (int i = 0; i < 3; i++) {
        double d = r - array<double, 3>{15, 24, 34}[i], theta = (a + PI) * 9 / (2 * PI) + i * .87 + 2.6;
        int j = int(theta);
        double t = theta - j;
        V hue = mix(colors[j % 9], colors[(j + 1) % 9], t * t * (3 - 2 * t));
        double w = (.84 + .16 * cos(a * 2 + i + .2));
        double v = exp(-max(0., faceZ - p.z) * .58);
        l = l +
            (hue * (1.36 * bell(d / 2.02) + .34 * bell(d / 4.5)) + white * (.17 * bell(d / 1.05))) * (v * w);
    }
    return l * (.85 + .15 * abs(n.z));
}
V shade(V o, V ray) {
    Hit h = trace(o, ray);
    if (h.id < 0) {
        if (exploded)
            return {.96, .972, 1.00};
        // Shadow of the body on the studio floor, integrated over a large softbox.
        double z = underside ? faceZ + 1 : -rearH;
        V q = o + ray * ((z - o.z) / ray.z);
        V floorPoint = q;
        if (interior)
            q = q - horizontal * (q.dot(horizontal) < 0 ? -45 : 45);
        double r = hypot(q.x, q.y), edge = r - 38;
        double shadow = 1 - .74 * bell(max(0., edge) / 3.2) - .19 * bell(max(0., edge) / 18);
        double glow =
            (interior ? .64 : .36) + .75 * bell((floorPoint.x + 39) / 88) * bell((floorPoint.y - 12) / 83);
        return V{.028, .050, .087} * (shadow * glow) + V{.025, .062, .12} * (bell((r - 40) / 7) * .20);
    }
    auto &t = facets[h.id];
    auto &m = materials[t.mat];
    V p = o + ray * h.d, n = (t.na * (1 - h.u - h.v) + t.nb * h.u + t.nc * h.v).unit();
    if (abs(t.n.z) > .9999999)
        n = t.n;
    if (n.dot(ray) > 0)
        n = n * (-1);
    V orig = p + n * .002;
    V light = V{-.6, -.36, underside ? -1. : 1.}.unit(), rim = V{.4, 1, underside ? -.52 : .52}.unit();
    V aoRay = (n + randomBall()).unit();
    Hit ao = trace(orig, aoRay, 15.);
    double occ = ao.id < 0 ? 1 : .10 + .90 * (1 - exp(-ao.d / 3.8));
    double occlusion = occ;
    V lr = (light + randomBall() * .61).unit();
    Hit blocker = trace(orig, lr, exploded ? 19. : 70.);
    double shadow = blocker.id < 0 ? 1 : .17;
    double key = max(0., light.dot(n)) * shadow;
    double fill = max(0., rim.dot(n));
    double view = sat(-ray.dot(n));
    double edge = pow(1 - view, 3);
    V reflection = ray + n * (2 * view);
    auto spec = [&](V d, double power) { return pow(sat(d.unit().dot(reflection)), power); };
    V specular = V{.93, .98, 1} * (1.6 * spec({-.9, -.2, underside ? -1. : 1.}, 12) * shadow +
                                   1.42 * spec({-.6, 1, underside ? -.7 : .7}, 27) + .22 * edge) +
                 V{.61, .84, 1} * (2.1 * spec(rim, 54) + .48 * spec({1, .1, .4}, 24));
    V base = m.albedo;
    if (interior && m.name == "rear")
        base = base * 1.4;
    if (m.name == "front" || m.name == "button" || m.name == "rear" || m.name == "battery") {
        double localX = horizontal.dot(p);
        if (interior)
            localX += localX < 0 ? 45 : -45;
        double sheen = sat(.42 + localX * .012 + vertical.dot(p) * .009);
        base = base * (.60 + .55 * sheen);
        if (m.name == "battery")
            base = base * (.7 + .4 * bell((p.x + 9) / 9));
    }
    if (m.name == "battery" && p.x > 24.)
        base = {.96, .43, .04};
    if (exploded && m.name == "front")
        base = base * .83;
    if (m.name == "lenses" && n.z > .9)
        base = {1, .76, .21};
    V color =
        base * (V{.38, .43, .50} * (.53 + .47 * abs(n.z)) + V{.68, .64, .61} * key + V{.36, .45, .57} * fill);
    if (!exploded && !interior && m.name == "front") {
        V lit = halo(p, n);
        double power = max({lit.x, lit.y, lit.z});
        color = color * (.54 / (1 + power * 4.2)) + lit;
        color = color + V{.06, .17, .27} * (.16 * max(0., 1. - abs(n.z)));
    }
    if (!exploded && m.name == "button")
        color = color * .78 + halo(p, n) * .34;
    if (m.name == "rear") {
        double grain = .94 + .12 * rnd();
        color = color * grain + V{.075, .11, .15} * edge;
    }
    if (!exploded && !interior && m.name == "front") {
        color = color + V{.42, .64, .75} *
                            (.25 * bell((horizontal.dot(p) + 26) / 12) * bell((vertical.dot(p) - 14) / 13));
    }
    if (m.name == "usb_tongue")
        color = color * .35;
    if (m.name == "front" && !exploded && !interior)
        occlusion = .76 * occlusion + .24;
    return (color + specular * m.gloss) * occlusion;
}
// Vector callouts in projected mm. Projection is common to all seven levels.
void annotate(cairo_t *c, int width) {
    cairo_scale(c, width / 192., width / 192.);
    cairo_translate(c, 96, 128);
    auto colour = [&](int v) {
        cairo_set_source_rgb(c, (v >> 16) / 255., ((v >> 8) & 255) / 255., (v & 255) / 255.);
    };
    auto line = [&](double x, double y, double u, double v, int ink, double w) {
        colour(ink);
        cairo_set_line_width(c, w);
        cairo_move_to(c, x, -y);
        cairo_line_to(c, u, -v);
        cairo_stroke(c);
    };
    auto text = [&](double x, double y, string name, double size, int ink, bool bold = false,
                    bool right = false) {
        bool chinese = any_of(name.begin(), name.end(), [](unsigned char ch) { return ch >= 0xe0; });
        cairo_select_font_face(c, chinese ? "PingFang SC" : "Avenir Next", CAIRO_FONT_SLANT_NORMAL,
                               bold ? CAIRO_FONT_WEIGHT_BOLD : CAIRO_FONT_WEIGHT_NORMAL);
        cairo_set_font_size(c, size);
        cairo_text_extents_t ext;
        cairo_text_extents(c, name.c_str(), &ext);
        colour(ink);
        cairo_move_to(c, x - (right ? ext.x_advance : 0), -y);
        cairo_show_text(c, name.c_str());
    };
    const int dark = 0x112938, blue = 0x006f80, muted = 0x435f71, rule = 0x7596a5;
    text(-87, 115.2, "LIGHT RING", 6.5, dark, true);
    text(-40, 115.6, "整机爆炸装配图", 4.3, dark, true);
    text(87, 116, "V0.4    /    Ø80 mm", 3.8, blue, true, true);
    line(-87, 110, 87, 110, rule, .24);
    auto note = [&](int side, string no, string title, string desc, double x, double y, double lineY) {
        double start = side * 50, elbow = side * 43;
        line(start, lineY, elbow, lineY, rule, .22);
        line(elbow, lineY, x, y, rule, .22);
        colour(0xffffff);
        cairo_arc(c, x, -y, 1.2, 0, 2 * PI);
        cairo_fill(c);
        colour(blue);
        cairo_arc(c, x, -y, .83, 0, 2 * PI);
        cairo_fill(c);
        double anchor = side < 0 ? -87. : 50.;
        text(anchor, lineY + 2.6, no, 3.4, blue, true);
        text(anchor + 7, lineY + 2.5, title, 3.95, dark, true);
        line(anchor, lineY, anchor + 37, lineY, rule, .18);
        text(anchor, lineY - 4.9, desc, 2.92, muted);
    };
    note(-1, "01", "扩散前盖", "磨砂透光面  /  4 个螺母座", -29, 90, 91);
    note(-1, "02", "黄铜螺母", "4 颗  /  径向滑入侧槽", -24.17, 50, 56);
    note(1, "03", "中心按键帽", "直径 18 mm  /  法兰防脱", 6, 56, 60);
    note(1, "04", "隔光架", "双环  /  底部连筋定位", 26, 31, 30);
    note(-1, "05", "导音套", "硅胶管  /  对准前盖音孔", -17.55, 31.8, 29);
    note(-1, "06", "主电路板", "直径 74 mm  /  76 颗灯", -26, -4, -4);
    note(1, "07", "锂电池", "603450  /  含保护板", 19, -34, -34);
    note(-1, "08", "后盖", "电池仓  /  USB-C 开口", -32, -70, -70);
    note(1, "09", "黄铜螺丝", "M2 x 12  /  4 组紧固件", 24.2, -100, -103);
}
int main(int argc, char **argv) {
    if (argc != 6) {
        cerr << "Usage: render MESH_DIR front|exploded|back|inside WIDTH SAMPLES OUT.png\n";
        return 2;
    }
    const string mode = argv[2];
    exploded = mode == "exploded";
    underside = mode == "back";
    interior = mode == "inside";
    if (!exploded && !underside && !interior && mode != "front")
        return 2;
    int width = stoi(argv[3]),
        height = exploded   ? width * 4 / 3
                 : interior ? width / 2
                            : width * 3 / 4,
        spp = stoi(argv[4]);
    if (width < 100 || spp < 1)
        return 2;
    tilt = PI / 180 * (exploded ? 21 : interior ? 53 : underside ? -38 : 42);
    azimuth = PI / 180 * (exploded ? 18 : interior ? -18 : underside ? -29 : 25);
    eye = {sin(azimuth) * cos(tilt), -cos(azimuth) * cos(tilt), sin(tilt)};
    horizontal = {cos(azimuth), sin(azimuth), 0};
    vertical = eye.cross(horizontal);
    if (underside) {
        horizontal = horizontal * (-1);
        vertical = vertical * (-1);
    }
    for (unsigned i = 0; i < size(materials); i++)
        load(argv[1], i);
    for (const auto &t : facets) {
        if (t.mat == 0)
            faceZ = max(faceZ, max({t.a.z, t.b.z, t.c.z}));
        if (materials[t.mat].name == "rear")
            rearH = max(rearH, -min({t.a.z, t.b.z, t.c.z}));
    }
    build(0, facets.size());
    vector<uint32_t> pixels(size_t(width) * height);
    double scale = (exploded ? 192. : interior ? 194. : 117.) / width;
    atomic<int> row = 0;
    auto worker = [&] {
        for (int y; (y = row++) < height;) {
            for (int x = 0; x < width; x++) {
                seed = 0x811c9dc5u ^ (y * width + x + 3) * 0x9e3779b9u;
                V rgb{};
                for (int i = 0; i < spp; i++) {
                    double dx = (x + rnd() - width * .5) * scale;
                    double dy = (height * .5 - y - rnd()) * scale;
                    V o = eye * 350 + horizontal * dx + vertical * dy;
                    if (!exploded)
                        o.z += (faceZ - rearH) * .5;
                    rgb = rgb + shade(o, eye * (-1));
                }
                auto display = [&](double v) {
                    v = max(0., v / spp);
                    if (v > .78)
                        v = .78 + .22 * (1 - exp(-4.54 * (v - .78)));
                    return (uint32_t)round(255 * pow(sat(v), 1 / 2.2));
                };
                pixels[y * width + x] =
                    0xff000000u | (display(rgb.x) << 16) | (display(rgb.y) << 8) | display(rgb.z);
            }
        }
    };
    vector<thread> threads;
    for (unsigned i = 0; i < clamp(thread::hardware_concurrency(), 2u, 10u); i++)
        threads.emplace_back(worker);
    for (auto &t : threads)
        t.join();
    auto s = cairo_image_surface_create_for_data((unsigned char *)pixels.data(), CAIRO_FORMAT_ARGB32, width,
                                                 height, width * 4);
    auto c = cairo_create(s);
    if (exploded)
        annotate(c, width);
    cairo_status_t st = cairo_status(c);
    if (st == CAIRO_STATUS_SUCCESS)
        st = cairo_surface_write_to_png(s, argv[5]);
    cairo_destroy(c);
    cairo_surface_destroy(s);
    if (st != CAIRO_STATUS_SUCCESS) {
        cerr << cairo_status_to_string(st) << "\n";
        return 1;
    }
    cout << argv[5] << "  " << width << " x " << height << "\n";
}
