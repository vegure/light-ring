"""Draw the README temperature figure directly from solver histories and field slices."""
import io
import zipfile
import numpy as np
from build import HERE, T, read_thermal

navy = "#0c2132"
muted = "#536975"
teal, amber, blue = "#006e66", "#b9471f", "#3165a8"
svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="814" viewBox="0 0 1440 814" role="img" aria-labelledby="title desc">',
       '<title id="title">普通木桌上活动一小时的温度与热点分布</title>',
       '<desc id="desc">满电，25 摄氏度。前 15 分钟中亮，之后低亮。PCB 峰值 40.92 度，电芯峰值 33.62 度，外壳峰值 32.35 度。下方三个截面均取第 3600 秒。</desc>',
       '<rect width="1440" height="814" rx="22" fill="#f3f7f8"/>',
       '<g font-family="Inter,Arial,PingFang SC,Microsoft YaHei,sans-serif" fill="'+navy+'">']
def text(x, y, value, size=22, color=navy, weight=500, anchor="start"):
    svg.append(f'<text x="{x}" y="{y}" font-weight="{weight}" font-size="{size}" fill="{color}" text-anchor="{anchor}">{value}</text>')

def line(x1, y1, x2, y2, color, width=1.5, dash=""):
    svg.append(f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash or "none"}"/>')

data = read_thermal()["desk"]
a = data["samples"]
text(58,64,"25 °C 木桌上的一小时",38,navy,700)
text(1380,62,"v0.6.10   /   满电起步   /   闭环热仿真",23,muted,500,"end")
def X(t): return 106 + t * 0.258
def Y(n): return 421 - (n - 25)*16
svg.append('<rect x="106" y="119" width="232.2" height="302" fill="#f5e7cc" opacity=".62"/>')
text(122,111,"中亮",21,amber,600)
text(356,111,"低亮",21,teal,600)
for t in (25,30,35,40):
    line(X(0),Y(t),X(3600),Y(t),"#bd694c" if t==40 else "#cbd8dd",1.5,"6 5" if t==40 else "")
    text(88,Y(t)+7,t,21,muted,500,"end")
text(60,129,"°C",21,muted)
for i in range(0,61,15):
    text(X(i*60),457,i,21,muted,500,"middle")
text(X(3600)-2,494,"时间 / 分钟",19,muted,500,"end")
line(X(900),119,X(900),421,"#b58853",1.5,"4 4")
text(X(900)+12,147,"15 分钟降档",19,"#805322")
for row,(title,color,k) in enumerate((("PCB 热点峰值",amber,1),("电芯热点峰值",teal,0),("外壳峰值",blue,2))):
    seq = [v[k]/100 for v in a]
    peak = max(seq)
    px,py=X(seq.index(peak)),Y(peak)
    path = " ".join(f"{X(t):.2f},{Y(seq[t]):.2f}" for t in range(0,3601,5))
    svg.append(f'<polyline points="{path}" stroke="{color}" stroke-linecap="round" stroke-width="4.5" stroke-linejoin="round" fill="none"/>')
    svg.append(f'<circle cx="{px}" cy="{py}" r="6" fill="{color}"/>')
    y=150+row*111
    line(1094,y-8,1122,y-8,color,5)
    text(1135,y,title,22,muted)
    text(1132,y+49,f"{peak:.2f} °C",38,color,700)
text(106,494,"40 °C 虚线是电芯设计目标。曲线取各部件每秒的最高温度。",20,muted)
line(55,519,1380,519,"#bbcbd0")
text(58,579,"第 3,600 秒",28,navy,700)
text(58,618,"同一时刻的温度截面",20,muted)
text(58,647,"统一色标   /   灯面俯视",20,muted)
stops=np.array([[32,61,115],[27,151,170],[142,209,176],[246,207,107],[229,111,76],[151,39,85]])
def col(n):
    i=max(0,min(99,n))
    return "#"+"".join(f"{round(np.interp(i,np.linspace(0,99,6),stops[:,k])):02x}" for k in range(3))
for i in range(100):
    svg.append(f'<rect x="{60+2.72*i:.1f}" y="686" width="2.86" height="14" fill="{col(i)}"/>')
text(60,734,"25 °C",19,muted)
text(332,734,"40 °C",19,muted,500,"end")
with zipfile.ZipFile(T/"reference/histories.zip") as archive:
    maps=np.load(io.BytesIO(archive.read("desk.npz")))
    for j,(layer,title) in enumerate([("L1","PCB 灯面铜层"),("skinA","电芯朝板面"),("rear","底座")]):
        mat=maps[layer][::-1]
        x=415+j*330
        svg.append(f'<g transform="translate({x} 538) scale(2.55)" shape-rendering="crispEdges">')
        by={}
        for y,row in enumerate(mat):
            for i,val in enumerate(row):
                if val==-32768: continue
                by.setdefault(col(round((int(val)-2500)*99/1500)),[]).append(f"M{i} {y}h1v1h-1z")
        for color,commands in by.items():
            svg.append(f'<path fill="{color}" d="{"".join(commands)}"/>')
        svg.append('</g>')
        text(x+107,790,f"{title}   {mat.max()/100:.2f} °C",21,navy,600,"middle")
svg.append('</g></svg>')
(HERE.parent/"images"/"thermal-v0.6.10.svg").write_text("\n".join(svg)+"\n",encoding="utf-8")
