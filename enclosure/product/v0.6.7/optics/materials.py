# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25","scipy>=1.10","pillow>=10"]
# ///
"""Unsmoothed stress-test metrics and fixed exposure illustrations for the SLA cover."""
import argparse
from pathlib import Path
import numpy as np

from simulate import HERE, RINGS, SIDE
from report import (TAGS, RID, X, Y, R, Image, ImageDraw, read, table,
                    project, disk, frames, label, FG, BG, MUTED, CYAN, DIM, AMBER)

COLUMNS = (("clear","近透明","散射 0.02"), ("low_scatter","较弱散射","散射 0.9"),
           ("main","基准假设","散射 1.8"), ("high_scatter","较强散射","散射 3.6"),
           ("wall_pass","隔光件透射","白墙透射 5%"))
ROWS = (("front","正面出光率"), ("outer","外圈入中圈"), ("middle","中圈入邻圈"),
        ("inner","内圈入中圈"), ("local","中圈灯位 / 灯间"))


def spots(points):
    """Matching 1.8 mm diameter windows on LEDs and at angular half-steps."""
    phases = np.sort(np.arctan2(points[:,1],points[:,0]))
    radius = np.linalg.norm(points,axis=1).mean()
    halfway = phases + np.diff(np.r_[phases,phases[0]+2*np.pi])/2
    def union(seq):
        out = np.zeros_like(X,dtype=bool)
        for a in seq:
            out |= (X-radius*np.cos(a))**2+(Y-radius*np.sin(a))**2 <= .9**2
        return out
    on, between = union(phases), union(halfway)
    assert not (on & between).any()
    return on,between


def collect(data, d, tag):
    weights = list(frames(data))[1]
    rows,show = [],{}
    zones = [spots(d["led"][s]) for s in RINGS]
    with np.load(data/"ring_images.npz") as archive:
        cases = d["runs"]
        assert set(archive.files) == set(cases)-{"main","repeat"}
        for case,(cnt,n) in cases.items():
            if case in archive:
                counts = archive[case]
                assert counts.shape == (3,2,SIDE,SIDE)
                assert (counts[:,0]>=counts[:,1]).all() and np.ptp(n)==0
                for j,s in enumerate(RINGS):
                    assert counts[j,0].sum() == cnt[s,:4].sum()
                    assert counts[j,1].sum() == cnt[s,10].sum()
                rings=counts/n[0]
            else:
                src=d if case=="main" else read(data,tag+"-repeat")
                rings=np.array([[src[t][s].sum(0) for t in ("face","cone")] for s in RINGS])
            total=(cnt[:,:4].sum(1)/n).mean()*100
            assert np.isclose(total,100*rings[:,0].sum()/76)
            record={"front":total}
            for ring,s in enumerate(RINGS):
                name=RID[ring]
                face,cone=rings[ring]
                on,between=zones[ring]
                ratio=cone[on].mean()/cone[between].mean()
                if name=="middle":
                    record["local"]=ratio
                v=cnt[s]/n[s,None]
                adj=(v[:,12]+v[:,2] if ring==1 else v[:,0]+v[:,1]-v[:,12]).sum()
                record[name]=100*adj/face.sum()
                rows.append([tag,case,name,total,100*face.sum()/len(v),100*cone.sum()/len(v),
                             record[name],100*face[R>=40].sum()/face.sum(),
                             int(on.sum()),int(between.sum()),cone[on].mean(),cone[between].mean(),ratio])
            if case in {k for k,_,_ in COLUMNS}:
                drive=[]
                for s in RINGS:
                    assert (weights[s] == weights[s.start]).all()
                    drive.append(weights[s.start])
                record["image"]=project(rings[:,1],np.array(drive),d["radius"])
                show[case]=record
    table(data/"materials.csv", "geometry case source all_front_pct ring_front_pct cone_pct "
          "adjacent_pct outside_r40_of_front_pct on_pixels between_pixels "
          "on_cone_per_pixel between_cone_per_pixel on_to_between",rows)
    return show


def chart(out,cases):
    page=Image.new("RGB",(2200,1512),BG)
    g=ImageDraw.Draw(page)
    label(g,68,62,"LIGHT RING    /    光学仿真      04",27,CYAN)
    label(g,65,139,"散射强弱与隔光件透射的影响",51,FG,bold=True)
    label(g,2132,134,"v0.6.7    ·    三色分圈    ·    固定曝光",29,MUTED,"rm")
    g.line((68,204,2132,204),DIM,2)
    for j,(key,name,setting) in enumerate(COLUMNS):
        d=cases[key]
        cx=495+364*j
        col=CYAN if key=="main" else AMBER if key=="wall_pass" else FG
        label(g,cx,269,name,32,col,"mm",True)
        label(g,cx,326,setting,24,MUTED,"mm")
        disk(page,d["image"],cx,531,320,42)
    label(g,66,512,"出光预览",31,FG,bold=True)
    label(g,66,567,"法线 30° 以内",23,MUTED)
    for i,(field,title) in enumerate(ROWS):
        y=793+93*i
        g.rounded_rectangle((56,y-39,2144,y+39),10,fill="#122333" if i%2==0 else "#0D1927")
        label(g,80,y,title,25,MUTED)
        for j,(key,_,_) in enumerate(COLUMNS):
            value=cases[key][field]
            token=f"{value:.2f} 倍" if field=="local" else f"{value:.2f}%"
            label(g,495+364*j,y,token,34,CYAN if key=="main" else FG,"mm",key=="main")
    g.line((68,1243,2132,1243),DIM,2)
    label(g,68,1299,"前四列仅改变前盖和按键帽的体散射系数，单位为每毫米。末列按白色隔光件有 5% 透射的假设估算。",28,FG)
    label(g,68,1371,"三圈串光按单圈单独点亮时的全部正面出光计算。灯位与灯间取直径 1.8 mm 小窗，比较中圈 30° 内的平均密度。",26,MUTED)
    label(g,68,1440,"这些参数没有经过实物标定。图片取平滑后的相对亮度，数字取原始光路计数，不能据此推断树脂的实测透光率。",26,MUTED)
    page.save(out/"materials.png")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data",type=Path,default=HERE/"data")
    ap.add_argument("--out",type=Path,default=HERE/"images")
    args=ap.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    chart(args.out,collect(args.data,read(args.data,TAGS[1]),TAGS[1]))


if __name__=="__main__":
    main()
