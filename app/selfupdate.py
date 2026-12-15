"""Atualização do próprio Vydra a partir das Releases do GitHub.

Fluxo:
1. check()    consulta a última Release e compara com a versão do app;
2. download() monta a versão nova numa pasta temporária. Primeiro tenta baixar só os arquivos
              que mudaram (lendo trechos do .zip com HTTP Range); se não der, baixa o .zip
              inteiro e confere o SHA-256 publicado pelo GitHub;
3. install()  grava um script PowerShell que espera o app fechar, troca a pasta do app pela nova
              (guardando a antiga como backup), abre a versão nova e apaga o backup.
              Se algo falhar, a pasta antiga volta para o lugar e o app antigo é aberto de novo.
O resultado fica em update/result.json e é lido na abertura seguinte (pop_result()).
"""
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from pathlib import Path

from . import paths
from .version import __version__

log = logging.getLogger(__name__)

REPO = "iGustavoDev/Vydra"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
UA = {"User-Agent": "Vydra-desktop", "Accept": "application/vnd.github+json"}
ASSET_RE = re.compile(r"^Vydra-.+-windows-x64\.zip$")
MANIFEST_RE = re.compile(r"^Vydra-.+-manifest\.json$")

UPDATE_DIR = paths.DATA_DIR / "update"
STAGING_DIR = UPDATE_DIR / "staging"
RESULT_FILE = UPDATE_DIR / "result.json"
SCRIPT_FILE = UPDATE_DIR / "apply_update.ps1"
SCRIPT_LOG = UPDATE_DIR / "apply_update.log"

# O script precisa de um console, ainda que oculto: com DETACHED_PROCESS o powershell.exe
# sai na hora com código 0 sem executar nada. CREATE_NO_WINDOW dá um console invisível.
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000  # não morrer junto se o app estiver num "job" do Windows


