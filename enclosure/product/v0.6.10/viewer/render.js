// Frame axes and translations are in assembly millimetres.
// The first pass shades the original geometry. The second adds small-scale
// contact shading in screen coordinates without modifying the mesh.
function hardware(gl){
  function shader(type,source){
    const s=gl.createShader(type);gl.shaderSource(s,"#version 300 es\nprecision highp float;\n"+source);
    gl.compileShader(s);
    if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;
  }
  function make(v,f,names){
    const p=gl.createProgram();gl.attachShader(p,shader(gl.VERTEX_SHADER,v));
    gl.attachShader(p,shader(gl.FRAGMENT_SHADER,f));gl.linkProgram(p);
    if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));
    const u={p};for(const k of names.split(" "))u[k]=gl.getUniformLocation(p,k);return u;
  }
  const body=make(`
    layout(location=0) in vec3 pos;
    layout(location=1) in vec3 norm;
    layout(location=2) in vec2 flex;
    uniform float bend;
    uniform vec2 pad;
    uniform mat3 frame;
    uniform vec3 target;
    uniform float lift;
    uniform vec4 proj;
    uniform vec3 cut;
    out float side;
    out vec3 model;
    out vec3 normal;
    out vec3 point;
    void main(){
      model=pos;
      side=dot(cut.xy,pos.xy+flex*bend)-cut.z;
      point=frame*(pos+vec3(flex*bend,lift+pad.x*(pos.z-pad.y))-target);
      normal=frame*norm;
      gl_Position=vec4(point.xy*proj.xy+proj.zw,-point.z/172.,1.);
    }`,`
    in float side;
    in vec3 model;
    uniform vec2 lap;
    uniform vec2 radial;
    in vec3 normal;
    in vec3 point;
    uniform vec3 color;
    uniform float gloss;
    out vec4 frag;
    void main(){
      if(side>0.||length(model.xy)<radial.x||length(model.xy)>radial.y)discard;
      if(lap.x>0. && (model.z>lap.y+.00001 || length(model.xy)>lap.x))discard;
      vec3 n=normalize(normal);
      vec3 key=normalize(vec3(-0.54,0.81,0.47));
      vec3 rim=normalize(vec3(0.92,0.12,-0.35));
      vec3 look=vec3(0.,0.,1.);
      float facing=max(0.,n.z);
      float fres=pow(1.-min(1.,facing),3.);
      float light=.59 + .48*max(0.,dot(n,key)) + .23*max(0.,dot(n,rim)) + .14*facing;
      float sparkle=pow(max(0.,dot(n,normalize(key+look))),mix(25.,68.,gloss));
      float ribbon=pow(max(0.,dot(n,normalize(rim+look))),32.);
      float horizon=clamp(dot(point.xy,vec2(-.004,.006)),-.24,.26);
      float highlight=(.057+.33*gloss)*sparkle+(.073+.26*gloss)*ribbon;
      vec3 base=pow(color,vec3(.88))*(light+0.19*horizon);
      base+=vec3(.82,.92,1.)*(.06*fres+highlight+.022);
      base-=max(base-.90,vec3(0))*.68;
      frag=vec4(base,1.);
    }`,"target frame proj color gloss lift bend cut pad lap radial");
  const screen=make(`
    out vec2 uv;
    void main(){
      uv=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));
      gl_Position=vec4(2.*uv-1.,0.,1.);
    }`,`
    uniform sampler2D albedo;
    uniform highp sampler2D depth;
    uniform vec2 pixel;
    uniform float pxmm;
    in vec2 uv;
    out vec4 frag;
    void main(){
      vec4 paint=texture(albedo,uv);
      float d=texture(depth,uv).r;
      vec2 slope=vec2(dFdx(d),dFdy(d));
      if(d>.99999){frag=vec4(0);return;}
      vec2 dir=vec2(.913,.408);
      float shadow=0.;
      for (int i=0;i<20;i++){
        dir=mat2(-.7374,.6755,-.6755,-.7374)*dir;
        float v=(float(i)+1.)/20.;
        vec2 jump=round(dir*(1.45+v*v*min(92.,3.35*pxmm)));
        float dz=344.*(d-texture(depth,uv+jump*pixel).r);
        float planar=344.*dot(slope,jump);
        float r=length(jump)/pxmm;
        shadow+=smoothstep(.04,.65,(dz+clamp(planar,-r,r)-.016)/(r+.01))*
                (1.-smoothstep(1.5,10.,abs(dz)));
      }
      vec3 rgb=paint.rgb*max(.46,1.-.043*shadow);
      frag=vec4(rgb,1.);
    }`,"albedo depth pixel pxmm");
  function buffer(type,array){
    const buf=gl.createBuffer();gl.bindBuffer(type,buf);gl.bufferData(type,array,gl.STATIC_DRAW);
  }
  for(const m of shapes){
    m.vao=gl.createVertexArray();gl.bindVertexArray(m.vao);
    buffer(gl.ARRAY_BUFFER,m.v);
    buffer(gl.ELEMENT_ARRAY_BUFFER,m.i);
    gl.vertexAttribPointer(0,3,gl.FLOAT,false,16,0);gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(1,3,gl.BYTE,true,16,12);gl.enableVertexAttribArray(1);
    if(m.flex){
      buffer(gl.ARRAY_BUFFER,m.flex);
      gl.vertexAttribPointer(2,2,gl.FLOAT,false,0,0);gl.enableVertexAttribArray(2);
    }
  }
  gl.bindVertexArray(null);
  const fbo=gl.createFramebuffer(),texture=gl.createTexture(),depth=gl.createTexture();
  let width=0,height=0;
  function attach(t,depth){
    gl.bindTexture(gl.TEXTURE_2D,t);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D,0,depth?gl.DEPTH_COMPONENT24:gl.RGBA8,width,height,0,
      depth?gl.DEPTH_COMPONENT:gl.RGBA,depth?gl.UNSIGNED_INT:gl.UNSIGNED_BYTE,null);
    gl.framebufferTexture2D(gl.FRAMEBUFFER,depth?gl.DEPTH_ATTACHMENT:gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,t,0);
  }
  return function(move){
    // Bound colour, depth and overlay buffers even on HiDPI desktop displays.
    // Preserve the original triangle count at all camera distances.
    const ratio=Math.min(move ? .82:Math.max(window.devicePixelRatio,1.34),
      (move?960:2180)/Math.max(sw,sh),Math.sqrt((move?820000:1900000)/Math.max(1,sw*sh)),2.25);
    const w=Math.max(1,Math.round(sw*ratio)),h=Math.max(1,Math.round(sh*ratio));
    gl.bindFramebuffer(gl.FRAMEBUFFER,fbo);
    if(w!==width||h!==height){
      view.width=width=w;view.height=height=h;
      attach(texture,false);attach(depth,true);
      if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error("Unable to create depth target");
    }
    gl.viewport(0,0,w,h);gl.enable(gl.DEPTH_TEST);gl.enable(gl.CULL_FACE);
    gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.useProgram(body.p);
    gl.uniform3fv(body.cut,cutPlane());gl.uniform3fv(body.target,center);
    gl.uniformMatrix3fv(body.frame,false,[right[0],up[0],eye[0],right[1],up[1],eye[1],right[2],up[2],eye[2]]);
    gl.uniform4f(body.proj,2*scale/sw,2*scale/sh,2*cx/sw-1,1-2*cy/sh);
    // Slider reveals selected underlying layers without changing any 3D position.
    gl.enable(gl.SCISSOR_TEST);
    for(const [m,lift,rMin,rMax] of drawItems()){
      gl.uniform1f(body.bend,displacement(m));
      gl.uniform2f(body.lap,lapMask(m)?bridges[0].radius:0,cell.underside);
      gl.scissor(0,0,visibleWidth(m,w),h);gl.uniform2f(body.pad,padGain(m),padSeat);
      gl.bindVertexArray(m.vao);gl.uniform1f(body.lift,lift);
      gl.uniform2f(body.radial,rMin,rMax);
      gl.uniform3fv(body.color,paintOf(m));gl.uniform1f(body.gloss,m.gloss);
      gl.drawElements(gl.TRIANGLES,m.i.length,m.stride===2?gl.UNSIGNED_SHORT:gl.UNSIGNED_INT,0);
    }
    gl.disable(gl.SCISSOR_TEST);
    gl.bindVertexArray(null);gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    gl.disable(gl.DEPTH_TEST);gl.disable(gl.CULL_FACE);
    gl.useProgram(screen.p);
    gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,texture);
    gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,depth);
    gl.uniform1i(screen.albedo,0);gl.uniform1i(screen.depth,1);
    gl.uniform2f(screen.pixel,1/w,1/h);gl.uniform1f(screen.pxmm,scale*ratio);
    gl.drawArrays(gl.TRIANGLES,0,3);gl.activeTexture(gl.TEXTURE0);
  }
}
// Canvas software fallback for browsers without WebGL2.
function software(ctx){
  for(const m of shapes){
    m.pos=new Float32Array(m.v.buffer,0,4*m.vertices);
    m.n=new Int8Array(m.v.buffer,0,16*m.vertices);
    m.scan=new Float32Array(4*m.vertices);
    m.side=new Float32Array(m.vertices);
  }
  let img,zbuf;
  return function(move){
    const ratio=Math.min((move?580:1440)/Math.max(sw,sh),move ? .8:1.5);
    const w=Math.max(1,Math.ceil(sw*ratio)),h=Math.max(1,Math.ceil(sh*ratio));
    if(!img||img.width!==w||img.height!==h){
      view.width=w;view.height=h;
      img=ctx.createImageData(w,h);zbuf=new Float32Array(w*h);
    }
    const [ux,uy,q0]=cutPlane(),slice=cutting();
    const out=img.data;out.fill(0);zbuf.fill(-1e9);
    for(const [m,lift,rMin,rMax] of drawItems()){
      const pts=m.pos,n=m.n,a=m.scan,indices=m.i,lastX=visibleWidth(m,w)-1;
      const bend=displacement(m),gain=padGain(m),lap=lapMask(m);
      const [r,g,b]=paintOf(m).map(f=>255*Math.pow(f,.88));
      for(let i=0;i<pts.length;i+=4){
        let x=pts[i]-center[0],y=pts[i+1]-center[1],z=pts[i+2]+lift-center[2]+gain*(pts[i+2]-padSeat);
        if(m.flex){x+=m.flex[i/2]*bend;y+=m.flex[i/2+1]*bend}
        if(slice)m.side[i/4]=(x+center[0])*ux+(y+center[1])*uy-q0;
        a[i]=ratio*(cx+scale*(right[0]*x+right[1]*y+right[2]*z));
        a[i+1]=ratio*(cy-scale*(up[0]*x+up[1]*y+up[2]*z));
        a[i+2]=eye[0]*x+eye[1]*y+eye[2]*z;
        const k=4*i+12;
        x=n[k]/127;y=n[k+1]/127;z=n[k+2]/127;
        const nx=right[0]*x+right[1]*y+right[2]*z,ny=up[0]*x+up[1]*y+up[2]*z,nz=eye[0]*x+eye[1]*y+eye[2]*z;
        a[i+3]=.57+.5*Math.max(0,-.5*nx+.78*ny+.5*nz)+.18*Math.max(0,nx)+.19*nz;
      }
      for(let k=0;k<indices.length;k+=3){
        const i=indices[k]*4,j=indices[k+1]*4,l=indices[k+2]*4;
        const x=a[i],y=a[i+1],x1=a[j],y1=a[j+1],x2=a[l],y2=a[l+1],u=x1-x,v=y1-y,p=x2-x,q=y2-y;
        const det=u*q-v*p;if(det>=-1e-6)continue;
        const x0=Math.max(0,Math.ceil(Math.min(x,x1,x2))),x3=Math.min(lastX,Math.max(x,x1,x2));
        const y0=Math.max(0,Math.ceil(Math.min(y,y1,y2))),y3=Math.min(h-1,Math.max(y,y1,y2));
        if(x0>x3||y0>y3)continue;
        for(let sy=y0;sy<=y3;sy++)for(let sx=x0;sx<=x3;sx++){
          const fx=sx-x,fy=sy-y,u1=(fx*q-fy*p)/det,u2=(fy*u-fx*v)/det,u0=1-u1-u2;
          if(Math.min(u0,u1,u2)<-1e-6)continue;
          if(slice&&u0*m.side[i/4]+u1*m.side[j/4]+u2*m.side[l/4]>0)continue;
          const z=u0*a[i+2]+u1*a[j+2]+u2*a[l+2],addr=sy*w+sx;
          if(z<=zbuf[addr])continue;
          if(lap||rMin>0||rMax<100){
            const value=s=>u0*pts[i+s]+u1*pts[j+s]+u2*pts[l+s];
            const r=Math.hypot(value(0),value(1));
            if(lap&&(value(2)>cell.underside+.00001||r>bridges[0].radius)||r<rMin||r>rMax)continue;
          }
          const f=u0*a[i+3]+u1*a[j+3]+u2*a[l+3];
          zbuf[addr]=z;out[4*addr]=r*f+7;out[4*addr+1]=g*f+8;out[4*addr+2]=b*f+9;out[4*addr+3]=255;
        }
      }
    }
    ctx.putImageData(img,0,0);
  }
}
