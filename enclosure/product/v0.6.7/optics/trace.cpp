// Incoherent optical transport in millimetres. One photon packet per trial.
// Based on v0.6.6 optics/trace.cpp, with independent lower/upper opaque
// rings and a receiver partition defined at the lid. Built and driven by simulate.py. Requires C++17 and a little-endian host.
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace {
constexpr double pi = 3.141592653589793, eps = 1e-6;
struct V {
    double x,y,z;
    double operator[](int i) const { return i==0?x:(i==1?y:z); }
    V operator+(V b) const { return {x+b.x,y+b.y,z+b.z}; }
    V operator-(V b) const { return {x-b.x,y-b.y,z-b.z}; }
    V operator*(double f) const { return {x*f,y*f,z*f}; }
    double dot(V b) const { return x*b.x+y*b.y+z*b.z; }
    V cross(V b) const { return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x}; }
    V unit() const { return *this*(1/std::sqrt(dot(*this))); }
};
struct Ray { V p,d; };
struct Random {
    uint64_t state;
    double u() { // SplitMix64, open interval
        uint64_t a = (state += 0x9e3779b97f4a7c15ULL);
        a = (a^(a>>30))*0xbf58476d1ce4e5b9ULL;
        a = (a^(a>>27))*0x94d049bb133111ebULL;
        return (double((a^(a>>31))>>12)+.5)*0x1p-52;
    }
    V around(V n, double c) {
        V a = (std::abs(n.x)>.8?V{0,1,0}:V{1,0,0}).cross(n).unit();
        double phi=2*pi*u(), s=std::sqrt(std::max(0.,1-c*c));
        return a*(s*std::cos(phi))+n.cross(a)*(s*std::sin(phi))+n*c;
    }
};
struct Face {
    V a, e1, e2, normal, centre;
    int mat;
    bool hit(Ray r, double &t) const {
        V h=r.d.cross(e2);
        double det=e1.dot(h);
        if(std::abs(det)<1e-16) return false;
        V v=r.p-a;
        double u=v.dot(h)/det;
        if(u<0||u>1) return false;
        V q=v.cross(e1);
        double w=r.d.dot(q)/det;
        if(w<0||u+w>1) return false;
        double s=e2.dot(q)/det;
        if(s<=eps||s>=t) return false;
        t=s; return true;
    }
};
struct Bounds {
    V lo{1e9,1e9,1e9},hi{-1e9,-1e9,-1e9};
    void add(V p) {
        lo={std::min(lo.x,p.x),std::min(lo.y,p.y),std::min(lo.z,p.z)};
        hi={std::max(hi.x,p.x),std::max(hi.y,p.y),std::max(hi.z,p.z)};
    }
    void grow(const Face &f) { add(f.a); add(f.a+f.e1); add(f.a+f.e2); }
    double area() const { V s=hi-lo; return s.x*(s.y+s.z)+s.y*s.z; }
    bool hit(V p, V inv, double t) const {
        double near=0;
        for(int i=0;i<3;i++){
            double a=(lo[i]-p[i])*inv[i], b=(hi[i]-p[i])*inv[i];
            near=std::max(near,std::min(a,b)); t=std::min(t,std::max(a,b));
        }
        return t>=near;
    }
};
struct Node { Bounds box; int first=0,count=0,axis=0,right=0; };
struct Mesh {
    // Keep the cylindrical escape test of v0.6.4, expanding only for
    // translucent geometry (e.g. a new lower clip or rebate).
    double lower=-1.30, radius=40.01;
    std::vector<Face> faces;
    std::vector<Node> nodes;
    void load(const std::string& file,int mat,double dz){
        std::ifstream in(file,std::ios::binary);
        in.exceptions(std::ios::failbit|std::ios::badbit);
        uint32_t n;
        in.seekg(80); in.read(reinterpret_cast<char*>(&n),4);
        for(uint32_t i=0;i<n;i++) {
            float f[12]; in.read(reinterpret_cast<char*>(f),48); in.ignore(2);
            auto vertex=[&](int j){
                if(mat<2){
                    lower=std::min(lower,f[j+2]+dz-.01);
                    radius=std::max(radius,std::hypot(double(f[j]),double(f[j+1]))+.01);
                }
                return V{f[j],f[j+1],f[j+2]+dz};
            };
            V a=vertex(3),b=vertex(6),c=vertex(9);
            if(mat>=2 && std::max({a.z,b.z,c.z})<-.001) continue;
            V e=b-a,h=c-a,N=e.cross(h);
            if(N.dot(N)<1e-26) continue;
            faces.push_back({a,e,h,N.unit(),(a+b+c)*(1./3),mat});
        }
    }
    // Binned surface-area heuristic. Avoids splitting large flat lid triangles.
    int build(int start,int end,int depth=0) {
        int me=int(nodes.size());
        Node n; n.first=start; n.count=end-start;
        Bounds centres;
        for(int i=start;i<end;i++){n.box.grow(faces[i]);centres.add(faces[i].centre);}
        nodes.push_back(n);
        if(n.count<=5||depth>=60) return me;
        double best=n.box.area()*(n.count-1), split=0;
        int axis=-1;
        for(int a=0;a<3;a++) {
            constexpr int bins=12;
            double lo=centres.lo[a], step=(centres.hi[a]-lo)/bins;
            if(step<1e-8) continue;
            Bounds b[bins], left,right;
            int count[bins]={}, num=0;
            double cost[bins]={};
            for(int i=start;i<end;i++){
                int j=std::min(bins-1,int((faces[i].centre[a]-lo)/step));
                b[j].grow(faces[i]); count[j]++;
            }
            for(int j=0;j<bins-1;j++){
                if(count[j]){left.add(b[j].lo);left.add(b[j].hi);num+=count[j];}
                cost[j]=left.area()*num;
            }
            num=0;
            for(int j=bins-1;j>=1;j--){
                if(count[j]){right.add(b[j].lo);right.add(b[j].hi);num+=count[j];}
                double c=cost[j-1]+right.area()*num;
                if(c<best){best=c;axis=a;split=lo+j*step;}
            }
        }
        if(axis<0) return me;
        auto i=faces.begin();
        int mid=std::partition(i+start,i+end,[&](const Face& f){return f.centre[axis]<split;})-i;
        if(mid==start||mid==end) return me;
        nodes[me].count=0;nodes[me].axis=axis;
        nodes[me].first=build(start,mid,depth+1);
        nodes[me].right=build(mid,end,depth+1);
        return me;
    }
    const Face* trace(Ray r,double &t) const {
        auto inverse=[](double a){return a==0?1e30:1/a;};
        V inv{inverse(r.d.x),inverse(r.d.y),inverse(r.d.z)};
        int stack[64]={0}, k=1;
        const Face* h=nullptr;
        while(k){
            const Node& n=nodes[stack[--k]];
            if(!n.box.hit(r.p,inv,t)) continue;
            if(n.count){
                for(int i=n.first; i<n.first+n.count;i++)
                    if(faces[i].hit(r,t)) h=&faces[i];
            }else{
                bool reverse=r.d[n.axis]<0;
                stack[k++]=reverse?n.first:n.right;
                stack[k++]=reverse?n.right:n.first;
            }
        }
        return h;
    }
};

