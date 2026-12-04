# Biblioteca de Áudio

Artigos, emails e resumos de livros transformados num **podcast privado** para ouvir no carro (CarPlay), com uma página web simples para ouvir e pesquisar no computador.

- **Resumos conversados**: áudios do NotebookLM (basta largar o ficheiro na pasta `audios/`).
- **Leitura integral**: o texto é lido do princípio ao fim por uma voz neural portuguesa do Azure (Raquel, Duarte ou Fernanda).
- **Alojamento**: GitHub Pages, sem custos. Um GitHub Action gera o feed e publica o site sozinho.

```
audios/     MP3 (e um .json por episódio com título, tipo e data)
entrada/    textos à espera de ser lidos (.txt, .md, .eml)
textos/     arquivo dos textos já convertidos
scripts/    ler_texto.py (Azure) e gerar_feed.py (RSS)
index.html  página para ouvir no browser
feed.xml    feed do podcast (gerado automaticamente)
```

---

## Instalação (uma vez, cerca de 15 minutos)

### 1. Pôr o repositório no GitHub
1. No **GitHub Desktop**: *File › Add local repository* › escolher esta pasta › *Create repository* › *Publish repository*.
2. Nome: `biblioteca-audio`. **Desmarque "Keep this code private"**: o GitHub Pages gratuito só funciona com repositórios públicos (ver *Privacidade*, mais abaixo).

### 2. Ativar o site
No GitHub: *Settings › Pages › Build and deployment › Source:* **GitHub Actions**.

### 3. Criar a voz no Azure
1. Em [portal.azure.com](https://portal.azure.com): *Criar recurso* › **Speech** (Serviços de IA do Azure).
2. Região: **West Europe**. Escalão de preço: **Free F0**, que chega para uso pessoal.
3. Depois de criado: *Chaves e Ponto Final* › copiar a **Chave 1** e a **Localização** (ex.: `westeurope`).

### 4. Guardar as chaves no GitHub
*Settings › Secrets and variables › Actions › New repository secret*, duas vezes:

| Nome | Valor |
|---|---|
| `AZURE_SPEECH_KEY` | a chave copiada |
| `AZURE_SPEECH_REGION` | `westeurope` |

### 5. Primeira publicação
Em *Actions › Biblioteca › Run workflow* (com os campos vazios). Ao fim de cerca de 1 minuto, o site fica em:

**https://macoutinho-hub.github.io/biblioteca-audio/**

(Se o utilizador GitHub for outro, o endereço ajusta-se sozinho.)

### 6. Subscrever no iPhone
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

## Atalho do iPhone: "Ouvir no carro" (opcional)

Permite, no Safari ou no Mail, tocar em **Partilhar › Ouvir no carro** e o artigo entra na biblioteca.

1. No GitHub: *Settings (da conta) › Developer settings › Fine-grained tokens › Generate new token*.
   - Repository access: **só** `biblioteca-audio`.
   - Permissions › **Actions: Read and write**.
   - Copie o token.
2. Na app **Atalhos**, crie um atalho novo:
   - *Detalhes* › ativar **Mostrar na Folha de Partilha** (tipos: URLs e Texto).
   - Ação **Obter conteúdo do URL**:
     - URL: `https://api.github.com/repos/macoutinho-hub/biblioteca-audio/actions/workflows/biblioteca.yml/dispatches`
     - Método: **POST**
     - Cabeçalhos: `Authorization` = `Bearer O_SEU_TOKEN` · `Accept` = `application/vnd.github+json`
     - Corpo do pedido: **JSON** › `ref` = `main` · `inputs` (Dicionário) › `texto` = *Entrada do Atalho*
   - Ação **Mostrar notificação**: "A preparar o áudio…"
3. Dê-lhe o nome **Ouvir no carro**.

Funciona com links (o script deteta que é um URL) e com texto selecionado. Textos muito longos (livros inteiros) devem ir por ficheiro em `entrada/`.

---

## Personalizar

Em `config.json`:
- `titulo`, `descricao`, `autor`: o que aparece na app Podcasts.
- `voz`: `pt-PT-RaquelNeural` (feminina, predefinida), `pt-PT-DuarteNeural` (masculina) ou `pt-PT-FernandaNeural`.
- `base_url`: só se usar um domínio próprio.

A capa é `capa.png` (1400×1400). Pode substituí-la por outra.

## Testar no computador (opcional)

```bash
pip install -r requirements.txt
export AZURE_SPEECH_KEY=...  AZURE_SPEECH_REGION=westeurope
python scripts/ler_texto.py --url https://...
python scripts/gerar_feed.py
python -m http.server 8000      # abrir http://localhost:8000
```

---

## Privacidade e limites

- **O site é público, mas não está listado.** O feed tem a etiqueta `itunes:block` e não aparece no diretório da Apple, mas quem tiver o link (ou encontrar o repositório) consegue ouvir os áudios. **Não use para emails com dados pessoais de alunos ou de colegas.** Nos emails, a descrição fica vazia e o texto original não é arquivado, mas o áudio fica acessível.
- **Espaço:** cada hora de leitura ocupa cerca de 45 MB. O GitHub recomenda repositórios abaixo de 1 GB, o que dá umas 20 horas. Apague os episódios antigos (o `.mp3` e o `.json`) de vez em quando.
- **Custo do Azure:** o escalão gratuito tem um limite mensal de caracteres. Cada episódio guarda no `.json` quantos caracteres gastou.
