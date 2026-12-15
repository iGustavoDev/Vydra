"""Traduz erros do yt-dlp para mensagens claras em português."""
import re

_RULES = [
    (r"Private video|This video is private", "Este vídeo é privado."),
    (r"members[- ]only|Join this channel", "Vídeo exclusivo para membros do canal."),
    (r"Sign in to confirm your age|age[- ]restricted|inappropriate for some users",
     "Vídeo com restrição de idade: o YouTube exige login para baixá-lo."),
    (r"Sign in to confirm you.re not a bot", "O YouTube pediu verificação anti-robô. Aguarde alguns minutos e tente de novo."),
    (r"Video unavailable|video is unavailable|This video has been removed|not available|no longer available",
     "Vídeo indisponível (removido, bloqueado ou restrito na sua região)."),
    (r"Premieres in|This live event will begin", "Essa transmissão/estreia ainda não começou."),
    (r"Unsupported URL", "Esse site ou link não é suportado."),
    (r"log ?in|logged[- ]in|sign ?in|authenticat|cookies|rate-limit reached|empty media response",
     "Esse conteúdo exige login no site, e o app não usa contas. Só dá para baixar conteúdo público."),
    (r"No video formats found|no video in this", "Não encontrei vídeo nesse link (pode ser só imagem ou texto)."),
    (r"Incomplete YouTube ID|Invalid URL|is not a valid URL", "Link inválido ou incompleto."),
    (r"HTTP Error 404|Not Found", "Página não encontrada (link errado ou removido)."),
    (r"HTTP Error 429|Too Many Requests", "Muitas requisições ao YouTube. Aguarde um pouco e tente novamente."),
    (r"HTTP Error 403", "Acesso negado pelo YouTube (403). Tente atualizar o motor yt-dlp nas configurações."),
    (r"getaddrinfo failed|Name or service not known|Failed to resolve|No address associated|"
     r"Connection refused|timed out|Unable to download webpage|ConnectionResetError|RemoteDisconnected",
     "Falha de conexão. Verifique sua internet."),
    (r"ffmpeg (is )?not (found|installed)|ffprobe.*not found", "FFmpeg não encontrado. Ele é necessário para juntar e converter arquivos."),
    (r"No space left on device|Errno 28", "Sem espaço em disco."),
    (r"Permission denied|Errno 13", "Sem permissão para gravar na pasta de destino."),
    (r"Requested format is not available", "O formato/qualidade escolhido não está disponível para este vídeo."),
    (r"n challenge solving failed|JavaScript runtime", "Não foi possível resolver o desafio do YouTube. Atualize o motor yt-dlp nas configurações."),
]


def friendly_error(err) -> str:
    msg = str(err)
    msg = re.sub(r"\x1b\[[0-9;]*m", "", msg)
    for pattern, text in _RULES:
        if re.search(pattern, msg, re.I):
            return text
    msg = re.sub(r"^(ERROR:\s*)?(\[[^\]]+\]\s*)?([A-Za-z0-9_-]{11}:\s*)?", "", msg).strip()
    return msg[:300] or "Erro desconhecido."
