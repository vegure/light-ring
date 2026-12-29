// Orthographic inspection views of the actual exported assemblies. All dimensions
// in mm. Studio environment and finish are illustrative, not radiometric data.
#define main reference_renderer_entry
#include "../render.cpp"
#undef main

namespace {
bool splitView = false;
bool lookingUp = false;
double ground = -12.50;

double tex(double x, double y, double s) {
    double n = sin(floor(x*s) * 47.771 + floor(y*s) * 92.017) * 167.98555;
    return n-floor(n);
}
V drawRay(V origin,V ray) {
    Hit hit=trace(origin,ray);
    if(hit.id<0) {
        double z=ground;
        V q=origin+ray*((z-origin.z)/ray.z);
        double k=(hypot(q.x,q.y)-40.);
        double shade=1.-.15*bell(max(k,0.)/13.5)-.34*bell(max(k,0.)/4.5);
        if (splitView) shade=1.-.15*bell(max(k+12,0.)/14.);
        shade*=.977+.018*tanh((q.y+q.x*.25)/27.);
        return V{.902,.916,.925}*shade;
    }
    const Facet &f=facets[hit.id];
    const Material &mat=scene[f.mat];
    V p=origin+ray*hit.d;
    V n=(f.na*(1.-hit.u-hit.v)+f.nb*hit.u+f.nc*hit.v).unit();
    if (abs(f.n.z)>.9999999) n=f.n;
    if (n.dot(ray)>0.) n=n*(-1.);
    V start=p+n*.002;
    double up=lookingUp?-1.:1.;
    V key=V{.45,.18,up} + horizontal*(-.81);
    V light=(key.unit()+randomBall()*.60).unit();
    V amb=(n+randomBall()).unit();
    Hit oc=trace(start,amb,12.);
    double ao=oc.id<0?1.:.08+.92*(1.-exp(-oc.d/3.5));
    double nk=max(0.,n.dot(light)), vn=max(0.,-n.dot(ray));
    Hit sh;
    if(nk>0.) sh=trace(start,light,84.);
    double att=sh.id>=0?.025:1.;
    V reflected=ray-n*(ray.dot(n)*2.);
    double rx=reflected.dot(horizontal), rz=reflected.z*up;
    double edge=pow(1.-vn,3.);
    double highlight=bell((rx-.12)/.16)*.65+bell((rx+.61)/.095)*1.3
        + .55*bell((rx-.77)/.095)+.4*bell((rz+.21)/.12);
    V albedo=mat.albedo;
    const auto &name=mat.name;
    double texture=tex(p.x+p.z,p.y-p.z,13);
    double surfacing=.92+.13*texture;
    double rim=max(0.,n.dot(V{-.5,1.,up*.17}.unit()));
    if (name=="rear") {
        double s=.60+.24*bell((p.x-24.)/21)+.17*bell((p.y-32.)/12);
        albedo=albedo*s;
    }
    if (name=="front"||name=="button") {
        double side=1.-abs(n.z);
        double pearl=.75+.14*bell((p.x+p.y*.45+21)/33.)+.08*side+.025*texture;
        albedo=albedo*pearl;
        return albedo*(ao*(.52+.54*nk*att+.37*rim))
             +V{.55,.74,.85}*(.05+.26*edge+.105*highlight);
    }
    double fill=.38+.74*nk*att+.40*rim;
    V tint=V{.83,.94,1.}*(.003+.015*rim);
    double spec=mat.gloss*(.32*highlight+.85*edge+.30*pow(max(0.,reflected.dot(light)),16.)*att);
    if(name.find("foot_")==0) spec*=.55;
    return (albedo*(surfacing*fill)+tint+white*spec)*ao;
}
}