def _norm(v: str):
    """'1.2.3' → (1, 2, 3). Devolve None para versões fora do padrão (ex.: 'dev')."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def _get(url: str, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 — URL fixa do GitHub


def _latest_release() -> dict:
    try:
        with _get(API) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise RuntimeError("Nenhuma versão publicada ainda.") from e
        if e.code == 403:
            raise RuntimeError("Limite de consultas ao GitHub atingido. Tente de novo mais tarde.") from e
        raise


def _asset(release: dict):
    return next((a for a in release.get("assets", []) if ASSET_RE.match(a.get("name", ""))), None)


def install_blocker() -> str | None:
    """Motivo pelo qual o app não consegue se atualizar sozinho (ou None se consegue)."""
    if not paths.FROZEN:
        return "Rodando pelo código-fonte: use git pull para atualizar."
    if _norm(__version__) is None:
        return "Esta é uma versão de desenvolvimento, sem atualização automática."
    for d in (paths.EXE_DIR, paths.EXE_DIR.parent):
        probe = d / ".vydra-write-test"
        try:
            probe.write_bytes(b"")
            probe.unlink()
        except OSError:
            return f"Sem permissão para gravar em {d}. Baixe a nova versão pela página de Releases."
    return None


def current_version() -> str:
    return __version__


def check() -> dict:
    release = _latest_release()
    latest = (release.get("tag_name") or "").lstrip("v")
    cur, new = _norm(__version__), _norm(latest)
    asset = _asset(release)
    available = bool(cur and new and new > cur and asset)
    blocker = install_blocker() if available else None
    size = asset.get("size") if asset else None
    if available and not blocker:
        try:  # tamanho real do download, se der para baixar só o que mudou
            with _RemoteFile(asset["browser_download_url"], asset["size"]) as rf:
                plan = _plan(rf, paths.EXE_DIR)
            if plan:
                size = plan["bytes"]
        except Exception as e:  # noqa: BLE001 — sem plano, mostra o tamanho do pacote inteiro
            log.info("plano de atualização parcial indisponível: %s", e)
    return {
        "current": __version__,
        "latest": latest,
        "update_available": available,
        "notes": (release.get("body") or "").strip()[:4000],
        "page": release.get("html_url") or RELEASES_URL,
        "size": size,
        "full_size": asset.get("size") if asset else None,
        "blocker": blocker,
    }


def _safe_extract(zip_path: Path, dest: Path):
    dest_root = dest.resolve()
    with zipfile.ZipFile(zip_path) as z:
        for m in z.infolist():
            target = (dest / m.filename).resolve()
            if dest_root not in target.parents and target != dest_root:
                raise RuntimeError(f"Arquivo suspeito no pacote: {m.filename}")
        z.extractall(dest)


# ------------------------------------------------------------------ atualização parcial
# O .zip da Release tem no final um índice (central directory) com nome, tamanho e CRC32 de
# cada arquivo. Lendo só esse índice com requisições HTTP Range, dá para comparar com a
# instalação atual e baixar apenas os trechos do .zip com os arquivos que mudaram.

PARTIAL_MAX_RATIO = 0.6       # acima disso, baixar o pacote inteiro compensa mais
MERGE_GAP = 1 << 20           # trechos separados por menos que isso viram uma requisição só
GROUP_MAX = 32 << 20          # limite de memória por requisição agrupada
TAIL_PREFETCH = 512 << 10     # o índice costuma caber no último meio MB


class _RemoteFile:
    """Arquivo remoto somente leitura, com seek, lido por HTTP Range (o suficiente para o zipfile)."""

    def __init__(self, url: str, size: int):
        self.url, self.size, self.pos = url, size, 0
        self.segments: list[tuple[int, bytes]] = []
        self.requests = 0
        self.prefetch(max(0, size - TAIL_PREFETCH), size)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.segments.clear()

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = {0: offset, 1: self.pos + offset, 2: self.size + offset}[whence]
        return self.pos

    def _open(self, start: int, end: int):
        req = urllib.request.Request(self.url, headers={**UA, "Accept": "*/*", "Range": f"bytes={start}-{end - 1}"})
        r = urllib.request.urlopen(req, timeout=60)  # noqa: S310 — URL da Release no GitHub
        if r.status != 206:
            r.close()
            raise RuntimeError("o servidor não aceitou download parcial")
        self.requests += 1
        return r

    def prefetch(self, start: int, end: int, on_bytes=None):
        """Baixa [start, end) e guarda na memória para as leituras seguintes."""
        buf = bytearray()
        with self._open(start, end) as r:
            while chunk := r.read(1 << 18):
                buf += chunk
                if on_bytes:
                    on_bytes(len(chunk))
        if len(buf) != end - start:
            raise RuntimeError("download parcial incompleto")
        self.segments.append((start, bytes(buf)))

    def drop(self, start: int):
        self.segments = [s for s in self.segments if s[0] != start]

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0:
            return b""
        for start, data in self.segments:
            if start <= self.pos and self.pos + n <= start + len(data):
                out = data[self.pos - start:self.pos - start + n]
                self.pos += n
                return out
        with self._open(self.pos, self.pos + n) as r:  # leitura avulsa (rara)
            out = r.read()
        self.pos += len(out)
        return out


def _rel(name: str) -> str | None:
    """'Vydra/_internal/x.dll' → '_internal/x.dll' (None para pastas e nomes estranhos)."""
    name = name.replace("\\", "/")
    if name.endswith("/") or not name.startswith("Vydra/"):
        return None
    rel = name[len("Vydra/"):]
    if not rel or rel.startswith("/") or ".." in rel.split("/") or ":" in rel:
        raise RuntimeError(f"Arquivo suspeito no pacote: {name}")
    return rel


def _crc32(path: Path) -> int:
    crc = 0
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            crc = zlib.crc32(chunk, crc)
    return crc


def _plan(rf: _RemoteFile, install_dir: Path) -> dict | None:
    """Compara o índice do .zip remoto com a instalação. None = baixar o pacote inteiro."""
    if not (install_dir / "Vydra.exe").is_file():
        return None
    zf = zipfile.ZipFile(rf)
    infos = sorted(zf.infolist(), key=lambda i: i.header_offset)
    files, changed = [], []
    for idx, info in enumerate(infos):
        rel = _rel(info.filename)
        if rel is None:
            continue
        local = install_dir / rel
        same = local.is_file() and local.stat().st_size == info.file_size and _crc32(local) == info.CRC
        nxt = infos[idx + 1].header_offset if idx + 1 < len(infos) else zf.start_dir
        files.append((rel, info, same))
        if not same:
            changed.append((info.header_offset, nxt))
    if not files or not any(r == "Vydra.exe" for r, _, _ in files):
        raise RuntimeError("Pacote inválido: Vydra.exe não encontrado.")
    groups: list[list[int]] = []
    for start, end in changed:
        if groups and start - groups[-1][1] <= MERGE_GAP and end - groups[-1][0] <= GROUP_MAX:
            groups[-1][1] = end
        else:
            groups.append([start, end])
    total = sum(e - s for s, e in groups)
    if total > PARTIAL_MAX_RATIO * rf.size:
        return None
    return {"zip": zf, "files": files, "groups": groups, "bytes": total,
            "changed": sum(1 for *_, same in files if not same)}


def _load_manifest(release: dict) -> dict | None:
    """Lista com o SHA-256 de cada arquivo, publicada pelo workflow (versões antigas não têm)."""
    asset = next((a for a in release.get("assets", []) if MANIFEST_RE.match(a.get("name", ""))), None)
    if not asset:
        return None
    with _get(asset["browser_download_url"], timeout=30) as r:
        raw = r.read()
    expected = (asset.get("digest") or "").removeprefix("sha256:").lower()
    if expected and hashlib.sha256(raw).hexdigest() != expected:
        raise RuntimeError("manifest.json não confere com o publicado")
    return json.loads(raw.decode("utf-8-sig"))["files"]


def _download_partial(release: dict, asset: dict, install_dir: Path, progress) -> dict | None:
    """Monta a versão nova em STAGING_DIR baixando só o que mudou. None = usar o pacote inteiro."""
    with _RemoteFile(asset["browser_download_url"], asset["size"]) as rf:
        plan = _plan(rf, install_dir)
        if plan is None:
            return None
        manifest = _load_manifest(release)
        by_offset = {info.header_offset: (rel, info) for rel, info, same in plan["files"] if not same}
        offsets = sorted(by_offset)
        dest_root = STAGING_DIR / "Vydra"
        done = 0

        def on_bytes(n):
            nonlocal done
            done += n
            progress("download", done, plan["bytes"])

        progress("download", 0, plan["bytes"])
        for start, end in plan["groups"]:
            rf.prefetch(start, end, on_bytes)
            for off in (o for o in offsets if start <= o < end):
                rel, info = by_offset[off]
                dest = dest_root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                sha = hashlib.sha256()
                with plan["zip"].open(info) as src, open(dest, "wb") as out:  # o zipfile confere o CRC32
                    while chunk := src.read(1 << 20):
                        out.write(chunk)
                        sha.update(chunk)
                want = (manifest or {}).get(rel, {}).get("sha256")
                if manifest is not None and sha.hexdigest() != want:
                    raise RuntimeError(f"{rel} não confere com o manifest.json (SHA-256)")
            rf.drop(start)

        progress("extract", 0, 0)  # copia o que não mudou da instalação atual
        for rel, _info, same in plan["files"]:
            if same:
                dest = dest_root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(install_dir / rel, dest)
        log.info("atualização parcial: %d de %d arquivos, %.1f MB em %d requisições",
                 plan["changed"], len(plan["files"]), plan["bytes"] / 1e6, rf.requests)
        return {"mode": "partial", "bytes": plan["bytes"], "changed": plan["changed"]}


def _download_full(asset: dict, progress) -> dict:
    zip_path = UPDATE_DIR / asset["name"]
    part = zip_path.with_name(zip_path.name + ".part")
    total, done, sha = asset.get("size") or 0, 0, hashlib.sha256()
    with _get(asset["browser_download_url"], timeout=60) as r, open(part, "wb") as f:
        total = int(r.headers.get("Content-Length") or total)
        while chunk := r.read(1 << 18):
            f.write(chunk)
            sha.update(chunk)
            done += len(chunk)
            progress("download", done, total)
    if total and done != total:
        raise RuntimeError("Download incompleto. Tente de novo.")

    expected = (asset.get("digest") or "").removeprefix("sha256:").lower()
    if expected and sha.hexdigest() != expected:
        part.unlink(missing_ok=True)
        raise RuntimeError("O arquivo baixado não confere com o publicado (SHA-256). Tente de novo.")
    part.replace(zip_path)

    progress("extract", 0, 0)
    _safe_extract(zip_path, STAGING_DIR)
    zip_path.unlink(missing_ok=True)
    return {"mode": "full", "bytes": total}


def download(progress=None, install_dir: Path | None = None) -> dict:
    """Baixa e prepara a nova versão em STAGING_DIR. progress(stage, done, total) informa o andamento.

    Tenta primeiro baixar só os arquivos que mudaram; se não der (ou não compensar), baixa o
    pacote inteiro.
    """
    progress = progress or (lambda *a: None)
    install_dir = install_dir or paths.EXE_DIR
    release = _latest_release()
    asset = _asset(release)
    if not asset:
        raise RuntimeError("A versão mais recente não tem o pacote para Windows.")
    latest = (release.get("tag_name") or "").lstrip("v")

    shutil.rmtree(UPDATE_DIR, ignore_errors=True)
    UPDATE_DIR.mkdir(parents=True, exist_ok=True)
    info = None
    try:
        info = _download_partial(release, asset, install_dir, progress)
    except Exception as e:  # noqa: BLE001 — qualquer falha aqui cai no pacote inteiro
        log.warning("atualização parcial falhou, baixando o pacote inteiro: %s", e)
        shutil.rmtree(STAGING_DIR, ignore_errors=True)
    if info is None:
        info = _download_full(asset, progress)

    if not (STAGING_DIR / "Vydra" / "Vydra.exe").is_file():
        raise RuntimeError("Pacote inválido: Vydra.exe não encontrado.")
    return {"version": latest, "ready": True, **info}


# Script que roda com o app fechado. Só ASCII: o PowerShell 5.1 lê .ps1 sem BOM como ANSI.
# -WindowStyle Maximized: sem ele o Start-Process força janela "normal" e ignora o maximized=True do app.
_SCRIPT = r"""
param([int]$AppPid, [string]$Source, [string]$Target, [string]$Exe, [string]$Version, [string]$Result)
$ErrorActionPreference = 'Stop'
$backup = "$Target.old"
$log = Join-Path (Split-Path $Result) 'apply_update.log'
function Write-Log($m) { Add-Content -Path $log -Value "$(Get-Date -Format s) $m" }
function Write-Result($ok, $msg) {
    @{ ok = $ok; version = $Version; message = $msg } | ConvertTo-Json | Set-Content -Path $Result -Encoding UTF8
}
function Retry([scriptblock]$Action) {
    for ($i = 1; $i -le 40; $i++) {
        try { & $Action; return } catch { if ($i -eq 40) { throw }; Start-Sleep -Milliseconds 500 }
    }
}

