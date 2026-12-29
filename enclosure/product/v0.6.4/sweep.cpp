// Straight insertion test on STEP-derived triangle meshes (mm).
// A approaches B along +Z. For any XY overlap the first possible collision
// starts at the maximum of z_A - z_B, an affine function on a convex polygon.
// Vertical faces have zero projected area, so they alone cannot trap volume.
// stdin: one whitespace-separated "below.stl above.stl" pair per line.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <map>
#include <memory>
#include <string>
#include <vector>
using namespace std;
struct P { double x,y,z; };
double orient(P a,P b,P c){
  return (b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
}
struct Bounds{
  double x=1e6,y=1e6,z=1e6,X=-1e6,Y=-1e6,Z=-1e6;
  void add(P p){
    x=min(x,p.x);y=min(y,p.y);z=min(z,p.z);
    X=max(X,p.x);Y=max(Y,p.y);Z=max(Z,p.z);
  }
  bool potential(const Bounds& b, double threshold)const {
    return X>b.x && x<b.X && Y>b.y && y<b.Y && Z-b.z>threshold;
  }
};
struct Face {
  P v[3]; Bounds bounds;
  // Store CCW order, regardless of the original surface normal.
  double area;
  Face(P a,P b,P c):v{a,b,c},area(orient(a,b,c)){
    for(P q:v)bounds.add(q);
    if(area<0){swap(v[1],v[2]);area=-area;}
  }
  double zAt(P p)const{
    return v[0].z+(orient(v[0],p,v[2])*(v[1].z-v[0].z)
                  +orient(v[0],v[1],p)*(v[2].z-v[0].z))/area;
  }
};
struct Test{
  double worst=0; long long candidates=0; P where{};
  void test(const Face&a,const Face&b){
    if(!a.bounds.potential(b.bounds,worst))return;
    ++candidates;
    P current[10], clipped[10]; int n=3;
    copy_n(a.v,3,current);
    for(int e=0;e<3;e++){
      int m=0;
      P u=b.v[e],v=b.v[(e+1)%3];
      for(int i=0;i<n;i++){
        P s=current[i],t=current[(i+1)%n];
        double ds=orient(u,v,s),dt=orient(u,v,t);
        if(ds>=0)clipped[m++]=s;
        if((ds>0 && dt<0)||(ds<0 && dt>0)){
          double k=ds/(ds-dt);
          clipped[m++]={s.x+k*(t.x-s.x),s.y+k*(t.y-s.y),s.z+k*(t.z-s.z)};
        }
      }
      n=m;if(n<3)return;
      copy_n(clipped,n,current);
    }
    double area=0;
    for(int i=1;i+1<n;i++)area+=orient(current[0],current[i],current[i+1]);
    if(area<2e-10)return;
    for(int i=0;i<n;i++){
      P p=current[i];
      double d=p.z-b.zAt(p);
      if(d>worst){worst=d;where=p;}
    }
  }
};

struct Node{
  Bounds bb; size_t i,j;
  unique_ptr<Node>a,b;
  Node(vector<Face>&f,size_t first,size_t last):i(first),j(last){
    for(size_t k=i;k<j;++k)for(P p:f[k].v)bb.add(p);
    if(j-i<=8)return;
    bool x=(bb.X-bb.x)>(bb.Y-bb.y);
    size_t h=i+(j-i)/2;
    nth_element(f.begin()+i,f.begin()+h,f.begin()+j,[x](const Face&l,const Face&r){
      auto &u=l.bounds,&v=r.bounds;
      return x ? u.X+u.x<v.X+v.x : u.Y+u.y<v.Y+v.y;
    });
    a=make_unique<Node>(f,i,h);b=make_unique<Node>(f,h,j);
  }
  void check(const vector<Face>&f,const Face&p,Test& t)const{
    if(!p.bounds.potential(bb,t.worst))return;
    if(a){a->check(f,p,t);b->check(f,p,t);}
    else for(size_t k=i;k<j;++k)t.test(p,f[k]);
  }
};
struct Mesh{
  vector<Face> faces; unique_ptr<Node> root;
  explicit Mesh(string file){
    ifstream in(file,ios::binary);
    in.seekg(80);uint32_t n=0;in.read((char*)&n,4);
    if(!in || n==0 || n>10000000)throw runtime_error("bad STL: "+file);
    for(uint32_t i=0;i<n;++i){
      float f[12]; uint16_t attr;
      in.read((char*)f,sizeof(f));in.read((char*)&attr,2);
      if(!in)throw runtime_error("partial STL: "+file);
      Face tri({f[3],f[4],f[5]},{f[6],f[7],f[8]},{f[9],f[10],f[11]});
      if(tri.area>1e-11)faces.push_back(tri);
    }
    if(faces.empty())throw runtime_error("STL has no projected area");
    root=make_unique<Node>(faces,0,faces.size());
  }
};
int main(){
  Test self;
  self.test({{0,0,1},{2,0,1},{0,2,1}},{{.5,.5,0},{2,.5,2},{.5,2,1}});
  if(abs(self.worst-1)>1e-8)return 1;
  Test negative;
  negative.test({{0,0,1},{2,0,1},{0,2,1}},{{1,1,0},{2,1,0},{1,2,0}});
  if(negative.worst>0)return 1;
  map<string,Mesh> meshes;
  string from,to;
  cout<<setprecision(10);
  while(cin>>from>>to){
    auto& m=meshes.try_emplace(from,from).first->second;
    auto& n=meshes.try_emplace(to,to).first->second;
    Test t;
    for(auto&q:m.faces)n.root->check(n.faces,q,t);
    cout<<t.worst<<" "<<t.where.x<<" "<<t.where.y<<" "<<t.where.z<<" "<<t.candidates<<"\n";
  }
}
