# Ferramentas do banner-html5 no Windows. Fica tudo em %USERPROFILE%\.banner-html5, sem senha de administrador.
#   powershell -NoProfile -ExecutionPolicy Bypass -File instalar.ps1             so confere
#   powershell -NoProfile -ExecutionPolicy Bypass -File instalar.ps1 -Instalar   instala tudo o que faltar (so depois do sim do editor)
# Baixa Python (via uv) e Node.js oficiais quando faltam e confere o SHA-256.
param([switch]$Instalar)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$D = if ($env:BANNER_HTML5_HOME) { $env:BANNER_HTML5_HOME } else { Join-Path $env:USERPROFILE '.banner-html5' }
$PY = Join-Path $D 'venv\Scripts\python.exe'
$SVGO = Join-Path $D 'node_modules\.bin\svgo.cmd'
$arm = $env:PROCESSOR_ARCHITECTURE -eq 'ARM64'

function Roda($bloco) { $ErrorActionPreference = 'Continue'; try { & $bloco 2>$null | Out-Null; $LASTEXITCODE -eq 0 } catch { $false } }
function NodeOk { (Get-Command npm.cmd -ErrorAction SilentlyContinue) -and (Roda { node -e 'process.exit(parseInt(process.versions.node) >= 18 ? 0 : 1)' }) }
if (-not (NodeOk)) { $env:PATH = (Join-Path $D 'node') + ';' + $env:PATH }
function TemPython { (Test-Path $PY) -and (Roda { & $PY -c 'pass' }) }
function TemPillow { (TemPython) -and (Roda { & $PY -c 'import PIL' }) }
function TemSvgo { (NodeOk) -and (Test-Path $SVGO) -and (Roda { & $SVGO --version }) }
function Baixar($url, $dest) { Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $dest }
function ConferirSha($arq, $sha) { if ((Get-FileHash $arq -Algorithm SHA256).Hash -ne $sha) { throw "download corrompido: $arq" } }
function Ok($nome) { if ($LASTEXITCODE -ne 0) { throw "$nome falhou (codigo $LASTEXITCODE)" } }

function InstalarPython {
  $a = if ($arm) { 'uv-aarch64-pc-windows-msvc' } else { 'uv-x86_64-pc-windows-msvc' }
  $u = 'https://github.com/astral-sh/uv/releases/latest/download'
  Baixar "$u/$a.zip" "$TMP\uv.zip"; Baixar "$u/$a.zip.sha256" "$TMP\uv.sha"
  ConferirSha "$TMP\uv.zip" ((Get-Content "$TMP\uv.sha" -Raw).Trim() -split '\s+')[0]
  Expand-Archive "$TMP\uv.zip" "$TMP\uv"
  $uv = (Get-ChildItem "$TMP\uv" -Recurse -Filter uv.exe | Select-Object -First 1).FullName
  $env:UV_PYTHON_INSTALL_DIR = Join-Path $D 'python'; $env:UV_CACHE_DIR = "$TMP\cache"
  $env:UV_PYTHON_INSTALL_BIN = '0'; $env:UV_PYTHON_INSTALL_REGISTRY = '0'
  & $uv -q python install 3.13; Ok 'Python'
  & $uv -q venv --clear --seed --managed-python --python 3.13 (Join-Path $D 'venv'); Ok 'Python'
}
function InstalarNode {
  $v = (Invoke-RestMethod -UseBasicParsing 'https://nodejs.org/dist/index.json' | ForEach-Object { $_ } | Where-Object { $_.lts } | Select-Object -First 1).version
  $a = "node-$v-win-" + $(if ($arm) { 'arm64' } else { 'x64' })
  Baixar "https://nodejs.org/dist/$v/$a.zip" "$TMP\node.zip"; Baixar "https://nodejs.org/dist/$v/SHASUMS256.txt" "$TMP\node.sha"
  $sha = ((Get-Content "$TMP\node.sha" | Where-Object { $_ -like "*  $a.zip" }) -split '\s+')[0]
  ConferirSha "$TMP\node.zip" $sha
  Expand-Archive "$TMP\node.zip" "$TMP\node"
  $dest = Join-Path $D 'node'; if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
  Move-Item "$TMP\node\$a" $dest
}

if ($Instalar) {
  New-Item -ItemType Directory -Force $D | Out-Null
  $TMP = Join-Path $env:TEMP ('bh5' + [guid]::NewGuid().ToString('N').Substring(0, 8)); New-Item -ItemType Directory $TMP | Out-Null
  $ErrorActionPreference = 'Stop'
  try {
    if (-not (TemPython)) { 'instalando Python...'; InstalarPython }
    if (-not (TemPillow)) { 'instalando Pillow...'; & $PY -m pip install -q --disable-pip-version-check pillow; Ok 'Pillow' }
    if (-not (NodeOk)) { 'instalando Node.js...'; InstalarNode }
    if (-not (TemSvgo)) { 'instalando svgo...'; npm.cmd install --prefix $D --silent --no-fund --no-audit --no-update-notifier svgo; Ok 'svgo' }
  } catch { "ERRO: $_" } finally { Remove-Item $TMP -Recurse -Force -ErrorAction SilentlyContinue }
}
$falta = $false
foreach ($i in @(@((TemPython), 'Python: roda o script que monta e valida os banners'), @((TemPillow), 'Pillow: comprime PNG/JPG e gera o backup'),
                 @((NodeOk), 'Node.js: faz o svgo funcionar'), @((TemSvgo), 'svgo: comprime SVG'))) {
  if ($i[0]) { "OK    $($i[1])" } else { "FALTA $($i[1])"; $falta = $true }
}
if ($falta) { 'ferramentas: INCOMPLETO'; exit 1 } else { 'ferramentas: completo' }
