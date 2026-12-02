$ErrorActionPreference = "Stop"

$PyVersion = "3.11.9"
$PyZipUrl  = "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-embed-amd64.zip"
$GetPipUrl = "https://bootstrap.pypa.io/get-pip.py"

$RootDir   = Get-Location
$DistDir   = Join-Path $RootDir "build_dist"
$PyDir     = Join-Path $DistDir "python"
$PyZip     = Join-Path $DistDir "python-embed.zip"
$GetPip    = Join-Path $DistDir "get-pip.py"

Write-Host "1/6 Limpando pasta build_dist..." -ForegroundColor Cyan
if (Test-Path $DistDir) { Remove-Item -Recurse -Force $DistDir }
New-Item -ItemType Directory -Path $PyDir | Out-Null

Write-Host "2/6 Baixando Python $PyVersion Embarcado (64-bit)..." -ForegroundColor Cyan
Invoke-WebRequest -Uri $PyZipUrl -OutFile $PyZip
Expand-Archive -Path $PyZip -DestinationPath $PyDir -Force
Remove-Item $PyZip

Write-Host "3/6 Configurando python311._pth..." -ForegroundColor Cyan
$PthFile = Join-Path $PyDir "python311._pth"
@"
python311.zip
.
..
Lib\site-packages
import site
"@ | Set-Content -Path $PthFile -Encoding ASCII

Write-Host "4/6 Instalando pip no Python embarcado..." -ForegroundColor Cyan
Invoke-WebRequest -Uri $GetPipUrl -OutFile $GetPip
& (Join-Path $PyDir "python.exe") $GetPip --no-warn-script-location
Remove-Item $GetPip

Write-Host "5/6 Instalando dependencias do requirements.txt..." -ForegroundColor Cyan
& (Join-Path $PyDir "python.exe") -m pip install --no-warn-script-location -r (Join-Path $RootDir "requirements.txt")

Write-Host "6/6 Copiando arquivos do Central de Midia..." -ForegroundColor Cyan
Copy-Item (Join-Path $RootDir "app.py") $DistDir
Copy-Item (Join-Path $RootDir "LICENSE") $DistDir -ErrorAction SilentlyContinue
Copy-Item (Join-Path $RootDir "README.md") $DistDir -ErrorAction SilentlyContinue

foreach ($folder in @("backend", "templates", "static", "docs")) {
    $src = Join-Path $RootDir $folder
    if (Test-Path $src) {
        Copy-Item -Recurse -Force $src (Join-Path $DistDir $folder)
    }
}

# Remove __pycache__ da pasta final
Get-ChildItem -Path $DistDir -Include "__pycache__" -Recurse -Directory | Remove-Item -Recurse -Force

# Copia bin\ffmpeg.exe (e ffprobe.exe se existir)
$BinDest = Join-Path $DistDir "bin"
New-Item -ItemType Directory -Path $BinDest | Out-Null
$BinSrc = Join-Path $RootDir "bin"
if (Test-Path $BinSrc) {
    Get-ChildItem -Path $BinSrc -Filter "*.exe" | Copy-Item -Destination $BinDest
}

if (-not (Test-Path (Join-Path $BinDest "ffmpeg.exe"))) {
    Write-Warning "AVISO: bin\ffmpeg.exe nao encontrado! Coloque o ffmpeg.exe em bin\ antes de gerar o instalador."
}

Write-Host "`nPacote pronto em: $DistDir" -ForegroundColor Green
Write-Host "Teste agora rodando: .\build_dist\python\pythonw.exe .\build_dist\app.py" -ForegroundColor Yellow