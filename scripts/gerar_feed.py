#!/usr/bin/env python3
"""Gera feed.xml (podcast RSS) e episodios.json a partir da pasta audios/.

Cada áudio pode ter um ficheiro .json ao lado com os metadados
(titulo, descricao, tipo, fonte, data). Se não tiver, é criado
automaticamente na primeira vez (útil para os MP3 do NotebookLM).
"""
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

RAIZ = Path(__file__).resolve().parent.parent
AUDIOS = RAIZ / "audios"
EXT_DIRETAS = {".mp3": "audio/mpeg", ".m4a": "audio/x-m4a"}
EXT_CONVERTER = {".wav", ".aac", ".ogg", ".flac", ".webm", ".opus"}
TIPOS = {"artigo", "email", "livro", "resumo", "outro"}


def carregar_config():
    cfg = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    base = (cfg.get("base_url") or "").strip()
    if not base:
        repo = os.environ.get("GITHUB_REPOSITORY", "")
        if "/" in repo:
            dono, nome = repo.split("/", 1)
            base = f"https://{dono.lower()}.github.io/{nome}"
        else:
            base = "http://localhost:8000"
    cfg["base_url"] = base.rstrip("/")
    return cfg


def converter_para_mp3(f: Path) -> Path | None:
    if not shutil.which("ffmpeg"):
        print(f"  ! ffmpeg não encontrado; ignorado: {f.name}")
        return None
    destino = f.with_suffix(".mp3")
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(f),
         "-codec:a", "libmp3lame", "-b:a", "96k", str(destino)],
        capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  ! Falhou a conversão de {f.name}: {r.stderr.strip()}")
        return None
    f.unlink()
    antigo = f.with_suffix(".json")
    if antigo.exists():
        antigo.rename(destino.with_suffix(".json"))
    print(f"  convertido: {f.name} -> {destino.name}")
    return destino


def duracao_segundos(f: Path) -> int:
    try:
        from mutagen import File as MFile
        m = MFile(str(f))
        if m is not None and m.info and m.info.length:
            return int(round(m.info.length))
    except Exception:
        pass
    # estimativa a 96 kbps
    return int(f.stat().st_size * 8 / 96000)


def hms(seg: int) -> str:
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def titulo_do_nome(nome: str) -> str:
    t = re.sub(r"^\d{4}-\d{2}-\d{2}[-_ ]*", "", nome)
    t = re.sub(r"[-_]+", " ", t).strip()
    return (t[:1].upper() + t[1:]) if t else nome


def metadados(f: Path) -> dict:
    lado = f.with_suffix(".json")
    if lado.exists():
        meta = json.loads(lado.read_text(encoding="utf-8"))
    else:
        meta = {
            "titulo": titulo_do_nome(f.stem),
            "descricao": "",
            "tipo": "resumo",
            "fonte": "NotebookLM",
            "data": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        lado.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  metadados criados: {lado.name}")
    if meta.get("tipo") not in TIPOS:
        meta["tipo"] = "outro"
    return meta


def main():
    cfg = carregar_config()
    AUDIOS.mkdir(exist_ok=True)

    for f in sorted(AUDIOS.iterdir()):
        if f.suffix.lower() in EXT_CONVERTER:
            converter_para_mp3(f)

    episodios = []
    for f in sorted(AUDIOS.iterdir()):
        mime = EXT_DIRETAS.get(f.suffix.lower())
        if not mime:
            continue
        meta = metadados(f)
        try:
            data = datetime.fromisoformat(meta["data"])
        except Exception:
            data = datetime.now(timezone.utc)
        if data.tzinfo is None:
            data = data.replace(tzinfo=timezone.utc)
        seg = int(meta.get("segundos") or 0) or duracao_segundos(f)
        episodios.append({
            "id": f.stem,
            "ficheiro": f"audios/{f.name}",
            "url": f"{cfg['base_url']}/audios/{quote(f.name)}",
            "mime": mime,
            "bytes": f.stat().st_size,
            "segundos": seg,
            "duracao": hms(seg),
            "titulo": meta.get("titulo") or titulo_do_nome(f.stem),
            "descricao": meta.get("descricao", ""),
            "tipo": meta["tipo"],
            "fonte": meta.get("fonte", ""),
            "data": data.isoformat(timespec="seconds"),
            "_dt": data,
        })

    episodios.sort(key=lambda e: e["_dt"], reverse=True)

    capa_url = f"{cfg['base_url']}/{cfg.get('capa', 'capa.png')}"
    itens = []
    for e in episodios:
        desc = e["descricao"] or e["titulo"]
        if e["fonte"]:
            desc = f"{desc}\n\nFonte: {e['fonte']}"
        itens.append(f"""    <item>
      <title>{escape(e['titulo'])}</title>
      <description>{escape(desc)}</description>
      <itunes:summary>{escape(desc)}</itunes:summary>
      <enclosure url="{escape(e['url'])}" length="{e['bytes']}" type="{e['mime']}"/>
      <guid isPermaLink="false">{escape(e['id'])}</guid>
      <pubDate>{format_datetime(e['_dt'])}</pubDate>
      <itunes:duration>{e['segundos']}</itunes:duration>
      <itunes:episodeType>full</itunes:episodeType>
      <itunes:explicit>false</itunes:explicit>
      <category>{escape(e['tipo'])}</category>
    </item>""")

    agora = format_datetime(datetime.now(timezone.utc))
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{escape(cfg['titulo'])}</title>
    <link>{escape(cfg['base_url'])}/</link>
    <atom:link href="{escape(cfg['base_url'])}/feed.xml" rel="self" type="application/rss+xml"/>
    <description>{escape(cfg['descricao'])}</description>
    <language>{escape(cfg.get('idioma', 'pt-PT'))}</language>
    <lastBuildDate>{agora}</lastBuildDate>
    <itunes:author>{escape(cfg['autor'])}</itunes:author>
    <itunes:summary>{escape(cfg['descricao'])}</itunes:summary>
    <itunes:image href="{escape(capa_url)}"/>
    <image><url>{escape(capa_url)}</url><title>{escape(cfg['titulo'])}</title><link>{escape(cfg['base_url'])}/</link></image>
    <itunes:category text="Education"/>
    <itunes:explicit>false</itunes:explicit>
    <itunes:block>Yes</itunes:block>
{chr(10).join(itens)}
  </channel>
</rss>
"""
    (RAIZ / "feed.xml").write_text(feed, encoding="utf-8")

    publico = [{k: v for k, v in e.items() if not k.startswith("_")} for e in episodios]
    (RAIZ / "episodios.json").write_text(
        json.dumps({"titulo": cfg["titulo"], "descricao": cfg["descricao"],
                    "feed": f"{cfg['base_url']}/feed.xml", "episodios": publico},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"Feed gerado com {len(episodios)} episódio(s): {cfg['base_url']}/feed.xml")


if __name__ == "__main__":
    sys.exit(main())
