#!/bin/bash
# Ferramentas do banner-html5 no Mac. Fica tudo em ~/.banner-html5, sem senha de administrador.
#   bash instalar.sh              só confere
#   bash instalar.sh --instalar   instala tudo o que faltar (só depois do sim do editor)
# Usa o Python (3.9+) e o Node (18+) da máquina, se existirem; senão baixa os oficiais e confere o SHA-256.
set -euo pipefail
D="${BANNER_HTML5_HOME:-$HOME/.banner-html5}"
PY="$D/venv/bin/python"
[ "$(uname -s)" = Darwin ] || { echo "ERRO: este instalador é para Mac (no Windows use instalar.ps1)"; exit 1; }
case "$(uname -m)" in arm64) UVA=aarch64; NA=arm64;; *) UVA=x86_64; NA=x64;; esac

node_ok() { command -v node >/dev/null && command -v npm >/dev/null && [ "$(node -p 'process.versions.node.split(".")[0]')" -ge 18 ]; }
if [ -n "${BANNER_HTML5_ISOLADO:-}" ] || ! node_ok; then export PATH="$D/node/bin:$PATH"; fi  # ISOLADO: ignora os da máquina (teste)
tem_node() { if [ -n "${BANNER_HTML5_ISOLADO:-}" ]; then [ -x "$D/node/bin/npm" ]; else node_ok; fi; }
tem_python() { [ -x "$PY" ] && "$PY" -c '' 2>/dev/null; }
tem_pillow() { tem_python && "$PY" -c 'import PIL' 2>/dev/null; }
tem_svgo() { tem_node && "$D/node_modules/.bin/svgo" --version >/dev/null 2>&1; }

python_da_maquina() {
  [ -z "${BANNER_HTML5_ISOLADO:-}" ] || return 1
  local p; p="$(command -v python3)" || return 1
  # sem as ferramentas da Apple, /usr/bin/python3 só abre uma janela de instalação
  if [ "$p" = /usr/bin/python3 ] && ! xcode-select -p >/dev/null 2>&1; then return 1; fi
  "$p" -c 'import sys, venv; sys.exit(sys.version_info < (3, 9))' 2>/dev/null && echo "$p"
}
baixar() { curl -fsSL --retry 2 -o "$2" "$1"; }
conferir_sha() { [ "$(shasum -a 256 "$1" | cut -d' ' -f1)" = "$2" ] || { echo "ERRO: download corrompido: $(basename "$1")"; exit 1; }; }

instalar_python() {
  local p
  if p="$(python_da_maquina)"; then "$p" -m venv --clear "$D/venv"; return; fi
  local a="uv-$UVA-apple-darwin" u=https://github.com/astral-sh/uv/releases/latest/download
  baixar "$u/$a.tar.gz" "$TMP/uv.tar.gz"; baixar "$u/$a.tar.gz.sha256" "$TMP/uv.sha"
  conferir_sha "$TMP/uv.tar.gz" "$(cut -d' ' -f1 "$TMP/uv.sha")"
  tar -xzf "$TMP/uv.tar.gz" -C "$TMP"
  export UV_PYTHON_INSTALL_DIR="$D/python" UV_CACHE_DIR="$TMP/cache" UV_PYTHON_INSTALL_BIN=0
  "$TMP/$a/uv" -q python install 3.13
  "$TMP/$a/uv" -q venv --clear --seed --managed-python --python 3.13 "$D/venv"
}
instalar_node() {
  local v a; baixar https://nodejs.org/dist/index.tab "$TMP/index.tab"
  v="$(awk -F'\t' 'NR>1 && $10!="-" && !a {print $1; a=1}' "$TMP/index.tab")"; a="node-$v-darwin-$NA"
  baixar "https://nodejs.org/dist/$v/$a.tar.gz" "$TMP/node.tar.gz"; baixar "https://nodejs.org/dist/$v/SHASUMS256.txt" "$TMP/node.sha"
  conferir_sha "$TMP/node.tar.gz" "$(awk -v f="$a.tar.gz" '$2==f {print $1}' "$TMP/node.sha")"
  tar -xzf "$TMP/node.tar.gz" -C "$TMP"; rm -rf "$D/node"; mv "$TMP/$a" "$D/node"
}

if [ "${1:-}" = --instalar ]; then
  mkdir -p "$D"; TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  tem_python || { echo "instalando Python..."; instalar_python; }
  tem_pillow || { echo "instalando Pillow..."; "$PY" -m pip install -q --disable-pip-version-check pillow; }
  tem_node || { echo "instalando Node.js..."; instalar_node; }
  tem_svgo || { echo "instalando svgo..."; npm install --prefix "$D" --silent --no-fund --no-audit --no-update-notifier svgo; }
elif [ -n "${1:-}" ]; then echo "use: instalar.sh  ou  instalar.sh --instalar"; exit 1; fi

falta=0
linha() { if "$1"; then echo "OK    $2"; else echo "FALTA $2"; falta=1; fi; }
linha tem_python "Python: roda o script que monta e valida os banners"
linha tem_pillow "Pillow: comprime PNG/JPG e gera o backup"
linha tem_node "Node.js: faz o svgo funcionar"
linha tem_svgo "svgo: comprime SVG"
if [ $falta = 0 ]; then echo "ferramentas: completo"; else echo "ferramentas: INCOMPLETO"; exit 1; fi
