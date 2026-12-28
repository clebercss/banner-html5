# banner-html5

Criador de animados HTML5 para campanhas: plugin do Claude Code que gera banners animados a partir de frames do Figma ou de prints, respeitando os limites de peso e de duração de cada formato.

O plugin instala:
- a skill `/banner-html5`, com template, timeline compartilhada, scripts e references;
- o subagente `banner-adaptador`, que roda em Sonnet com esforço baixo e adapta o master para os outros formatos.

## 1. Dependências
Para animar e comprimir, a skill precisa de **Python**, **Pillow**, **Node.js** e **svgo**. O Claude confere no início e, com a autorização do editor, instala tudo o que faltar em `~/.banner-html5`, sem senha de administrador (`scripts/instalar.sh` no Mac, `scripts/instalar.ps1` no Windows). O pngquant é opcional e reduz mais o peso dos PNG.

## 2. Instalar o plugin
```bash
claude plugin marketplace add clebercss/banner-html5
```
```bash
claude plugin install banner-html5@banners-html5
```
Para testar localmente, sem GitHub, use o caminho desta pasta no lugar de `clebercss/banner-html5`.

## 3. Figma
Instale e autorize o conector do Figma (`/mcp`). Sem ele, a skill monta o layout por prints, mas o backup precisa do frame exportado do Figma.

## O que o editor decide
- **Master:** qual formato é animado e aprovado primeiro, antes de desdobrar.
- **Backup:** qual frame do Figma vira o backup de cada formato, escolhido em imagens numeradas. Print não é aceito.

## Uso
```
/banner-html5 https://www.figma.com/design/<fileKey>/...?node-id=12-345
```

## Atualizar
Edite os arquivos, aumente o número de `version` em `plugins/banner-html5/.claude-plugin/plugin.json` e em `.claude-plugin/marketplace.json`, e faça o push. Quem já instalou atualiza com:
```bash
claude plugin marketplace update banners-html5
```

## Validação (H5 Validator / CM360)
Depois do `zip`, a skill roda `banner.py validar <campanha>`. Ele confere cada .zip de `_entrega/`, inclusive zips de lote, com as regras do Campaign Manager 360: index.html na raiz, clickTag declarado e usado, ad.size, tipos de arquivo aceitos, no máximo 100 arquivos e 10MB, nada de `%` no nome, sem localStorage/sessionStorage/indexedDB, arquivos referenciados presentes, URLs fixas e arquivos não usados. O veredito oficial continua sendo o https://h5validator.appspot.com/dcm.