int main(int argc,char **argv) {
    if(argc!=6) return 2;
    const string mode=argv[2];
    const bool inner=mode=="inside", board=mode=="board";
    splitView=mode=="stack";
    lookingUp=mode=="base";
    if(!splitView&&!lookingUp&&!inner&&!board&&mode!="assembled") return 2;
    int w=stoi(argv[3]),h=round(w*(splitView?1.56:board||inner?.99:.89)),spp=stoi(argv[4]);
    if(w<=0 || w>8192 || spp<=0 || spp>512) return 2;
    scene.clear();
    auto add=[&](string name,V c,double gl,double move=0.) {
        scene.push_back({name,c,gl,splitView?move:0.});
    };
    // All assembly meshes are used as exported. Inspection colours distinguish
    // the two light baffles. Connected parts stay together when separated.
    if(!board) {
        add("rear",{.036,.051,.070},.075,-39);
        add("retainers",{.105,.14,.16},.07,-53);
        add("nuts",{.68,.41,.14},.56,-47);
        for(int i=1;i<=4;++i) add("foot_"+to_string(i),{.018,.021,.025},.045,-53);
    }
    if(!inner&&!board){
        add("front",{.64,.72,.77},.18,69);
        add("button",{.54,.62,.71},.21,64);
        add("baffle",{.038,.39,.36},.09,17);
        add("tube",{.36,.44,.51},.1,49);
        add("upper",{.91,.45,.11},.11,41);
        add("spacers",{.72,.85,.86},.07,6);
        add("screws",{.87,.43,.074},.62,27);
        add("cushions",{.1,.42,.67},.09,35);
    }
    if(!board){
        add("cell_bond",{.25,.57,.50},.07);
        add("battery",{.42,.46,.50},.25);
        add("ntc_10k",{.036,.28,.26},.13);
        add("ntc_100k",{.52,.075,.063},.13);
        add("insulator",{.65,.49,.22},.20);
        add("lead_j2",{.72,.092,.053},.17);
        add("lead_j3",{.023,.029,.033},.14);
        add("lead_j4",{.85,.32,.049},.15);
        add("lead_j5",{.98,.65,.062},.15);
        add("lead_j13",{.29,.14,.76},.15);
        add("lead_j14",{.093,.49,.67},.15);
    }
    if(!inner){
        add("pcb",{.012,.145,.112},.08);
        add("usb",{.38,.42,.47},.62);
        add("usb_tongue",{.011,.016,.028},.08);
        add("pads",{.76,.45,.093},.55);
        add("switch",{.066,.084,.095},.16);
        add("leds",{.81,.82,.72},.06);
        add("lenses",{.95,.71,.28},.37);
        add("capacitors",{.58,.36,.17},.19);
        add("electronics",{.034,.047,.063},.12);
        add("power_amp",{.031,.26,.21},.17);
        add("module",{.35,.41,.48},.46);
        add("cell_terminations",{.42,.51,.55},.42);
        add("rt2",{.8,.16,.024},.12);
        add("rt2_bond",{.75,.75,.69},.10);
        add("rt2_j6",{.72,.22,.05},.13);
        add("rt2_j7",{.86,.68,.36},.13);
        add("rt2_supports",{.18,.39,.47},.10);
        if(!board)for(int i=1;i<=4;++i) add("edge_"+to_string(i),{.043,.57,.47},.09);
    }
    if(!board&&!inner&&scene.size()!=47)return 3;
    double angle=(splitView?15.:lookingUp?-53.:inner?65.:board?71.:34.)*PI/180;
    double phi=(splitView?-17.:lookingUp?27.:inner?-13.:board?-10.:23.)*PI/180.;
    horizontal=V{cos(phi),sin(phi),0}*(lookingUp?-1.:1.);
    ground=lookingUp?8.34:splitView?-65.50:board?-5.60:-12.50;
    eye=V{sin(phi)*cos(angle),-cos(phi)*cos(angle),sin(angle)};
    vertical=eye.cross(horizontal);
    // The shared STL decoder expects exploded=true to include all named
    // parts. Only the stack illustration uses nonzero offsets.
    exploded=true; tilt=0.; audio=false; interior=false;
    for(size_t i=0;i<scene.size();++i) {
        if(!splitView) scene[i].lift=0.;
        load(argv[1],(int)i);
    }
    build(0,(int)facets.size());
    vector<uint32_t> pixels(size_t(w)*h);
    double scale=(splitView?113.:board?87.:inner?95.:99.)/w;
    atomic<int> row=0;
    auto job=[&]{
        for(int y;(y=row++)<h;) for(int x=0;x<w;++x) {
            seed=0x811c9dc5u^(y*w+x+3)*0x9e3779b9u;
            V c{};
            for(int i=0;i<spp;i++) {
                double dx=(x+rnd()-w*.5)*scale,dy=(h*.5-y-rnd())*scale;
                V o=eye*300.+horizontal*dx+vertical*dy;
                o.z+=splitView?5.6:inner?-6.:board?-.85:-2.1;
                c=c+drawRay(o,eye*(-1.));
            }
            auto v=[&](double s) {
                s=max(0.,s/spp);
                if(s>.902)s=.902+.098*(1.-exp(-10.2*(s-.902)));
                return (uint32_t)round(255*pow(sat(s),1./2.2));
            };
            pixels[y*w+x]=0xff000000u | (v(c.x)<<16) | (v(c.y)<<8) | v(c.z);
        }
    };
    vector<thread> threads;
    for(int i=0;i<3;i++)threads.emplace_back(job);
    for(auto &t:threads)t.join();
    auto out=cairo_image_surface_create_for_data((unsigned char*)pixels.data(),CAIRO_FORMAT_ARGB32,w,h,w*4);
    auto code=cairo_surface_write_to_png(out,argv[5]);
    cairo_surface_destroy(out);
    return (int)code;
}