$launched = $false
Write-Log "script iniciado (versao $Version)"
try {
    Write-Log "aguardando o processo $AppPid fechar"
    try { Wait-Process -Id $AppPid -Timeout 60 -ErrorAction Stop } catch { }
    if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Recurse -Force }

    Write-Log "movendo $Target para $backup"
    Retry { Rename-Item -LiteralPath $Target -NewName (Split-Path $backup -Leaf) }
    try {
        Write-Log "copiando $Source para $Target"
        Copy-Item -LiteralPath $Source -Destination $Target -Recurse -Force
        if (-not (Test-Path -LiteralPath (Join-Path $Target $Exe))) { throw "Vydra.exe ausente depois da copia" }
    } catch {
        Write-Log "falhou ($_), restaurando backup"
        if (Test-Path -LiteralPath $Target) { Remove-Item -LiteralPath $Target -Recurse -Force }
        Retry { Rename-Item -LiteralPath $backup -NewName (Split-Path $Target -Leaf) }
        throw
    }
    Write-Result $true ''
    Write-Log "abrindo a versao nova"
    Start-Process -FilePath (Join-Path $Target $Exe) -WorkingDirectory $Target -WindowStyle Maximized
    $launched = $true
} catch {
    Write-Log "erro: $_"
    Write-Result $false "$_"
    $exePath = Join-Path $Target $Exe
    if (-not $launched -and (Test-Path -LiteralPath $exePath)) { Start-Process -FilePath $exePath -WorkingDirectory $Target -WindowStyle Maximized }
    exit 1
}

