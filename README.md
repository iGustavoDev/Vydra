<div align="center">

<img src="docs/icon.png" alt="Ícone do Vydra" width="96">

# Vydra

**Baixe vídeos, músicas e playlists colando só o link.**<br>
YouTube, TikTok, Instagram, Facebook, X, Dailymotion e [centenas de outros sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md).

[![Versão](https://img.shields.io/github/v/release/iGustavoDev/Vydra?style=flat-square&label=vers%C3%A3o&color=d97757)](https://github.com/iGustavoDev/Vydra/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/iGustavoDev/Vydra/total?style=flat-square&label=downloads&color=555)](https://github.com/iGustavoDev/Vydra/releases)
[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?style=flat-square&logo=windows&logoColor=white)](#-instalação)
[![Feito com Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)](#-para-desenvolvedores)

<br>

<a href="https://github.com/iGustavoDev/Vydra/releases/latest">
  <img src="https://img.shields.io/badge/Baixar%20para%20Windows-d97757?style=for-the-badge&logo=windows&logoColor=white" alt="Baixar o Vydra para Windows" height="44">
</a>

<sub>Portátil, sem instalador · Windows 10 e 11 (64 bits) · grátis</sub>

<br><br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/screenshot-light.png">
  <img src="docs/screenshot-dark.png" alt="Tela inicial do Vydra" width="860">
</picture>

</div>

---

## ✨ Recursos

| Recurso | Como funciona |
|---|---|
| 🔗 **Cole e pronto** | Links de vídeo, Short, playlist ou canal, ou vários links de uma vez (um por linha). O Vydra também sugere o link que você acabou de copiar. |
| 👀 **Prévia antes de baixar** | Thumbnail, canal, visualizações, qualidades disponíveis e tamanho estimado. |
| 🎬 **Vídeo** | MP4 ou MKV, de 144p até 4K, ou só a imagem, sem áudio. |
| 🎵 **Áudio** | MP3, M4A, OPUS, FLAC ou WAV, de 128 a 320 kbps. |
| 📃 **Playlists** | Marque ou desmarque vídeos e filtre por título. Os arquivos ficam numerados numa subpasta. |
| ✂️ **Extras** | Legendas (embutidas ou `.srt`, inclusive as automáticas), capa, metadados, capítulos, corte de trecho e SponsorBlock para pular patrocínios (YouTube). |
| ⚡ **Fila** | Até 4 downloads em paralelo, com progresso, velocidade e tempo restante. Pause, retome, cancele ou tente de novo. |
| 🕘 **Histórico** | Na barra lateral, com busca, "abrir", "mostrar na pasta" e "baixar novamente". |
| 🎨 **Do seu jeito** | Pasta de destino, modelo de nome, formatos padrão, limite de velocidade e tema claro, escuro ou do sistema. |
| 🔄 **Sempre atualizado** | O Vydra avisa quando sai versão nova e se atualiza sozinho, com um clique. |

> [!NOTE]
> Só conteúdo público: o Vydra não pede login nem usa os cookies do seu navegador.

---

## 📥 Instalação

O Vydra é **portátil**: não tem instalador. É só baixar, extrair e abrir.

### 1. Baixe o programa

Abra a página da **[última versão](https://github.com/iGustavoDev/Vydra/releases/latest)** e, na seção **Assets**, clique no arquivo:

```
Vydra-vX.Y.Z-windows-x64.zip
```

> [!IMPORTANT]
> Não baixe os arquivos **Source code (zip)** e **Source code (tar.gz)**. O GitHub cria esses automaticamente, e eles têm só o código-fonte, sem o programa.

### 2. Extraia numa pasta sua

1. Clique com o botão direito no `.zip` baixado → **Extrair tudo…**
2. Em **Destino**, escolha uma pasta da sua conta, por exemplo:
   ```
   C:\Users\SeuUsuário\Apps
   ```
3. Clique em **Extrair**. O `.zip` já tem uma pasta `Vydra` dentro, então o programa fica em `Apps\Vydra`.

> [!TIP]
> Evite `C:\Arquivos de Programas`: lá o Windows não deixa o Vydra gravar, e ele não consegue se atualizar sozinho.

### 3. Abra o Vydra

Entre na pasta `Vydra` e dê dois cliques em **`Vydra.exe`**.

Na primeira vez, o Windows pode mostrar a tela azul **"O Windows protegeu o computador"**. Isso acontece com programas novos que não têm assinatura digital (um certificado pago). Para abrir:

1. Clique em **Mais informações**.
2. Clique em **Executar assim mesmo**.

O aviso só aparece na primeira vez.

### 4. (Opcional) Crie um atalho

Clique com o botão direito em `Vydra.exe` → **Mostrar mais opções** → **Enviar para** → **Área de trabalho (criar atalho)**. Para fixar no Menu Iniciar, use **Fixar em Iniciar** no mesmo menu.

---

## 🔄 Atualizações

Você não precisa voltar a esta página. Quando sai uma versão nova:

1. Ao abrir, o Vydra mostra o aviso **"Nova versão do Vydra disponível"**. Você também pode verificar em **Configurações → Atualizações**.
2. Clique em **Ver e atualizar** → **Baixar e instalar**.
3. O Vydra baixa **só os arquivos que mudaram**, fecha, se atualiza e abre de novo, já na versão nova.

Se algo der errado no meio, a versão anterior volta para o lugar automaticamente. As suas configurações e o histórico não são afetados.

O **motor de download** (yt-dlp) também se atualiza sozinho: uma vez por dia o Vydra procura uma versão nova e baixa em segundo plano. Ela passa a valer na próxima vez que você abrir o app.

> [!TIP]
> Os sites mudam com frequência. Se os downloads começarem a falhar, abra **Configurações → Motor** e clique em **Verificar atualização do yt-dlp** para atualizar na hora.

---

## ❓ Dúvidas comuns

<details>
<summary><b>Apareceu "O Windows protegeu o computador". É seguro?</b></summary>
<br>

O aviso aparece para qualquer programa novo sem assinatura digital paga, e não indica que o programa tenha vírus. Clique em **Mais informações** → **Executar assim mesmo**. O código do Vydra é aberto e está todo neste repositório.
</details>

<details>
<summary><b>O programa não abre ou a janela fica em branco</b></summary>
<br>

O Vydra usa o **Microsoft Edge WebView2**, que já vem no Windows 11 e no Windows 10 atualizado. Se ele estiver faltando, instale pela [página oficial da Microsoft](https://developer.microsoft.com/microsoft-edge/webview2/) (opção *Evergreen Bootstrapper*).
</details>

<details>
<summary><b>Onde ficam meus downloads e meus dados?</b></summary>
<br>

- **Downloads:** na pasta `Downloads` do Windows. Dá para trocar em **Configurações → Geral**.
- **Configurações, histórico e logs:** em `%APPDATA%\Vydra`. Cole esse endereço na barra do Explorador de Arquivos para abrir.
</details>

<details>
<summary><b>Como desinstalar?</b></summary>
<br>

1. Apague a pasta `Vydra` onde você extraiu o programa.
2. Para apagar também as configurações e o histórico, apague a pasta `%APPDATA%\Vydra`.
</details>

---

## 🛠 Para desenvolvedores

<details>
<summary><b>Rodar pelo código</b></summary>
<br>

```powershell
pip install -r requirements.txt
python main.py
```

| Variável | Efeito |
|---|---|
| `VYDRA_DEBUG=1` | Abre o DevTools da interface. |
| `VYDRA_DEBUG_PORT=9333` | Expõe a porta de depuração do WebView2, para testes automatizados. |

Para um diagnóstico sem janela, que analisa e baixa um vídeo em MP3: `python main.py --selftest <pasta>`.
</details>

<details>
<summary><b>Gerar o executável</b></summary>
<br>

```powershell
.\build.ps1
```

Gera `dist\Vydra\Vydra.exe` e `dist\Vydra-portable.zip`. O script copia ffmpeg, ffprobe e deno do `PATH` para `bin\`.
</details>

<details>
<summary><b>Publicar uma versão</b></summary>
<br>

```powershell
git tag v1.2.0
git push --tags
```

O GitHub Actions ([`release.yml`](.github/workflows/release.yml)) gera o build no Windows, grava a versão da tag no app e publica a Release com o `.zip` e o `manifest.json` (SHA-256 de cada arquivo, usado pela atualização parcial). Rodando o workflow manualmente na aba **Actions**, ele só gera o build, sem publicar.

**Ferramentas (ffmpeg, ffprobe, deno):** têm versão fixa, guardada na Release `tools-N` (pré-lançamento), para que a pasta `bin\` não mude a cada build. Para atualizá-las, troque `TOOLS_TAG` (e, se quiser, `DENO_VERSION`) no workflow.
</details>

<details>
<summary><b>Estrutura do projeto</b></summary>
<br>

| Caminho | O que faz |
|---|---|
| `main.py` | Janela pywebview e modo `--selftest` (diagnóstico sem janela) |
| `app/api.py` | Métodos chamados pela interface |
| `app/extractor.py` | Analisa o link (vídeo, playlist ou canal) |
| `app/options.py` | Converte as escolhas da interface em opções do yt-dlp |
| `app/queue_manager.py` | Fila, progresso, pausar e cancelar |
| `app/engine.py` | Carrega o yt-dlp e localiza ffmpeg e deno |
| `app/updater.py` | Atualiza o motor yt-dlp (sozinho, uma vez por dia, ou pelo botão) |
| `app/selfupdate.py` | Atualiza o próprio Vydra a partir das Releases, baixando só o que mudou |
| `app/version.py` | Versão do app (gravada pelo workflow a partir da tag) |
| `app/settings.py`, `app/history.py` | Configurações em JSON e histórico em SQLite |
| `web/` | Interface em HTML, CSS e JavaScript puro, sem build |
| `docs/` | Imagens deste README |
</details>

---

<div align="center">
<sub>Feito com <a href="https://github.com/yt-dlp/yt-dlp">yt-dlp</a>, <a href="https://pywebview.flowrl.com/">pywebview</a> e <a href="https://ffmpeg.org/">FFmpeg</a>.<br>
Baixe apenas conteúdo que você tem direito de usar.</sub>
</div>
