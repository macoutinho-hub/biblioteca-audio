#!/usr/bin/env python3
"""Converte texto em áudio (leitura integral) com as vozes neurais PT-PT do Azure.

Utilização:
  python scripts/ler_texto.py --url https://...            # artigo de jornal
  python scripts/ler_texto.py --texto "..." --titulo "..."  # texto colado
  python scripts/ler_texto.py --pasta entrada               # processa .txt/.md/.eml

Variáveis de ambiente obrigatórias:
  AZURE_SPEECH_KEY     chave do recurso Speech do Azure
  AZURE_SPEECH_REGION  região (ex.: westeurope)
"""
import argparse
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
from xml.sax.saxutils import escape

import requests

RAIZ = Path(__file__).resolve().parent.parent
AUDIOS = RAIZ / "audios"
TEXTOS = RAIZ / "textos"
MAX_CHARS = 3500          # por pedido ao Azure (fica bem abaixo dos limites)
FORMATO = "audio-24khz-96kbitrate-mono-mp3"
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


def ssml(ps: list[str], voz: str, idioma: str = "pt-PT") -> str:
    corpo = "".join(f"<p>{escape(p)}</p>" for p in ps)
    return (f"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='{idioma}'>"
            f"<voice name='{voz}'><prosody rate='0%'>{corpo}</prosody></voice></speak>")


# -------------------------------------------------------------------- Azure
def sintetizar(ssml_txt: str) -> bytes:
    chave = os.environ.get("AZURE_SPEECH_KEY")
    regiao = os.environ.get("AZURE_SPEECH_REGION")
    if not chave or not regiao:
        sys.exit("Faltam AZURE_SPEECH_KEY e/ou AZURE_SPEECH_REGION.")
    url = f"https://{regiao}.tts.speech.microsoft.com/cognitiveservices/v1"
    cab = {
        "Ocp-Apim-Subscription-Key": chave,
        "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": FORMATO,
        "User-Agent": "biblioteca-audio",
    }
    for tentativa in range(5):
        r = requests.post(url, headers=cab, data=ssml_txt.encode("utf-8"), timeout=180)
        if r.status_code == 200:
            return r.content
        if r.status_code in (429, 500, 502, 503, 504):
            espera = 2 ** tentativa * 3
            print(f"  Azure respondeu {r.status_code}; nova tentativa em {espera}s")
            time.sleep(espera)
            continue
        sys.exit(f"Erro do Azure ({r.status_code}): {r.text[:300]}")
    sys.exit("O Azure não respondeu após várias tentativas.")


# ------------------------------------------------------------------ entradas
def de_url(url: str) -> dict:
    import trafilatura
    html = trafilatura.fetch_url(url)
    if not html:
        sys.exit(f"Não consegui descarregar {url}")
    dados = trafilatura.extract(html, output_format="json", with_metadata=True,
                                include_comments=False, include_tables=False,
                                favor_precision=True)
    if not dados:
        sys.exit("Não encontrei o texto do artigo (pode estar atrás de paywall). "
                 "Copie o texto para um ficheiro em entrada/.")
    d = json.loads(dados)
    texto = d.get("text") or ""
    if len(texto) < 400:
        sys.exit("O texto extraído é muito curto — provavelmente há paywall. "
                 "Copie o texto para um ficheiro em entrada/.")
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
def gerar(item: dict, voz: str) -> Path:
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
    print(f"→ {item['titulo']}  ({n_chars} caracteres, {len(partes)} pedido(s))")

    audio = b"".join(sintetizar(ssml(b, voz)) for b in partes)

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
        "segundos": int(len(audio) * 8 / 96000),   # MP3 a 96 kbps constantes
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
    feitos = 0

    url, texto = (a.url or "").strip(), (a.texto or "").strip()
    # o Atalho do iPhone pode enviar o link no campo do texto
    if not url and re.fullmatch(r"https?://\S+", texto):
        url, texto = texto, ""

    if url:
        item = de_url(url)
        if a.titulo:
            item["titulo"] = a.titulo
        if a.tipo:
            item["tipo"] = a.tipo
        gerar(item, voz)
        feitos += 1
    elif texto:
        primeira = next((l for l in texto.splitlines() if l.strip()), "Texto")
        item = {"titulo": a.titulo or primeira[:80], "texto": texto,
                "fonte": a.fonte, "tipo": a.tipo or "outro"}
        gerar(item, voz)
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
            mp3 = gerar(item, voz)
            if item["tipo"] == "email":
                f.unlink()                                      # emails não ficam arquivados
            else:
                f.rename(TEXTOS / f"{mp3.stem}{f.suffix.lower()}")   # arquiva o texto original
            feitos += 1

    print(f"{feitos} texto(s) convertido(s).")


if __name__ == "__main__":
    main()
