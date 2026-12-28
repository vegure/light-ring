# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.25","scipy>=1.10","pillow>=10"]
# ///
"""Compose a silent A/B optical film from the per-package transport kernels."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

for k in ("OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[k] = "1"

from simulate import CORE, STIMULI, HOLES, SEATS, SIDE
from report import HERE, R, TAGS, WHITE, Image, ImageDraw, gaussian_filter, label, read, frames, np

SIZE, FPS, FACE = (1920,1080), 50, 716
CLIPS = (
    (4,  "外圈白光对照", "白色标记为螺钉，橙色为压垫"),
    (12, "中亮彩虹", "对照四处螺钉附近的亮度"),
    (4,  "旋转拖尾", "模拟绕板心旋转，观察外圈亮点和尾迹"),
    (4,  "水平仪   /   外圈", "模拟大倾角，观察亮点移过四个安装孔"),
    (4,  "水平仪   /   中圈", "模拟中等倾角，观察光向内外圈扩散的范围"),
    (4,  "水平仪   /   内圈", "模拟小倾角，观察中心按键周围的余光"),
)
BG, LIGHT, SECOND, CYAN = "#08111D", "#F4F7FE", "#BCD1E1", "#75EBD8"


def replay(data):
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp)/"sequence"
        sp.run([os.getenv("CC","cc"),"-std=c11","-O2","-I",CORE/"include",STIMULI/"sequence.c",
                *sorted((CORE/"src").glob("*.c")),"-lm","-o",exe],check=True)
        # A static, equal-drive diagnostic frame precedes the firmware sequence.
        yield np.repeat(WHITE[None,:,:],CLIPS[0][0]*FPS,axis=0).astype(np.uint8)
        for i,(duration,*_) in enumerate(CLIPS[1:]):
            raw = sp.check_output([exe,str(i),str(duration)])
            rgb = np.frombuffer(raw,np.uint8).reshape(duration*FPS,76,3)
            ma = rgb.sum((1,2))*12/255
            assert ma.min()>0 and ma.max()<=250
            assert (rgb[1:]!=rgb[:-1]).any((1,2)).all()
            if i==0:
                assert np.array_equal(rgb[FPS-1],next(frames(data)))
            else:
                ring = np.repeat((0,1,2),(36,24,16))
                assert not rgb[:,ring!=max(i-2,0)].any()
            yield rgb


def card(i, ma):
    _, title, note = CLIPS[i]
    page = Image.new("RGB",SIZE,BG)
    g = ImageDraw.Draw(page)
    label(g,70,48,f"LIGHT RING    /    光学仿真      0{i+1}  /  06",28,CYAN)
    label(g,68,120,title,50,LIGHT,bold=True)
    label(g,1850,51,f"本段 RGB 估算均值    {ma:.1f} mA",29,SECOND,"rm")
    label(g,1850,120,note,35,LIGHT,"rm")
    g.line((70,179,1850,179),"#2C4153",2)
    for x,txt,col,radius in ((504,"v0.6.6   外径 80 mm",SECOND,40),(1416,"v0.6.7   外径 84 mm",CYAN,42)):
        r=round(FACE*radius/84)+7
        g.ellipse((x-r,569-r,x+r,569+r),outline="#394F63",width=2)
        if i==0:
            for angle in HOLES+SEATS:
                dx,dy=np.cos(np.deg2rad(angle)),-np.sin(np.deg2rad(angle))
                g.line((x+369*dx,569+369*dy,x+383*dx,569+383*dy),
                       "#FBC980" if angle in SEATS else "#E4F2FF",4)
        label(g,x,973,txt,33,col,"mm",True)
    context = "外圈 RGB 各 29 码" if i==0 else "电池供电，亮度中档"
    label(g,960,1038,context+"    ·    USB-C 朝下    ·    固定曝光    ·    仿真相对亮度，材料参数待实测",25,SECOND,"mm")
    return page


def compose(data, select):
    # Linear smoothing commutes with RGB summation. Keep the same kernel and
    # exposure as report.project. No Monte Carlo re-sampling on successive frames.
    kernels = []
    for tag in TAGS[:2]:
        cones = read(data,tag)["cone"].astype(np.float32)
        kernels.append(gaussian_filter(cones, (0,2.4,2.4)))
    matrix = np.concatenate(kernels,axis=1).reshape(76,-1)
    edge = np.stack([np.clip((rad-R)*4+.5,0,1) for rad in (40,42)]).astype(np.float32)[:,None]
    masks = []
    for rad in (40,42):
        margin = FACE//2-round(FACE*rad/84)
        mask = Image.new("L",(FACE,FACE))
        ImageDraw.Draw(mask).ellipse((margin,margin,FACE-margin-1,FACE-margin-1),fill=255)
        masks.append(mask)
    def render(x):
        z = np.maximum(0, -np.expm1(-235*x) - .002)
        z = np.where(z <= .0031308, z*12.92, 1.055*z**(1/2.4)-.055)
        return np.uint8(np.rint(z*edge*255)).transpose(0,2,3,1)
    for i, sequence in enumerate(replay(data)):
        amps = sequence.sum((1,2))*12/255
        print(CLIPS[i][1],len(sequence),"frames",round(amps.mean(),2),"mA",
              hashlib.sha256(sequence.tobytes()).hexdigest()[:12],flush=True)
        assert amps.max()<=250
        base = card(i,amps.mean())
        cover = None
        indices = range(len(sequence)) if not select else [len(sequence)//4]
        for pos in range(0,len(indices),10):
            if cover is not None:
                for k in indices[pos:pos+10]:
                    page = cover.copy()
                    end = 70+round(1780*(k+1)/len(sequence))
                    ImageDraw.Draw(page).line((70,179,end,179),CYAN,3)
                    yield page
                continue
            rgb = sequence[indices[pos:pos+10]].transpose(0,2,1).astype(np.float32)
            active = rgb.any((0,1))
            radiance = rgb.reshape(-1,76)[:,active] @ matrix[active]
            for k, field in enumerate(radiance.reshape(-1,3,2,SIDE,SIDE)):
                page = base.copy()
                for side,pixels in enumerate(render(field.transpose(1,0,2,3))):
                    disk = Image.fromarray(pixels).resize((FACE,FACE),Image.Resampling.LANCZOS)
                    page.paste(disk,(504+912*side-FACE//2,569-FACE//2),masks[side])
                if i == 0:
                    cover = page.copy()
                end = 70+round(1780*(indices[pos+k]+1)/len(sequence))
                ImageDraw.Draw(page).line((70,179,end,179),CYAN,3)
                yield page


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data",type=Path,default=HERE/"data")
    ap.add_argument("--output",type=Path,default=HERE/"light.mp4")
    ap.add_argument("--proof",type=Path,help="write one sample PNG per clip instead")
    args = ap.parse_args()
    if args.proof:
        args.proof.mkdir(parents=True,exist_ok=True)
        for i,frame in enumerate(compose(args.data,True)):
            frame.save(args.proof/f"sample{i}.png")
        return
    count = FPS * sum(r[0] for r in CLIPS)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"light.mp4"
        command = ["ffmpeg","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24",
                   "-s","1920x1080","-framerate",str(FPS),"-i","-","-an","-vf",
                   "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                   "-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709",
                   "-c:v","libx264","-threads","3","-preset","veryfast","-crf","15",
                   "-g",str(FPS*2),"-movflags","+faststart",path]
        with sp.Popen(command,stdin=sp.PIPE) as proc:
            with proc.stdin:
                for page in compose(args.data,False):
                    proc.stdin.write(page.tobytes())
            if proc.wait():
                raise RuntimeError("FFmpeg failed")
        args2 = ["ffprobe","-v","error","-count_frames","-show_streams","-of","json",path]
        stream, = json.loads(sp.check_output(args2))["streams"]
        assert (stream["width"],stream["height"]) == SIZE and stream["codec_name"]=="h264"
        assert int(stream["nb_read_frames"]) == count and stream["avg_frame_rate"] == f"{FPS}/1"
        shutil.move(path, args.output)


if __name__=="__main__":
    main()