// Materials 0 and 1 are the translucent cover and key.
// Other surfaces use independent grey diffuse reflectances.
struct Model {
    Mesh mesh;
    double top, index, mus, mua, g, beam, bypass, wall_pass;
    std::vector<double> reflect;
};
constexpr int lamps=76, side=336; // 84 mm full field, 0.25 mm per pixel
enum {OUTER, MIDDLE, INNER, CENTRE, STRAY, POLYMER, BAFFLE, OTHER, LIMIT, LOST,
      CONE, REFLECTED, NOMINAL_OUT, CONTOUR_OUT, COUNT};
// Paired tests bin the same 0.25-mm pixel centres as the static report,
// storing only sector totals. 0xffff is outside the four bands.
constexpr int sectors=4*72;
std::array<uint16_t,side*side> bins;
struct Result {
    std::array<uint32_t,COUNT> counts{};
    std::vector<uint32_t> map;
    std::array<uint32_t,sectors> profile{};
    bool paired=false;
    void record(V p,V d,bool bounce, double bypass) {
        double r2=p.x*p.x+p.y*p.y;
        counts[r2>=29*29?OUTER:r2>=19.5*19.5?MIDDLE:r2>=10.5*10.5?INNER:CENTRE]++;
        // Fixed radial boundary, plus the continuous upper wall projected onto the lid.
        // The lower support ears do not define the viewing regions.
        if(r2>=28.5*28.5){
            counts[NOMINAL_OUT]++;
            double x=p.x+9.7476,y=p.y+26.7812;
            if(x*x+y*y>=bypass*bypass) counts[CONTOUR_OUT]++;
        }
        if (std::max(std::abs(p.x),std::abs(p.y)) > 42.0001)
            throw std::runtime_error("Receiver outside the 84 mm field");
        int x=std::clamp(int((p.x+42)*4),0,side-1);
        int y=std::clamp(int((42-p.y)*4),0,side-1);
        if(!map.empty()) map[y*side+x]++;
        if(paired && bins[y*side+x]<sectors) profile[bins[y*side+x]]++;
        if(d.z>=std::sqrt(.75)){
            counts[CONE]++;
            if(!map.empty()) map[(y+side)*side+x]++;
        }
        if(bounce) counts[REFLECTED]++;
    }
};
double fresnel(double eta,double ci,double &ct){
    double k=1-eta*eta*(1-ci*ci);
    if(k<=0) return 1;
    ct=std::sqrt(k);
    double rs=(eta*ci-ct)/(eta*ci+ct),rp=(ci-eta*ct)/(ci+eta*ct);
    return .5*(rs*rs+rp*rp);
}
void run(const Model& m,V source,Random& rng,Result& res) {
    // Uniform emitting disc on the CAD lens. Lambertian when beam=1.
    double phi=2*pi*rng.u(), rho=.82*std::sqrt(rng.u());
    Ray ray{source+V{rho*std::cos(phi),rho*std::sin(phi),.84001},
            rng.around({0,0,1},std::pow(rng.u(),1/(1+m.beam)))};
    auto& c=res.counts;
    bool reflected=false,top_exit=false;
    int medium=-1;
    V& d=ray.d;
    V& p=ray.p;
    for(int j=0;j<768;j++){
        double free_path=medium<0?1e6:-std::log(rng.u())/(m.mus+m.mua);
        const Face* f=m.mesh.trace(ray,free_path);
        if(!f && medium<0){
            if(top_exit && d.z>0) res.record(p,d,reflected,m.bypass);
            else c[STRAY]++;
            return;
        }
        p=p+d*free_path;
        if(!f){
            if(p.z<m.mesh.lower || p.z>m.top+1.01 || p.x*p.x+p.y*p.y>m.mesh.radius*m.mesh.radius){
                c[LOST]++;return;
            }
            if(rng.u()*(m.mus+m.mua)<m.mua){c[POLYMER]++;return;}
            // Henyey-Greenstein phase function.
            double g=m.g,h=(1-g*g)/(1-g+2*g*rng.u());
            double cos_t=g==0?2*rng.u()-1:(1+g*g-h*h)/(2*g);
            d=rng.around(d,std::clamp(cos_t,-1.,1.));
            continue;
        }
        top_exit=false;
        V n=f->normal;
        if(d.dot(n)>0) n=n*(-1);
        if(f->mat>=2){
            // Different solids may touch. A ray meeting metal at an internal
            // interface reflects into the same medium or is absorbed there.
            double u=rng.u()-m.reflect[f->mat];
            if(u>=0){
                // Optional stress test only. Transfer a small fraction through
                // a white solid along the incident chord, then scatter at the
                // opposite wall. With an intervening contact, absorb instead.
                // Baseline is opaque and follows exactly the old random stream.
                if(medium<0 && f->mat<=3 && u<m.wall_pass){
                    double chord=1e6;
                    const Face* far=m.mesh.trace(ray,chord);
                    if(far && far->mat==f->mat){
                        p=p+d*chord;
                        V normal=far->normal;
                        if(normal.dot(d)<0) normal=normal*(-1);
                        d=rng.around(normal,std::sqrt(rng.u()));
                        continue;
                    }
                }
                c[f->mat<=3?BAFFLE:OTHER]++;return;
            }
            d=rng.around(n,std::sqrt(rng.u())); reflected=true;
            continue;
        }
        if(medium>=0 && f->mat!=medium){c[LOST]++; return;}
        double eta=medium>=0?m.index:1/m.index;
        double ci=std::min(1.,-d.dot(n)),ct=0;
        if(rng.u()<fresnel(eta,ci,ct)){
            d=d+n*(2*ci); reflected=true;
        }else{
            d=(d*eta+n*(ci*eta-ct)).unit();
            medium=medium<0?f->mat:-1;
            // Save only clear-to-infinity exits on the forward surfaces.
            top_exit=medium<0 && p.z>m.top-1.5 && n.z<-.25;
            if(top_exit && d.z>0 && p.z>=m.top+1-1e-5){
                res.record(p,d,reflected,m.bypass);return;
            }
            if(medium<0 && p.z<eps && d.z<0){c[OTHER]++;return;}
        }
    }
    c[LIMIT]++;
}

