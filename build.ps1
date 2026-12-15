# Gera o executável portátil do Vydra.
# Uso:  .\build.ps1
# Saída: dist\Vydra\Vydra.exe  e  dist\Vydra-portable.zip
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

Write-Host '==> Instalando dependências' -ForegroundColor Cyan
python -m pip install -q -r requirements.txt

if (-not (Test-Path 'assets\icon.ico')) {
    Write-Host '==> Gerando ícone' -ForegroundColor Cyan
    python tools\make_icon.py
}

Write-Host '==> Empacotando com PyInstaller' -ForegroundColor Cyan
python -m PyInstaller --noconfirm --clean --windowed `
    --name 'Vydra' `
    --icon 'assets\icon.ico' `
    --add-data 'web;web' `
    --add-data 'assets;assets' `
    --collect-all yt_dlp `
    --collect-all yt_dlp_ejs `
    --collect-all curl_cffi `
    --collect-submodules webview `
    main.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller falhou' }

# Binários externos: ffmpeg/ffprobe (juntar e converter) e deno (desafios JS do YouTube).
$bin = 'dist\Vydra\bin'
New-Item -ItemType Directory -Force $bin | Out-Null
foreach ($tool in 'ffmpeg', 'ffprobe', 'deno') {
    $cmd = Get-Command $tool -ErrorAction SilentlyContinue
    if ($cmd) {
        Copy-Item $cmd.Source $bin -Force
        Write-Host "    + $tool <- $($cmd.Source)"
    } else {
        Write-Warning "$tool não encontrado no PATH: instale com 'winget install $(@{ffmpeg='yt-dlp.FFmpeg';ffprobe='yt-dlp.FFmpeg';deno='DenoLand.Deno'}[$tool])'"
    }
}

Write-Host '==> Compactando versão portátil' -ForegroundColor Cyan
$zip = 'dist\Vydra-portable.zip'
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path 'dist\Vydra' -DestinationPath $zip -CompressionLevel Optimal

Write-Host "`nPronto: dist\Vydra\Vydra.exe" -ForegroundColor Green
Write-Host "        $zip" -ForegroundColor Green