# Limpeza: a atualizacao ja deu certo, entao falhas aqui nao contam como erro.
# O que sobrar o proprio app apaga na proxima abertura (selfupdate.cleanup_leftovers).
try { Retry { Remove-Item -LiteralPath $backup -Recurse -Force } } catch { Write-Log "backup nao apagado agora: $_" }
Remove-Item -LiteralPath (Split-Path $Source) -Recurse -Force -ErrorAction SilentlyContinue
Write-Log "concluido"
"""


def install(version: str):
    """Dispara o script de troca. Depois desta chamada o app precisa fechar."""
    blocker = install_blocker()
    if blocker:
        raise RuntimeError(blocker)
    source = STAGING_DIR / "Vydra"
    if not (source / "Vydra.exe").is_file():
        raise RuntimeError("A nova versão não foi baixada. Tente de novo.")
    RESULT_FILE.unlink(missing_ok=True)
    SCRIPT_LOG.unlink(missing_ok=True)
    SCRIPT_FILE.write_text(_SCRIPT, encoding="utf-8-sig")
    exe = Path(sys.executable)
    args = [
        "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-WindowStyle", "Hidden", "-File", str(SCRIPT_FILE),
        "-AppPid", str(os.getpid()), "-Source", str(source), "-Target", str(exe.parent),
        "-Exe", exe.name, "-Version", version, "-Result", str(RESULT_FILE),
    ]
    log.info("iniciando a troca para a versão %s", version)
    flags = CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    try:
        proc = subprocess.Popen(args, cwd=str(UPDATE_DIR), creationflags=flags | CREATE_BREAKAWAY_FROM_JOB,  # noqa: S603
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:  # o job do Windows não permite sair dele: inicia normalmente
        proc = subprocess.Popen(args, cwd=str(UPDATE_DIR), creationflags=flags,  # noqa: S603
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # Só deixa o app fechar quando o script confirmou que começou (primeira linha do log).
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if SCRIPT_LOG.exists():
            return
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    proc.kill()
    raise RuntimeError("O instalador da atualização não conseguiu iniciar. O Vydra continua na versão atual.")


def cleanup_leftovers():
    """Apaga sobras de atualizações anteriores (backup da versão antiga e pasta temporária).

    Roda em segundo plano na abertura: se o script não conseguiu apagar o backup na hora
    (antivírus segurando um arquivo, por exemplo), ele sai daqui na próxima vez.
    """
    def work():
        if not paths.FROZEN:
            return
        shutil.rmtree(STAGING_DIR, ignore_errors=True)
        old = paths.EXE_DIR.with_name(paths.EXE_DIR.name + ".old")
        if old.is_dir():
            shutil.rmtree(old, ignore_errors=True)
            log.info("backup de versão anterior removido: %s", old)
    threading.Thread(target=work, name="update-cleanup", daemon=True).start()


def pop_result() -> dict | None:
    """Resultado da última atualização (lido uma vez, na abertura seguinte) + limpeza de sobras."""
    cleanup_leftovers()
    try:
        data = json.loads(RESULT_FILE.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None
    RESULT_FILE.unlink(missing_ok=True)
    return data
