# Vydra

App desktop para Windows que baixa vídeos e playlists com o [yt-dlp](https://github.com/yt-dlp/yt-dlp): YouTube, TikTok, Facebook, Instagram, X, Dailymotion e [centenas de outros sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md).
Só conteúdo público: o app não usa login nem cookies de navegador.
A interface é limpa, no estilo das ferramentas de IA: basta colar o link.

## Como usar

- **Download:** baixe o `.zip` da [última release](https://github.com/iGustavoDev/Vydra/releases/latest), descompacte e abra `Vydra.exe`.
- **Executável portátil (build local):** abra `dist\Vydra\Vydra.exe`, ou descompacte `dist\Vydra-portable.zip` em qualquer PC com Windows 10/11. Não precisa instalar nada.
- **Pelo código:** rode `pip install -r requirements.txt` e depois `python main.py`. Defina `VYDRA_DEBUG=1` para abrir o DevTools, ou `VYDRA_DEBUG_PORT=9333` para expor a porta de depuração do WebView2 (testes automatizados).
- **Gerar o .exe:** rode `.\build.ps1`. Ele copia ffmpeg, ffprobe e deno do PATH para `bin\`.
- **Publicar uma versão:** rode `git tag v1.0.0` e depois `git push --tags`. O GitHub Actions gera o `.zip` e cria a Release.
- **Ferramentas (ffmpeg, ffprobe, deno):** têm versão fixa, guardada na Release `tools-N` (pré-lançamento). Para atualizá-las, troque `TOOLS_TAG` (e, se quiser, `DENO_VERSION`) em `.github/workflows/release.yml`.

## Recursos

- Aceita links de vídeo, Short, playlist e canal, e também vários links de uma vez (um por linha).
- Detecta um link copiado na área de transferência.
- Mostra uma prévia com thumbnail, canal, visualizações, qualidades disponíveis e tamanho estimado.
- **Vídeo:** MP4 ou MKV, de 144p até 4K, ou só a imagem, sem áudio.
- **Áudio:** MP3, M4A, OPUS, FLAC ou WAV, de 128 a 320 kbps.
- **Playlist:** marque ou desmarque vídeos e filtre por título. Os arquivos ficam numerados numa subpasta.
- **Extras:**
  - legendas (embutidas ou `.srt`, incluindo as automáticas);
  - capa, metadados e capítulos;
  - corte de trecho;
  - SponsorBlock, para remover ou marcar patrocínios (só YouTube).
- **Fila:** downloads em paralelo (1 a 4), com progresso, velocidade e tempo restante. Dá para pausar, retomar, cancelar e tentar de novo.
- **Histórico:** fica na barra lateral, com busca, "abrir", "mostrar na pasta" e "baixar novamente".
- **Configurações:** pasta, modelo de nome, padrões, limite de velocidade, arquivo de registro e tema claro, escuro ou do sistema.
- **Atualização do próprio Vydra pelo app:** ao abrir, ele avisa se há versão nova (ou verifique em Configurações → Atualizações). Um clique baixa, confere e instala, e o app reabre já atualizado. Só os arquivos que mudaram são baixados (em geral ~13 MB em vez do pacote inteiro).
- **Atualização do motor yt-dlp pelo app**, em Configurações → Motor, sem reinstalar.

## Estrutura

| Caminho | O que faz |
|---|---|
| `main.py` | Janela pywebview e modo `--selftest <pasta>` (diagnóstico sem janela) |
| `app/api.py` | Métodos chamados pela interface |
| `app/extractor.py` | Analisa o link (vídeo, playlist ou canal) |
| `app/options.py` | Converte as escolhas da interface em opções do yt-dlp |
| `app/queue_manager.py` | Fila, progresso, pausar e cancelar |
| `app/engine.py` | Carrega o yt-dlp e localiza ffmpeg e deno |
| `app/updater.py` | Atualiza o motor yt-dlp |
| `app/selfupdate.py`, `app/version.py` | Atualiza o próprio Vydra a partir das Releases; versão do app (gravada pelo workflow) |
| `app/settings.py`, `app/history.py` | Configurações em JSON e histórico em SQLite |
| `web/` | Interface em HTML, CSS e JS puro, sem build |

Os dados do usuário ficam em `%APPDATA%\Vydra`: configurações, histórico, logs, motor atualizado e temporários.

> Baixe apenas conteúdo que você tem direito de usar.
