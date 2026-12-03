# -*- coding: utf-8 -*-
"""Üretim damgası: hangi sürümün yayında olduğunu doğrulamak için (3 Aralık 2026).

Site (site/build.py) ve deste (deckkit/build.py) aynı yardımcıyı kullanır; iki dalda aynı kopya durur.

Alanlar:
  version      YYYY.AA.GG.NN  · o gün yayınlanan kaçıncı farklı içerik (01'den başlar)
  build_date   YYYY-AA-GG     · bu içeriğin ilk üretildiği gün
  source_hash  kaynak dosyaların özeti (12 hane) · sürümün asıl kimliği
  git_parent   üretim anındaki HEAD (kısa) · çıktı bu commit'in ÜSTÜNE yapılan değişikliklerden üretildi

Neden git_commit değil git_parent: çıktı (docs/, index.html) kaynakla aynı commit'e girer; üretim anında o commit henüz yoktur.
Yazılabilen tek doğru bilgi bir önceki commit'tir. Sürümü kesin tanımlayan alan source_hash'tir.

Kararlılık: kaynak değişmediyse önceki version.json aynen korunur; yeniden üretim dosyaları değiştirmez (boş fark, boş commit yok).
Satır sonları özet hesaplanırken LF'e çevrilir; Windows'ta CRLF checkout sürümü değiştirmez.
"""
import datetime, hashlib, io, json, os, subprocess

TEXT_EXT = {".yaml", ".yml", ".css", ".js", ".py", ".svg", ".md", ".html", ".txt", ".json"}
SKIP_DIRS = {"__pycache__", "dist", "shots"}


def source_hash(paths, skip_files=()):
    """paths: dosya ya da klasör listesi. Göreli yol + içerik üzerinden sha1; sıra sabit."""
    skip = {os.path.normpath(p) for p in skip_files}
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                files += [(os.path.relpath(os.path.join(root, n), os.path.dirname(p)), os.path.join(root, n)) for n in sorted(names)]
        elif os.path.exists(p):
            files.append((os.path.basename(p), p))
    h = hashlib.sha1()
    for rel, full in sorted(files):
        if os.path.normpath(full) in skip or rel.endswith(".pyc"):
            continue
        data = io.open(full, "rb").read()
        if os.path.splitext(full)[1].lower() in TEXT_EXT:
            data = data.replace(b"\r\n", b"\n")
        h.update(rel.replace(os.sep, "/").encode("utf-8")); h.update(b"\0"); h.update(data); h.update(b"\0")
    return h.hexdigest()[:12]


def git_parent(repo_dir):
    try:
        out = subprocess.run(["git", "-C", repo_dir, "rev-parse", "--short=8", "HEAD"], capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


def stamp(paths, state_file, repo_dir, skip_files=(), today=None):
    """Önceki damgayı (state_file) okur; kaynak aynıysa onu döndürür, değiştiyse yeni sürüm üretir. Dosyaya yazmaz."""
    sh = source_hash(paths, skip_files)
    prev = {}
    if os.path.exists(state_file):
        try:
            prev = json.load(io.open(state_file, encoding="utf-8"))
        except ValueError:
            prev = {}
    if prev.get("source_hash") == sh and prev.get("version"):
        return prev
    day = today or datetime.date.today()
    prefix = day.strftime("%Y.%m.%d")
    n = 1
    if str(prev.get("version", "")).startswith(prefix + "."):
        n = int(prev["version"].rsplit(".", 1)[1]) + 1
    return {"version": "%s.%02d" % (prefix, n), "build_date": day.isoformat(), "source_hash": sh, "git_parent": git_parent(repo_dir)}


def write(info, path):
    io.open(path, "w", encoding="utf-8", newline="").write(json.dumps(info, ensure_ascii=False, indent=2) + "\n")


def meta_tags(info):
    return ('<meta name="build-version" content="%s"><meta name="build-date" content="%s"><meta name="source-hash" content="%s"><meta name="git-parent" content="%s">'
            % (info["version"], info["build_date"], info["source_hash"], info.get("git_parent", "")))
