# -*- coding: utf-8 -*-
"""Kare klasöründeki f*.png dosyalarını H.264 MP4'e çevirir (30 fps). Boyut ilk kareden alınır.
İsteğe bağlı üçüncü argüman: toplam süre (sn); kareler daha kısaysa son kare o süreye kadar tutulur.
PyAV ister; bu makinede Manim sanal ortamında kurulu:
  C:\\Users\\<kullanıcı>\\.venvs\\manim\\Scripts\\python.exe video/tools/kodla_mp4.py <kare_klasörü> <çıktı.mp4> [toplam_sn]"""
import sys, glob, av
from PIL import Image
src, out, fps = sys.argv[1], sys.argv[2], 30
hold = float(sys.argv[3]) if len(sys.argv) > 3 else 0
files = sorted(glob.glob(src + "/f*.png")); assert files, src
w, h = Image.open(files[0]).size
c = av.open(out, "w")
st = c.add_stream("libx264", rate=fps)
st.width, st.height, st.pix_fmt = w, h, "yuv420p"
st.options = {"crf": "16", "preset": "slow"}
n = 0
for f in files:
    fr = av.VideoFrame.from_image(Image.open(f).convert("RGB"))
    for pk in st.encode(fr): c.mux(pk)
    n += 1
last = Image.open(files[-1]).convert("RGB")
while n < int(hold * fps):
    for pk in st.encode(av.VideoFrame.from_image(last)): c.mux(pk)
    n += 1
for pk in st.encode(): c.mux(pk)
c.close()
print(out, n, "kare", "%dx%d" % (w, h), "%.1f sn" % (n / fps))
