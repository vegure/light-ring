// SLA screening, print coordinates in mm. Reuse only the STL and BVH code.
// c++ -std=c++17 -O3 walls.cpp -o /tmp/lr-walls
// /tmp/lr-walls output/stl/*.stl output/tools/*.stl output/adjust/*.stl > output/walls.csv
#define main unused_optical_program
#include "optics/trace.cpp"
#undef main
#include <cmath>
#include <limits>

struct Short {
    double t=1e8;
    V p{},normal{};
    void add(double d,V pt,V dir) {
        if (d<t) { t=d; p=pt; normal=dir; }
    }
};
int main(int argc,char** argv) {
    if(argc<2) throw std::runtime_error("expected binary STL file names");
    std::cout << "part,rays,opposing_hits,misses,min_opposing_mm,x_mm,y_mm,z_mm,nx,ny,nz,"
                 "area_under_0.79_mm2,area_under_0.99_mm2,area_under_1.19_mm2,"
                 "total_sampled_area_mm2,free_gap_under_0.49_mm2,min_opposing_air_gap_mm,gap_x_mm,gap_y_mm,gap_z_mm\n";
    std::cout << std::fixed << std::setprecision(6);
    for (int i=1;i<argc;i++) {
        Mesh m;
        std::string file=argv[i];
        m.load(file,0,0);
        if (m.faces.empty()) throw std::runtime_error("empty mesh");
        m.build(0,int(m.faces.size()));
        Random rng{77374419};
        long long samples=0,opposing=0,misses=0;
        double under[3]={},area=0,tight=0;
        Short wall,void_gap;
        for(const auto& f:m.faces) {
            V cr=f.e1.cross(f.e2);
            double a=.5*std::sqrt(cr.dot(cr));
            area+=a;
            // At least one internal witness per triangle. Unbiased weights
            // by triangle area. 100 additional samples/mm² on big faces.
            int n=1+int(a*100.);
            samples+=n;
            for(int j=0;j<n;j++) {
                double u=rng.u(),v=rng.u();
                if(u+v>1){u=1-u;v=1-v;}
                V p=f.a+f.e1*u+f.e2*v;
                V d=f.normal*(-1.0);
                double t=1.e8;
                const Face* g=m.trace({p,d},t);
                if (!g) { misses++; continue; }
                // Opposing normals within 10 degrees suppress false low
                // readings across a corner. Fillets need separate inspection.
                if (g->normal.dot(d) >= 0.984807753) {
                    ++opposing;
                    wall.add(t,p,d);
                    for(int r=0;r<3;r++) if(t<.79+.2*r) under[r]+=a/n;
                }
                t=2.0;
                g=m.trace({p,f.normal},t);
                if(g && g->normal.dot(d)>=0.984807753) {
                    void_gap.add(t,p,f.normal);
                    if(t<.49) tight+=a/n;
                }
            }
        }
        if (opposing==0 || misses>samples/10000+1)
            throw std::runtime_error("unreliable intersections in "+file);
        std::cout<<file.substr(file.find_last_of('/')+1)<<","<<samples<<","<<opposing<<","<<misses
        <<","<<wall.t<<","<<wall.p.x<<","<<wall.p.y<<","<<wall.p.z
        <<","<<wall.normal.x<<","<<wall.normal.y<<","<<wall.normal.z
        <<","<<under[0]<<","<<under[1]<<","<<under[2]<<","<<area<<","<<tight<<",";
        if (void_gap.t<2)
            std::cout<<void_gap.t<<","<<void_gap.p.x<<","<<void_gap.p.y<<","<<void_gap.p.z;
        else std::cout<<",,,";
        std::cout<<std::endl;
    }
    return 0;
}
