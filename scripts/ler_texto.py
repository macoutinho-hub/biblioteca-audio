#!/usr/bin/env python3
"""Converte texto em áudio (leitura integral) com vozes neurais PT-PT (edge-tts).

Utilização:
  python scripts/ler_texto.py --url https://...            # artigo de jornal
  python scripts/ler_texto.py --texto "..." --titulo "..."  # texto colado
  python scripts/ler_texto.py --pasta entrada               # processa .txt/.md/.eml

Usa o serviço de leitura em voz alta do Microsoft Edge através do pacote
edge-tts: gratuito, sem conta e sem chaves. Vozes: pt-PT-RaquelNeural,
pt-PT-DuarteNeural.
"""
import argparse
import asyncio
import email
import email.policy
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
AUDIOS = RAIZ / "audios"
TEXTOS = RAIZ / "textos"
MAX_CHARS = 3000          # texto por pedido de voz
KBPS = 48                 # o edge-tts devolve MP3 mono a 48 kbps
EXT_TEXTO = {".txt", ".md", ".eml"}


# ---------------------------------------------------------------- utilitários
def slug(t: str, n: int = 60) -> str:
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return (t[:n].rstrip("-")) or "texto"


def limpar(texto: str) -> str:
    linhas = []
    for l in texto.replace("\r\n", "\n").split("\n"):
        s = l.strip()
        if s.startswith(">"):                       # citações de respostas em emails
            continue
        # início do histórico de uma resposta/encaminhamento: pára aqui
        if linhas and (re.match(r"^(De|From):\s", s)
                       or re.match(r"^-{2,}\s*(Original Message|Mensagem original)", s, re.I)
                       or re.match(r"^(No dia|Em) .+ escreveu:$", s)):
            break
        s = re.sub(r"https?://\S+", "", s)          # links não se leem bem
        s = re.sub(r"^#{1,6}\s*", "", s)            # títulos markdown
        s = re.sub(r"[*_`]{1,3}", "", s)            # ênfases markdown
        s = re.sub(r"^\s*[-•]\s+", "", s)           # marcadores de lista
        linhas.append(s)
    t = "\n".join(linhas)
    t = re.sub(r"\n{3,}", "\n\n", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    return t.strip()


def paragrafos(texto: str) -> list[str]:
    ps = [re.sub(r"\s*\n\s*", " ", p).strip() for p in re.split(r"\n\s*\n", texto)]
    return [p for p in ps if p]


def blocos(ps: list[str]) -> list[list[str]]:
    """Agrupa parágrafos em blocos de até MAX_CHARS, partindo frases se preciso."""
    out, atual, tam = [], [], 0
    for p in ps:
        partes = [p]
        if len(p) > MAX_CHARS:
            frases = re.split(r"(?<=[.!?…])\s+", p)
            partes, cur = [], ""
            for fr in frases:
                if len(cur) + len(fr) + 1 > MAX_CHARS and cur:
                    partes.append(cur)
                    cur = ""
                cur = (cur + " " + fr).strip()
            if cur:
                partes.append(cur)
        for pt in partes:
            if tam + len(pt) > MAX_CHARS and atual:
                out.append(atual)
                atual, tam = [], 0
            atual.append(pt)
            tam += len(pt)
    if atual:
        out.append(atual)
    return out


# -------------------------------------------------------------------- voz
async def _sintetizar(texto: str, voz: str, ritmo: str) -> bytes:
    import edge_tts
    com = edge_tts.Communicate(texto, voz, rate=ritmo)
    audio = bytearray()
    async for parte in com.stream():
        if parte["type"] == "audio":
            audio.extend(parte["data"])
    return bytes(audio)


def sintetizar(texto: str, voz: str, ritmo: str = "+0%") -> bytes:
    for tentativa in range(4):
        try:
            audio = asyncio.run(_sintetizar(texto, voz, ritmo))
            if audio:
                return audio
            erro = "resposta vazia"
        except Exception as e:  # rede, limite de pedidos, etc.
            erro = str(e)
        espera = 5 * (tentativa + 1)
        print(f"  falhou ({erro[:120]}); nova tentativa em {espera}s")
        time.sleep(espera)
    sys.exit("O serviço de voz não respondeu após várias tentativas. Tente mais tarde.")


# ------------------------------------------------------------------ entradas
NAVEGADOR = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def descarregar(url: str) -> str:
    import urllib.request
    pedido = urllib.request.Request(url, headers={
        "User-Agent": NAVEGADOR, "Accept-Language": "pt-PT,pt;q=0.9"})
    try:
        with urllib.request.urlopen(pedido, timeout=30) as r:
            bruto = r.read()
            cs = r.headers.get_content_charset() or "utf-8"
        return bruto.decode(cs, errors="replace")
    except Exception as e:
        print(f"  descarga direta falhou ({e}); a tentar outro método")
        import trafilatura
        return trafilatura.fetch_url(url) or ""


def paragrafos_html(html: str) -> str:
    """Último recurso: o bloco da página com mais texto em parágrafos <p>."""
    from lxml import html as lh
    doc = lh.fromstring(html)
    for mau in doc.xpath("//script|//style|//nav|//header|//footer|//aside|//form"):
        mau.drop_tree()
    melhor, melhor_tam = None, 0
    for el in doc.xpath("//article|//main|//section|//div"):
        ps = [p.text_content().strip() for p in el.xpath("./p|./div/p")]
        ps = [p for p in ps if len(p) > 40]
        tam = sum(len(p) for p in ps)
        if tam > melhor_tam:
            melhor, melhor_tam = ps, tam
    return "\n\n".join(melhor or [])


def de_url(url: str) -> dict:
    import trafilatura
    html = descarregar(url)
    if not html:
        sys.exit(f"Não consegui descarregar {url}")
    d = {}
    texto = ""
    for modo in ({"favor_recall": True}, {}, {"favor_precision": True}):
        dados = trafilatura.extract(html, output_format="json", with_metadata=True,
                                    include_comments=False, include_tables=False, **modo)
        if dados:
            d = json.loads(dados)
            texto = d.get("text") or ""
            if len(texto) >= 300:
                break
    if len(texto) < 300:
        alt = paragrafos_html(html)
        if len(alt) > len(texto):
            texto = alt
    if not d:
        meta = trafilatura.extract_metadata(html)
        d = {"title": meta.title, "sitename": meta.sitename, "author": meta.author} if meta else {}
    print(f"  texto extraído: {len(texto)} caracteres")
    if len(texto) < 300:
        sys.exit("O texto extraído é muito curto — provavelmente há paywall ou o site "
                 "bloqueia acessos automáticos. Cole o texto no campo 'texto'.")
    # remove o título (e etiquetas de secção antes dele) do início do texto,
    # porque o título já é lido na introdução
    titulo = (d.get("title") or "").strip()
    linhas = texto.split("\n")
    norm = lambda x: re.sub(r"\W+", "", x).lower()
    for i, l in enumerate(linhas[:4]):
        if titulo and norm(l) == norm(titulo):
            texto = "\n".join(linhas[i + 1:]).strip()
            break
    fonte = d.get("sitename") or d.get("hostname") or ""
    if d.get("author"):
        fonte = f"{fonte} — {d['author']}" if fonte else d["author"]
    return {"titulo": d.get("title") or "Artigo", "texto": texto,
            "fonte": fonte, "tipo": "artigo", "link": url}


def de_ficheiro(f: Path) -> dict:
    if f.suffix.lower() == ".eml":
        msg = email.message_from_bytes(f.read_bytes(), policy=email.policy.default)
        corpo = msg.get_body(preferencelist=("plain", "html"))
        texto = corpo.get_content() if corpo else ""
        if corpo is not None and corpo.get_content_type() == "text/html":
            texto = re.sub(r"<[^>]+>", " ", texto)
        remetente = str(msg.get("From", "")).split("<")[0].strip().strip('"')
        return {"titulo": str(msg.get("Subject", f.stem)), "texto": texto,
                "fonte": f"Email de {remetente}" if remetente else "Email", "tipo": "email"}

    bruto = f.read_text(encoding="utf-8", errors="replace").lstrip("﻿")
    meta = {"titulo": "", "tipo": "", "fonte": ""}
    linhas = bruto.split("\n")
    # cabeçalho opcional: linhas "titulo: ...", "tipo: ...", "fonte: ..."
    while linhas and re.match(r"^(titulo|título|tipo|fonte)\s*:", linhas[0].strip(), re.I):
        k, v = linhas.pop(0).split(":", 1)
        k = k.strip().lower().replace("título", "titulo")
        meta[k] = v.strip()
    for i, l in enumerate(linhas):
        if l.strip():
            if l.strip().startswith("# "):          # "# Título" na primeira linha
                linhas.pop(i)
                meta["titulo"] = meta["titulo"] or l.strip().lstrip("#").strip()
            break
    meta["titulo"] = meta["titulo"] or re.sub(r"[-_]+", " ", f.stem).strip().capitalize()
    tipo = meta["tipo"].lower()
    if tipo not in {"artigo", "email", "livro", "resumo", "outro"}:
        nome = f.stem.lower()
        tipo = ("email" if nome.startswith("email") else
                "livro" if nome.startswith(("livro", "resumo")) else "artigo")
    return {"titulo": meta["titulo"], "texto": "\n".join(linhas),
            "fonte": meta["fonte"], "tipo": tipo}


# --------------------------------------------------------------- principal
def gerar(item: dict, voz: str, ritmo: str = "+0%") -> Path:
    texto = limpar(item["texto"])
    ps = paragrafos(texto)
    if not ps:
        sys.exit(f"Texto vazio: {item['titulo']}")
    intro = item["titulo"].rstrip(".") + "."
    if item.get("fonte"):
        intro += f" {item['fonte'].rstrip('.')}."
    todos = [intro] + ps
    partes = blocos(todos)
    n_chars = sum(len(p) for p in todos)
    print(f"→ {item['titulo']}  ({n_chars} caracteres, {len(partes)} parte(s))")

    audio = b"".join(sintetizar("\n\n".join(b), voz, ritmo) for b in partes)

    agora = datetime.now(timezone.utc)
    base = f"{agora:%Y-%m-%d}-{slug(item['titulo'])}"
    destino = AUDIOS / f"{base}.mp3"
    i = 2
    while destino.exists():
        destino = AUDIOS / f"{base}-{i}.mp3"
        i += 1
    AUDIOS.mkdir(exist_ok=True)
    destino.write_bytes(audio)

    resumo = " ".join(ps)[:280].rsplit(" ", 1)[0] + "…" if len(" ".join(ps)) > 280 else " ".join(ps)
    if item["tipo"] == "email":
        resumo = ""            # o site é público: não expor o conteúdo de emails
    meta = {
        "titulo": item["titulo"],
        "descricao": resumo,
        "tipo": item["tipo"],
        "fonte": item.get("fonte", ""),
        "link": item.get("link", ""),
        "data": agora.isoformat(timespec="seconds"),
        "voz": voz,
        "caracteres": n_chars,
        "segundos": int(len(audio) * 8 / (KBPS * 1000)),
    }
    destino.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  guardado: {destino.relative_to(RAIZ)}")
    return destino


def main():
    cfg = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--texto")
    ap.add_argument("--titulo", default="")
    ap.add_argument("--tipo", default="")
    ap.add_argument("--fonte", default="")
    ap.add_argument("--voz", default="")
    ap.add_argument("--pasta")
    a = ap.parse_args()
    voz = a.voz or cfg.get("voz", "pt-PT-RaquelNeural")
    ritmo = cfg.get("ritmo", "+0%")
    feitos = 0

    url, texto = (a.url or "").strip(), (a.texto or "").strip()
    # o Atalho do iPhone pode enviar o link no campo do texto
    if not url and re.fullmatch(r"https?://\S+", texto):
        url, texto = texto, ""

    if url:
        for j in AUDIOS.glob("*.json"):
            try:
                if json.loads(j.read_text(encoding="utf-8")).get("link") == url:
                    print(f"Este link já está na biblioteca ({j.stem}); nada a fazer.")
                    url = ""
                    break
            except Exception:
                pass
    if url:
        item = de_url(url)
        if a.titulo:
            item["titulo"] = a.titulo
        if a.tipo:
            item["tipo"] = a.tipo
        gerar(item, voz, ritmo)
        feitos += 1
    elif texto:
        primeira = next((l for l in texto.splitlines() if l.strip()), "Texto")
        item = {"titulo": a.titulo or primeira[:80], "texto": texto,
                "fonte": a.fonte, "tipo": a.tipo or "outro"}
        gerar(item, voz, ritmo)
        feitos += 1

    if a.pasta:
        pasta = RAIZ / a.pasta
        TEXTOS.mkdir(exist_ok=True)
        for f in sorted(pasta.iterdir()) if pasta.exists() else []:
            if f.suffix.lower() not in EXT_TEXTO or f.name.upper().startswith("LEIA-ME"):
                continue
            item = de_ficheiro(f)
            if a.tipo:
                item["tipo"] = a.tipo
            mp3 = gerar(item, voz, ritmo)
            if item["tipo"] == "email":
                f.unlink()                                      # emails não ficam arquivados
            else:
                f.rename(TEXTOS / f"{mp3.stem}{f.suffix.lower()}")   # arquiva o texto original
            feitos += 1

    print(f"{feitos} texto(s) convertido(s).")


if __name__ == "__main__":
    main()
