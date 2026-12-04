# Biblioteca de Áudio

Artigos, emails e resumos de livros transformados num **podcast privado** para ouvir no carro (CarPlay), com uma página web simples para ouvir e pesquisar no computador.

- **Resumos conversados**: áudios do NotebookLM (basta largar o ficheiro na pasta `audios/`).
- **Leitura integral**: o texto é lido do princípio ao fim por uma voz neural portuguesa (Raquel ou Duarte), através do [edge-tts](https://github.com/rany2/edge-tts). É gratuito, sem conta e sem chaves.
- **Alojamento**: GitHub Pages, sem custos. Um GitHub Action gera o feed e publica o site sozinho.

```
audios/     MP3 (e um .json por episódio com título, tipo e data)
entrada/    textos à espera de ser lidos (.txt, .md, .eml)
textos/     arquivo dos textos já convertidos
scripts/    ler_texto.py (voz) e gerar_feed.py (RSS)
index.html  página para ouvir no browser
feed.xml    feed do podcast (gerado automaticamente)
```

---

## Instalação (uma vez, cerca de 10 minutos)

### 1. Pôr o repositório no GitHub
1. No **GitHub Desktop**: *File › Add local repository* › escolher esta pasta › *Create repository* › *Publish repository*.
2. Nome: `biblioteca-audio`. **Desmarque "Keep this code private"**: o GitHub Pages gratuito só funciona com repositórios públicos (ver *Privacidade*, mais abaixo).

### 2. Ativar o site
No GitHub: *Settings › Pages › Build and deployment › Source:* **GitHub Actions**.

### 3. Primeira publicação
Em *Actions › Biblioteca › Run workflow* (com os campos vazios). Ao fim de cerca de 1 minuto, o site fica em:

**https://macoutinho-hub.github.io/biblioteca-audio/**

(Se o utilizador GitHub for outro, o endereço ajusta-se sozinho.)

### 4. Subscrever no iPhone
Abra o site no Safari do iPhone e toque em **Subscrever na app Podcasts**.
Em alternativa: app Podcasts › *Biblioteca* › `···` › *Seguir um programa por URL* › colar o link do feed (`…/feed.xml`).

Nas definições do programa, ative os **downloads automáticos**: os episódios ficam no telemóvel e ouvem-se no carro mesmo sem rede.

---

## Como adicionar conteúdos

### A. Áudio do NotebookLM
1. No NotebookLM: *Resumo de áudio* › `⋮` › *Transferir*.
2. Mude o nome do ficheiro para o título que quer ver (ex.: `Como funciona a inflacao.m4a`).
3. Coloque-o na pasta `audios/` › *Commit* e *Push* no GitHub Desktop.

Formatos aceites: mp3, m4a, wav (os WAV são convertidos para MP3 automaticamente).
Para mudar o título ou o tipo depois, edite o `.json` com o mesmo nome.

### B. Artigo de jornal (link)

A forma mais simples é usar a própria página: **+ Adicionar › Link**. Também pode fazê-lo pelo GitHub:

- **No computador:** *Actions › Biblioteca › Run workflow* › colar o link › *Run*.
- **No iPhone:** app GitHub › repositório › *Actions* › *Biblioteca* › *Run workflow*.
- **Com um toque no iPhone:** ver o *Atalho*, mais abaixo.

Em 1 a 3 minutos, o episódio aparece na app Podcasts.

> Artigos atrás de paywall (Público, Expresso, Observador…) normalmente não se conseguem extrair a partir do link. Nesse caso, copie o texto e use a opção C ou D.

### C. Email
- Cole o texto no campo **texto** do *Run workflow* (tipo: `email`). O texto não fica guardado no repositório, só o áudio.
- Ou, no Outlook: *Ficheiro › Guardar como* `.eml` › pasta `entrada/` › *Commit/Push*.

As respostas citadas e o histórico ("De: … Enviado: …") são cortados automaticamente.

### D. Resumo de livro ou texto longo
Crie um ficheiro `.md` ou `.txt` em `entrada/`, por exemplo `livro-sapiens.md`:

```
titulo: Sapiens — resumo
tipo: livro
fonte: Yuval Noah Harari

A Revolução Cognitiva aconteceu há cerca de 70 mil anos...
```

Dica: peça ao Claude um resumo do livro "para ser ouvido": parágrafos corridos, sem tabelas nem listas. Para o formato conversado, carregue o PDF no NotebookLM e use a opção A.

---

## A página como app (iPhone)

No Safari do iPhone, abra a biblioteca › **Partilhar › Adicionar ao ecrã principal**. Fica com ícone próprio e abre em ecrã inteiro, como uma app. A chave de acesso tem de ser colada uma vez dentro da app (**+ Adicionar › Chave de acesso**).

## Jornais com assinatura (Expresso, Público…)

O GitHub não consegue entrar com a sua assinatura. Por isso, o texto é lido a partir da página que tem aberta no seu browser, onde já tem sessão iniciada.

### No computador: favorito "📻 Ouvir no carro"
Na biblioteca: **+ Adicionar › Botão "Ouvir no carro"** › arraste o botão para a barra de favoritos.
Com um artigo aberto, clique no favorito. A biblioteca abre com o texto preenchido; carregue em **Criar áudio**.

### No iPhone: Atalho "Ouvir no carro"
App **Atalhos** › **+** › nome **Ouvir no carro**:

1. Toque em **ⓘ** (Detalhes) › ative **Mostrar na Folha de Partilha** › tipos: só **Páginas web do Safari**.
2. Ação **Executar JavaScript na página web**, com este código:
   ```js
   var melhor=[],tam=0;
   document.querySelectorAll('article,main,section,div').forEach(function(el){
     var ps=[].slice.call(el.querySelectorAll(':scope>p,:scope>div>p,:scope>div>div>p'))
       .map(function(e){return (e.innerText||'').trim()}).filter(function(p){return p.length>40});
     var n=ps.join('').length; if(n>tam){tam=n;melhor=ps}
   });
   var m=function(q){var x=document.querySelector(q);return x?x.content:''};
   completion({titulo:(m('meta[property="og:title"]')||document.title).trim(),
     texto:melhor.join('\n\n').slice(0,40000),
     fonte:(m('meta[property="og:site_name"]')||location.hostname.replace(/^www\./,'')).trim()});
   ```
3. Três ações **Obter valor do dicionário**, sobre o *Resultado do JavaScript*, com as chaves `titulo`, `texto` e `fonte`.
4. Ação **Obter conteúdo do URL**:
   - URL: `https://api.github.com/repos/macoutinho-hub/biblioteca-audio/actions/workflows/biblioteca.yml/dispatches`
   - Método: **POST**
   - Cabeçalhos: `Authorization` = `Bearer A_SUA_CHAVE` · `Accept` = `application/vnd.github+json`
   - Corpo do pedido: **JSON** › `ref` = `main` · `inputs` = **Dicionário** com `url` (vazio), `texto`, `titulo`, `fonte` (os três valores do passo 3) e `tipo` = `artigo`
5. Ação **Mostrar notificação**: "A preparar o áudio…".

Uso: no Safari, com o artigo aberto › **Partilhar › Ouvir no carro**. Em 1 a 3 minutos, o episódio aparece na biblioteca e na app Podcasts.

**Alternativa sem atalho:** no Safari, ative o modo Leitor (ícone **ᴀA**) › selecione e copie o texto › biblioteca › **+ Adicionar › Texto** › cole.

## Personalizar

Em `config.json`:
- `titulo`, `descricao`, `autor`: o que aparece na app Podcasts.
- `voz`: `pt-PT-RaquelNeural` (feminina, predefinida) ou `pt-PT-DuarteNeural` (masculina).
- `ritmo`: velocidade da leitura, por exemplo `+10%` (mais rápido) ou `-5%`.
- `base_url`: só se usar um domínio próprio.

A capa é `capa.png` (1400×1400). Pode substituí-la por outra.

## Testar no computador (opcional)

```bash
pip install -r requirements.txt
python scripts/ler_texto.py --url https://...
python scripts/gerar_feed.py
python -m http.server 8000      # abrir http://localhost:8000
```

---

## Privacidade e limites

- **O site é público, mas não está listado.** O feed tem a etiqueta `itunes:block` e não aparece no diretório da Apple, mas quem tiver o link (ou encontrar o repositório) consegue ouvir os áudios. **Não use para emails com dados pessoais de alunos ou de colegas.** Nos emails, a descrição fica vazia e o texto original não é arquivado, mas o áudio fica acessível.
- **Espaço:** cada hora de leitura ocupa cerca de 45 MB. O GitHub recomenda repositórios abaixo de 1 GB, o que dá umas 20 horas. Apague os episódios antigos (o `.mp3` e o `.json`) de vez em quando.
- **Voz:** o edge-tts usa o serviço de leitura em voz alta do Microsoft Edge. Não é uma API oficial: funciona bem há anos, mas a Microsoft pode alterá-lo. Se um dia deixar de funcionar, basta trocar a função `sintetizar()` em `scripts/ler_texto.py` (por exemplo, pelo Piper, que corre offline).
