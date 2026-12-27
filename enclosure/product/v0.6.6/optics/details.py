"""Fixed-exposure close-ups and changes measured by paired optical tracing."""
import csv

import numpy as np
from report import Image, ImageDraw, WHITE, TAGS, read, project, label, AMBER, CYAN, FG, MUTED
from simulate import HOLES, SEATS

SHORT = ("名义改版", "最小钉头","最大钉头","向左","向右","向下","向上","顺时针","逆时针")
PARAM = ("新版 - 旧版", "3.50 × 1.50","3.80 × 1.80","0.20 mm","0.20 mm",
         "0.20 mm","0.20 mm","0.12°","0.12°")
METRICS = ("edge_holes","edge_seats","main_holes","main_seats","edge_mic",
           "spill_outer","spill_middle","spill_inner")


def plot(data,path,groups):
    with (data/"sensitivity.csv").open() as f:
        rows={(r["case"],r["metric"]):r for r in csv.DictReader(f)}

    def val(key,metric,field="pct"):
        return float(rows[key,metric][field])

    def delta(key,metric):
        return (f'{val(key,metric,"delta_pp"):+.2f} ± '
                f'{val(key,metric,"paired_se_pp"):.2f}').replace("-0.00 ","0.00 ")

    page=Image.new("RGB",(2130,1800),"#0A1321")
    g=ImageDraw.Draw(page)
    line="#33465D"
    label(g,65,56,"LIGHT RING    /    光学仿真      04",26,CYAN)
    label(g,62,133,"螺钉与压垫附近的亮度变化",51,FG,bold=True)
    label(g,2064,131,"外圈白光   ·   固定曝光   ·   USB-C 朝下",28,MUTED,"rm")
    g.line((65,201,2065,201),fill=line,width=2)
    for x,name in ((682,"螺钉位置"),(1606,"新版压垫位置")):
        g.line((x-425,250,x-145,250),line,2)
        g.line((x+145,250,x+425,250),line,2)
        label(g,x,249,name,30,FG,"mm",True)
    # The full image is resampled for display only. Measurements use packet counts.
    for i,key in enumerate(groups[:2]):
        d=read(data,TAGS[i])
        image=project(d["cone"],WHITE,size=1280)
        cy=390+268*i
        color=(AMBER,CYAN)[i]
        label(g,64,cy-20,TAGS[i],31,color,bold=True)
        label(g,64,cy+30,f"M2 × {11+i}",25,FG)
        for j,a in enumerate(HOLES+SEATS):
            cx=346+224*j+28*(j>=4)
            x=640+480*np.cos(np.radians(a))
            y=640-480*np.sin(np.radians(a))
            tile=image.crop((round(x)-160,round(y)-160,round(x)+160,round(y)+160))
            tile=tile.resize((200,200),Image.Resampling.LANCZOS)
            page.paste(tile,(cx-100,cy-100))
            g.rectangle((cx-101,cy-101,cx+100,cy+100),outline=line,width=2)
            label(g,cx,cy+129,f'{a}°   {val(key,"edge_"+str(a)):.1f}%',23,color,"mm",True)
    g.line((1144,297,1144,798),line,2)
    label(g,64,853,"每图宽 20 mm，中心距板心 30 mm。图下数字取 ±2.5°、R 30–32 mm 的全部正面出光，以该带全周平均为 100%。",25,MUTED)
    g.line((65,899,2065,899),fill=line,width=2)
    label(g,63,951,"改版与装配偏差的影响",35,FG,bold=True)
    label(g,2062,951,"变化量 ± 配对抽样标准误    /    百分点",26,MUTED,"rm")
    for j,title in enumerate(("螺钉内缘","压垫内缘","螺钉主带","压垫主带","音管内缘","外圈入邻圈","中圈入邻圈","内圈入邻圈")):
        label(g,520+205*j,1024,title,24,MUTED,"mm")
    label(g,63,1024,"偏差条件",24,MUTED)
    label(g,365,1024,"头径 × 高 / mm",21,MUTED,"rm")
    for j,key in enumerate(groups[1:]):
        y=1087+j*64
        g.rounded_rectangle((58,y-27,2070,y+27),9,fill="#113E42" if j==0 else "#15253A")
        label(g,76,y,SHORT[j],24,FG)
        label(g,365,y,PARAM[j],22,MUTED,"rm")
        for x,metric in enumerate(METRICS):
            label(g,520+x*205,y,delta(key,metric),23,FG if j==0 else CYAN,"mm")
    label(g,65,1661,"首行比较两版名义装配。其余行相对新版名义值，每次只改一项。移动组含上盖、按键帽、上环和压垫，接收区固定在主板坐标。",24,FG)
    label(g,65,1712,"螺钉与压垫各合并四个方向，外圈内缘 R 30–32 mm，主带 R 32.5–35.5 mm。串光以对应单圈点亮时的全部正面出光为分母。",24,MUTED)
    label(g,65,1760,"放大图采用名义组的正面 30° 内出光，数字来自独立的配对复算。材料参数待实测，单项位移仅作光学敏感性分析。",24,MUTED)
    path.mkdir(exist_ok=True,parents=True)
    page.save(path/"screws.png")