void check(const Model& m){
    // Analytical normal incidence and total internal reflection.
    double c=0,r=(m.index-1)/(m.index+1);
    if(std::abs(fresnel(1/m.index,1,c)-r*r)>1e-12 || fresnel(m.index,.35,c)!=1)
        throw std::runtime_error("Fresnel check");
    // Confirm nearest intersections against a brute-force scan.
    Random rng{9671};
    for(int i=0; i<48; i++){
        Ray r{{70*rng.u()-35,70*rng.u()-35,.9+4*rng.u()},
              rng.around({0,0,1},2*rng.u()-1)};
        double a=1e3,b=a;
        m.mesh.trace(r,a);
        for(auto& face:m.mesh.faces) face.hit(r,b);
        if(std::abs(a-b)>1e-7) throw std::runtime_error("BVH check");
    }
}
}

int main(){
    std::cin.exceptions(std::ios::failbit|std::ios::badbit);
    Model m;
    int threads,nmat;
    std::cin>>threads>>nmat>>m.top>>m.index>>m.mus>>m.mua>>m.g>>m.beam>>m.bypass>>m.wall_pass;
    m.reflect.resize(nmat);
    for(int i=0;i<nmat;i++){
        std::string name;double dz;
        std::cin>>std::quoted(name)>>m.reflect[i]>>dz;
        m.mesh.load(name,i,dz);
    }
    if(m.mesh.faces.empty()) throw std::runtime_error("empty scene");
    m.mesh.build(0,int(m.mesh.faces.size()));
    V sources[lamps]{};int count[lamps];
    for(int i=0;i<lamps;i++) std::cin>>sources[i].x>>sources[i].y>>count[i];
    uint64_t seed;int maps,blocks=1;
    std::cin>>seed>>maps;
    if(maps) check(m);
    if(maps==2){
        std::string path;
        std::cin>>blocks>>std::quoted(path);
        if(blocks<2||blocks>128) throw std::runtime_error("Invalid block count");
        std::ifstream src(path,std::ios::binary);
        src.exceptions(std::ios::failbit|std::ios::badbit);
        src.read(reinterpret_cast<char*>(bins.data()),sizeof(bins));
        for(int v:count) if(v<blocks || v%blocks) throw std::runtime_error("Invalid trials");
    }
    std::vector<Result> results(lamps*blocks);
    std::atomic<int> next{0};
    auto worker=[&](){
        for(int k;(k=next++)<lamps;){
            const uint64_t start=seed+0xd1342543de82ef95ULL*(k+1);
            if(maps==2){
                // Reset the stream for each light path. A longer history in
                // one geometry cannot change the launch of the next ray.
                for(int b=0;b<blocks;b++){
                    auto& r=results[k*blocks+b];
                    r.paired=true;
                    int n=count[k]/blocks;
                    for(int i=0;i<n;i++){
                        Random rng{start + 0x94d049bb133111ebULL*(b*n+i+1)};
                        run(m,sources[k],rng,r);
                    }
                }
            }else{
                auto& r=results[k];
                if(maps) r.map.resize(2*side*side);
                Random rng{start};
                for(int i=0;i<count[k];i++) run(m,sources[k],rng,r);
            }
        }
    };
    std::vector<std::thread> pool;
    for(int i=1;i<threads;i++) pool.emplace_back(worker);
    worker();
    for(auto &t:pool) t.join();
    for(auto& r:results){
        std::cout.write(reinterpret_cast<char*>(r.counts.data()),COUNT*sizeof(uint32_t));
        if(maps==2) std::cout.write(reinterpret_cast<char*>(r.profile.data()),sizeof(r.profile));
        if(maps==1) std::cout.write(reinterpret_cast<char*>(r.map.data()),r.map.size()*sizeof(uint32_t));
    }
}

