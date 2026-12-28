# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25","scipy>=1.10","pillow>=10"]
# ///
"""Verify raw ledgers, then compare the two assemblies at fixed receiver positions."""
import argparse
import csv
import json
import os
from pathlib import Path
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter
from simulate import HERE, OLD, STIMULI, SEATS, HOLES, CPL, FIELDS, RINGS, SIDE, padded, sha

TAGS = ("v0.6.6", "v0.6.7", "v0.6.7-repeat", "v0.6.6-repeat")
RID = ("outer", "middle", "inner")
GRID = (np.arange(SIDE) + .5 - SIDE/2) / 4
X, Y = np.meshgrid(GRID, -GRID)
R = np.hypot(X, Y)
A = np.degrees(np.arctan2(Y, X)) % 360
ANGLES = ((A+2.5)//5).astype(int) % 72
SITES = {"holes":HOLES, "seats":SEATS, "top":[90], "mic":[250]}
ZONES = {"edge":(30,32), "main":(32.5,35.5)}
CASES = ("rainbow","bands","middle","spot")
TITLES = ("中亮彩虹","三色分圈","中圈白光","D137 绿光")
REFS = [f"D{i}" for i in range(101,177)]


def table(path, fields, rows):
    with path.open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(fields.split())
        for row in rows:
            out.writerow([round(v, 7) if isinstance(v, (float, np.floating)) else v for v in row])


def read(data, tag):
    old = tag.startswith(TAGS[0])
    folder = OLD/"data" if old else data
    code = OLD if old else HERE
    info = json.loads((folder/"new.json").read_text())
    assert info["geometry"]["mechanical_version"] == tag.split("-")[0][1:]
    assert info["geometry"]["pcb_version"] == "0.6.2"
    assert info["cpl"] == sha(CPL)
    assert info["transport"] == sha(code/"trace.cpp")
    assert info["driver"] == sha(code/"simulate.py")
    assert info["frames"] == sha(STIMULI/"frames.c")
    if not old:
        assert info["side_px"] == SIDE and info["pixel_mm"] == .25
        assert sha(data/"frames.csv") == sha(OLD/"data/frames.csv")
        for group, root in (("reference",OLD/"data"),("results",data)):
            for name, digest in info[group].items():
                assert sha(root/name) == digest, name
    with (folder/"new.csv").open() as f:
        log = list(csv.DictReader(f))
    sets = {}
    for key in info["cases"]:
        rows = [r for r in log if r["case"] == key]
        assert [r["reference"] for r in rows] == REFS
        n = np.array([int(r["emitted"]) for r in rows])
        counts = np.array([[int(r[k]) for k in FIELDS] for r in rows])
        assert np.all(counts[:, :10].sum(1) == n)
        assert counts[:, 8:10].sum() < n.sum()*.0001
        assert (counts[:, 13] <= counts[:, 12]).all()
        assert (counts[:, 12] <= counts[:, 0]+counts[:, 1]).all()
        sets[key] = (counts, n)
    repeat = tag.endswith("-repeat")
    counts, n = sets["repeat" if repeat else "main"]
    with np.load(folder/("repeat.npz" if repeat else "new.npz")) as z:
        led = z["xy_mm"]
        loc = np.array([[float(d["x_mm"]),float(d["y_mm"])] for d in log[:76]])
        assert np.allclose(led,loc,atol=1e-6,rtol=0)
        assert np.array_equal(z["emitted"],n)
        f,t = z["face"],z["cone"]
        if old:
            f, t = padded(f), padded(t)
        assert f.shape == t.shape == (76,SIDE,SIDE) and (t <= f).all()
        assert np.array_equal(f.sum((1,2)), counts[:,:4].sum(1))
        assert np.array_equal(t.sum((1,2)), counts[:,10])
    radius = 40 if old else 42
    assert not np.any(f[:, R>radius+np.sqrt(2)/8+1e-5])
    # Pixel-centre partition is a separate check of the packet classifier.
    contour = (R>=28.5) & (np.hypot(X+9.7476,Y+26.7812)>=info["baseline"]["sound_bypass_mm"])
    for k,mask in ((12,R>=28.5),(13,contour)):
        err = (f[:,mask].sum(1).astype(float)-counts[:,k])/n
        assert abs(err).max()<.002
    return dict(info=info, radius=radius, runs=sets, led=led, samples=n, raw=counts,
                face=f/n[:,None,None], cone=t/n[:,None,None])


def bins(image, n, mask, directions):
    """Estimate relative density and counting noise, keeping unequal lamp weights."""
    window = mask & np.isin(ANGLES,np.array(directions)//5)
    total = image[:,mask].sum(1)
    local = image[:,window].sum(1)
    p = local.sum()/total.sum()
    scale = 100*mask.sum()/window.sum()
    # First-order variance of a ratio of counts. Numerator is a subset of denominator.
    var = (((1-p)**2*local + p**2*(total-local) - (local-p*total)**2)/(n-1)).sum()
    return [int(window.sum()), int(np.rint(local@n)), local.sum()*100/36,
            total.sum()*100/36, scale*p, scale*np.sqrt(var)/total.sum()]


def directional(runs):
    """Adjacent-ring spill within receiver sectors, independent of the source angle.

    Main table uses exact ray positions. These local counts are reconstructed
    from saved 0.25 mm pixels and should only be compared like for like.
    """
    probes = SITES | {str(k):[k] for k in (*HOLES,*SEATS)}
    masks = [R>=28.5, (R>=19.5)&(R<28.5), (R>=10.5)&(R<19.5), R<10.5]
    for tag,run in zip(TAGS,runs,strict=True):
        for src,section in enumerate(RINGS):
            intensity=run["face"][section]
            n=run["samples"][section]
            face=intensity.sum((1,2))
            bins=np.array([[np.bincount(ANGLES[m],weights=im[m],minlength=72)
                            for im in intensity] for m in masks])
            assert np.allclose(bins.sum((0,2)),face,atol=1e-11)
            for site,directions in probes.items():
                flux=bins[:,:,np.array(directions)//5].sum(2)
                adj=flux[1] if src!=1 else flux[0]+flux[2]
                total=flux.sum(0)
                p=adj.sum()/total.sum()
                var=(((1-p)**2*adj+p**2*(total-adj)-(adj-p*total)**2)/(n-1)).sum()
                yield [tag,RID[src],site,int(np.rint(adj@n)),int(np.rint(total@n)),
                       adj.sum()*100/len(n),total.sum()*100/len(n),
                       p*100,100*np.sqrt(var)/total.sum()]


def analyse(data, runs):
    assert all(np.allclose(d["led"], runs[0]["led"]) for d in runs)
    accounts, transfers, profiles, summaries, sites = [],[],[],[],[]
    for tag,run in zip(TAGS,runs):
        if not tag.endswith("-repeat"):
            for case,(counts,n) in run["runs"].items():
                c = counts/n[:,None]
                accounts.append([tag,case,n.sum(),*counts[:,:10].sum(0),
                                 c[:,:4].sum(1).mean()*100])
                for i,section in enumerate(RINGS):
                    part = c[section]
                    for boundary,k in (("fixed",12),("contour",13)):
                        a = part[:,:4].copy()
                        a[:,0] = part[:,k]
                        a[:,1] = part[:,0]+part[:,1]-part[:,k]
                        assert a.min()>=-1e-12
                        forward = a.sum()
                        adj = a[:,0]+a[:,2] if i==1 else a[:,1]
                        p = adj.sum()/forward
                        var = (((1-p)**2*adj+p**2*(a.sum(1)-adj)-(adj-p*a.sum(1))**2)/(n[section]-1)).sum()
                        transfers.append([tag,case,boundary,RID[i],forward*100/len(a),
                                          *list(a.sum(0)*100/forward),p*100,100*np.sqrt(var)/forward])
        for band,(lo,hi) in ZONES.items():
            mask = (R>=lo)&(R<hi)
            locs = SITES | {str(a):[a] for a in (*SITES["holes"], *SITES["seats"])}
            for channel in ("face","cone"):
                for loc,angles in locs.items():
                    stats = bins(run[channel][:36],run["samples"][:36],mask,angles)
                    sites.append([tag,channel,band,loc,*stats])
        for section,band,lo,hi in ((RINGS[0],"edge",30,32),(RINGS[0],"main",32.5,35.5),
                                     (RINGS[1],"middle",22.5,25.5),(RINGS[2],"inner",13.5,16.5)):
            f = run["face"][section]
            index = (R>=lo)&(R<hi)
            vals,angles = f[:,index],ANGLES[index]
            area = np.bincount(angles)
            density = np.bincount(angles,weights=vals.sum(0))/area
            rel = 100*density/vals.sum()*index.sum()
            noise = (vals/run["samples"][section,None]).sum(0)
            shot = np.sqrt((np.bincount(angles,weights=noise)/area**2).mean())/density.mean()
            profiles.extend([tag,band,k*5,v] for k,v in enumerate(rel))
            summaries.append([tag,band,lo,hi,100*density.std()/density.mean(),rel.min(),
                              rel.max(),5*rel.argmin(),5*rel.argmax(),100*shot])
    table(data/"accounting.csv","geometry case emitted "+" ".join(FIELDS[:10])+" equal_led_front_pct",accounts)
    table(data/"transfer.csv","geometry case boundary source front_pct outer_pct middle_pct inner_pct centre_pct adjacent_pct se_pp",transfers)
    table(data/"regions.csv","geometry channel band location pixels packets window_of_emitted_pct band_of_emitted_pct relative_density_pct se_pp",sites)
    table(data/"profile.csv","geometry band degrees relative_density_pct",profiles)
    table(data/"uniformity.csv","geometry band lo_mm hi_mm cv_pct min_pct max_pct min_deg max_deg shot_noise_pct",summaries)
    table(data/"directional.csv","geometry source site adjacent_packets front_packets adjacent_of_emitted_pct front_of_emitted_pct adjacent_in_sector_pct se_pp",directional(runs))
    return sites, profiles, transfers


def frames(data):
    with (data/"frames.csv").open() as f:
        rows = list(csv.DictReader(f))
    for key in CASES:
        px = [r for r in rows if r["frame"] == key]
        assert [r["reference"] for r in px] == [f"D{i}" for i in range(101, 177)]
        rgb = np.array([[int(r[k]) for k in "rgb"] for r in px])
        assert rgb.min() >= 0 and rgb.max() <= 255 and rgb.sum()*12/255 <= 250
        yield rgb


def project(transport, rgb, radius, size=840):
    image = np.einsum("ic,ijk->jkc", rgb, transport)
    smooth = gaussian_filter(image, sigma=(2.4, 2.4, 0))
    z = np.maximum(0, -np.expm1(-235*smooth) - .002)
    z = np.where(z <= .0031308, z*12.92, 1.055*z**(1/2.4)-.055)
    z *= np.clip((radius-R)*4+.5, 0, 1)[:, :, None]
    return Image.fromarray(np.uint8(np.rint(z*255))).resize((size, size), Image.Resampling.LANCZOS)


# Supply CJK_FONT for machines without these system fonts.
@lru_cache(None)
def font(size):
    for p in (os.getenv("CJK_FONT", ""), "/System/Library/Fonts/Hiragino Sans GB.ttc",
              "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "C:/Windows/Fonts/msyh.ttc"):
        if p and Path(p).is_file():
            return ImageFont.truetype(p, size)
    raise ValueError("Set CJK_FONT to a Chinese TrueType font")


def label(draw, x, y, msg, size, ink, anchor="lm", bold=False):
    draw.text((x, y), msg, font=font(size), fill=ink, anchor=anchor, stroke_width=int(bold),
              stroke_fill=ink)


BG, FG, MUTED, DIM, CYAN, AMBER = "#09111D","#F7FAFF","#C3D1E1","#304355","#73E9D7","#FCC282"
VERSIONS = ("v0.6.6","v0.6.7")
WALLS = ("80 mm","84 mm")
WHITE = np.zeros((76,3), dtype=int)
WHITE[:36] = 29
assert WHITE.sum()*12/255 <= 250


def disk(page, image, cx, cy, size, radius):
    r = round(size*radius/84)
    c = size//2
    mask = Image.new("L",(size,size))
    ImageDraw.Draw(mask).ellipse((c-r,c-r,c+r-1,c+r-1),fill=255)
    page.paste(image.resize((size,size),Image.Resampling.LANCZOS),(cx-c,cy-c),mask)
    g = ImageDraw.Draw(page)
    g.ellipse((cx-r-5,cy-r-5,cx+r+5,cy+r+5),outline=DIM,width=2)


def views(both, fw, path):
    page=Image.new("RGB",(2112,1416),BG)
    g=ImageDraw.Draw(page)
    label(g,58,56,"LIGHT RING    /    光学仿真      01",27,CYAN)
    label(g,56,128,"两种外径下的灯面出光",54,FG,bold=True)
    label(g,2052,122,"同一比例    ·    固定曝光    ·    USB-C 朝下",28,MUTED,"rm")
    g.line((58,186,2054,186),DIM,2)
    for i,(key,rgb,title) in enumerate(zip(CASES,fw,TITLES)):
        cx=436+463*i
        label(g,cx,238,title,34,FG,"mm",True)
        amps=rgb.sum()*12/255
        label(g,cx,287,f"RGB  {amps:.2f} mA" if amps<1 else f"RGB  {amps:.1f} mA",25,MUTED,"mm")
        for j,d in enumerate(both):
            cy=554+465*j
            if not i:
                label(g,54,cy-40,VERSIONS[j],34,(AMBER,CYAN)[j],bold=True)
                label(g,54,cy+17,WALLS[j],29,FG)
            im=project(d["cone"],rgb,d["radius"])
            if not i and j==1:
                im.save(path/"rainbow.png")
            disk(page,im,cx,cy,400,d["radius"])
    g.line((58,1270,2054,1270),DIM,2)
    label(g,58,1317,"亮度为相对值。取正面法线 30° 内的出射光，前盖和按键的散射参数尚待实测。",28,FG)
    label(g,58,1368,"彩虹、指南针校准中圈与逐灯绿光取自固件。三色分圈是对照输入。电流只计发光通道。",25,MUTED)
    page.save(path/"compare.png")


def windows(both, sites, path):
    page=Image.new("RGB",(1960,1480),BG)
    g=ImageDraw.Draw(page)
    label(g,64,54,"LIGHT RING    /    光学仿真      02",26,CYAN)
    label(g,62,128,"外圈白光下的螺钉和压垫方位",52,FG,bold=True)
    label(g,1896,125,"RGB 各 29 码    ·    36 颗灯    ·    固定曝光",27,MUTED,"rm")
    names=("螺钉","压垫","顶部","导音管")
    coords={a:(np.cos(np.deg2rad(a)),-np.sin(np.deg2rad(a))) for values in SITES.values() for a in values}
    for j,d in enumerate(both):
        cx,cy=504+952*j,622
        colour=(AMBER,CYAN)[j]
        label(g,cx,218,VERSIONS[j]+"    "+WALLS[j],37,colour,"mm",True)
        disk(page,project(d["cone"],WHITE,d["radius"]),cx,cy,620,d["radius"])
        for a,(dx,dy) in coords.items():
            g.line((cx+320*dx,cy+320*dy,cx+332*dx,cy+332*dy),colour,3)
            label(g,cx+365*dx,cy+354*dy,str(a)+"°",22,MUTED,"mm")
        label(g,cx-399,1030,"相对通量密度",24,MUTED)
        for k,name in enumerate(names):
            label(g,cx-53+k*133,1030,name,25,MUTED,"mm")
        for i,(key,b) in enumerate(ZONES.items()):
            y=1099+76*i
            g.rounded_rectangle((cx-419,y-33,cx+419,y+33),radius=10,fill="#132337")
            label(g,cx-399,y,("内缘","主带")[i]+f"    R {b[0]}–{b[1]} mm",22,FG)
            for k,loc in enumerate(SITES):
                val=next(row[-2] for row in sites if row[:4]==[TAGS[j],"face",key,loc])
                label(g,cx-53+k*133,y,f"{val:.1f}%",31,colour,"mm",True)
    g.line((64,1263,1896,1263),DIM,2)
    label(g,64,1314,"螺钉位于 50°、130°、230°、310°。两版压垫取 20°、110°、200°、290°。顶部为 90°，导音管为 250°。",28,FG)
    label(g,64,1370,"各取 ±2.5°。螺钉与压垫分别合并四个窗口，两版取相同方位。各版以同一半径带的全周平均为 100%。",27,FG)
    label(g,64,1428,"图像仅显示正面 30° 内的出光，表格统计全部正面出光。颜色与透光率待实测。",24,MUTED)
    page.save(path/"outer.png")


def charts(profiles, transfers, path):
    page=Image.new("RGB",(1872,1520),"white")
    g=ImageDraw.Draw(page)
    ink,sub,line="#0E2437","#52687C","#D3DEE6"
    cols=("#B64E21","#007969")
    label(g,68,49,"LIGHT RING    /    光学仿真      03",26,cols[1])
    label(g,66,120,"固定分区下的串光与外圈均匀度",51,ink,bold=True)
    label(g,68,191,"每次只点亮一圈。按半径 28.5、19.5、10.5 mm 分区，百分比以该圈全部正面出光为分母。",27,sub)
    for j,tag in enumerate(TAGS[:2]):
        left=68+j*888
        label(g,left,278,tag+"    "+WALLS[j],34,cols[j],bold=True)
        label(g,left,351,"点亮",26,sub)
        for col,k in enumerate(("外圈","中圈","内圈","中心","相邻合计")):
            label(g,left+156+139*col,351,k,26,sub,"mm")
        for i,ring in enumerate(RID):
            row=next(r for r in transfers if r[:4]==[tag,"main","fixed",ring])
            cy=426+84*i
            label(g,left,cy,("外圈","中圈","内圈")[i],28,ink,bold=True)
            for col,value in enumerate(row[5:10]):
                cx=left+156+139*col
                bg="#EDF3F7" if col==i else ("#FBECE2","#E0F4F1")[j] if col==4 else "#FFFFFF"
                g.rectangle((cx-66,cy-37,cx+66,cy+37),fill=bg)
                label(g,cx,cy,"<0.01%" if 0 < value<.005 else f"{value:.2f}%",25,cols[j] if col==4 else ink,"mm",col==4)
    g.line((66,682,1806,682),line,2)
    label(g,66,739,"外圈白光沿圆周的变化",37,ink,bold=True)
    for j,tag in enumerate(TAGS[:2]):
        label(g,1360+239*j,739,"━   "+tag,29,cols[j],bold=True)
    label(g,68,802,"每 5° 比较单位面积上的正面出光。100% 表示同一半径带的平均值，纵轴范围见刻度。",26,sub)
    left,right=315,1780
    xx=lambda a:left+(right-left)*a/360
    for i,key in enumerate(("edge","main")):
        cy=999+i*298
        delta=max(abs(row[3]-100) for row in profiles if row[1]==key and row[0] in TAGS[:2])
        s=max(10, int(np.ceil(delta/10))*5)
        a,b=100-2*s,100+2*s
        yy=lambda val:cy+110-(val-a)/(b-a)*220
        label(g,64,cy-28,("外圈内缘","外圈主带")[i],28,ink,bold=True)
        lo,hi=ZONES[key]
        label(g,64,cy+22,f"{lo}–{hi} mm",22,sub)
        for angle in (*HOLES, *SEATS, 90, 250):
            x=xx(angle)
            g.rectangle((x-11,cy-110,x+11,cy+110),fill="#E1F0EE" if angle in SEATS else "#E9EFF3")
            label(g,x,cy+137,f"{angle}°",20,sub,"mm")
        for v in range(a,b+1,s):
            y=yy(v)
            g.line((left,y,right,y),"#97AFBA" if v==100 else line,2)
            label(g,left-15,y,f"{v}%",22,sub,"rm")
        for j,tag in enumerate(TAGS[:2]):
            values=[(xx(row[2]),yy(row[3])) for row in profiles if row[:2]==[tag,key]]
            values.append((right,values[0][1]))
            g.line(values,cols[j],4,joint="curve")
    label(g,68,1481,"角度从右侧 0° 逆时针增加。青色标出压垫，灰色标出安装孔、顶部和导音管，曲线包含采样波动。",24,sub)
    page.save(path/"transfer.png")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data",type=Path,default=HERE/"data")
    ap.add_argument("--out",type=Path,default=HERE/"images")
    args=ap.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    runs=[read(args.data,t) for t in TAGS]
    sites,profiles,transfers=analyse(args.data,runs)
    views(runs[:2],frames(args.data),args.out)
    windows(runs[:2],sites,args.out)
    charts(profiles,transfers,args.out)


if __name__=="__main__":
    main()
