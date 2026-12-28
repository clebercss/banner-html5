---
name: banner-html5
description: Cria banners HTML5 animados (mídia display) a partir de frames do Figma ou prints, nos formatos 1248x250, 970x250, 970x150, 970x90, 320x480, 480x320, 320x50, 160x600, 120x600, 468x60, 120x60, 90x60, 728x90 e 300x250, respeitando limites de peso (KB) e duração. Use quando o usuário pedir banner animado, "animado" HTML5, peça display ou chamar /banner-html5.
argument-hint: "[link do Figma (com node-id) ou card]"
---

# Banner HTML5

Ferramenta: `$B` significa `"$HOME/.banner-html5/venv/bin/python" "<dir>/scripts/banner.py"` (no Windows, `"$HOME/.banner-html5/venv/Scripts/python.exe"`), em que `<dir>` é o diretório base desta skill (informado quando ela é carregada). Escreva o comando por extenso, com caminho absoluto e **entre aspas** (no Mac o caminho tem espaços, em `Application Support`), e faça o mesmo com o caminho da campanha. Rode pelo Bash. A saída já é resumida, então não releia os arquivos para conferir o que o script já reportou.

## Regras fixas
- **Quem decide é o editor.** O formato master e o frame de backup são sempre escolha dele. Mostre as opções sem marcar recomendação, espere a resposta e nunca escolha por conta própria, nem quando a escolha parecer óbvia.
- Peso e duração por formato: `references/formatos.md`. O script `check` é a fonte da verdade.
- Siga os frames enviados à risca: posições, tamanhos e proporções exatas em px.
- Todo elemento visual fica em `<formato>/assets/` como arquivo separado, **inclusive SVG**. Só vale inline/data URI se o formato continuar acima do peso depois do `otimizar`, e nesse caso avise o usuário.
- **Cada formato é independente**: a pasta `<WxH>/` tem os próprios `index.html`, `base.css`, `timeline.js`, `layout.css` e `assets/`. Nunca crie pasta compartilhada nem referencie arquivos fora da pasta do formato (o `check` acusa). Detalhes em `references/timeline.md`.
- Preview: o `index.html` na raiz da campanha (modelo em `templates/preview.html`) mostra **só os formatos já prontos**. Regere com `$B preview` sempre que um formato ficar pronto.

## 0. Preparação (obrigatório, antes de qualquer arquivo)
Sem as ferramentas abaixo não dá para animar nem comprimir os banners. **Quem instala todas é o Claude; o editor só autoriza.** Nunca peça que ele baixe, instale ou rode comando.

Instalador: `bash "<dir>/scripts/instalar.sh"` no Mac; `powershell -NoProfile -ExecutionPolicy Bypass -File "<dir>/scripts/instalar.ps1"` no Windows. Tudo fica em `~/.banner-html5`, sem senha de administrador.
1. No início da sessão, rode o instalador sem opção: ele **só confere**. Se responder `completo`, siga sem comentar.
2. Se faltar algo, explique antes de pedir permissão, listando só o que falta:
   > Para criar os banners, este computador precisa de algumas ferramentas gratuitas. Sem elas eu não consigo continuar.
   > - **Python**: roda o script que monta e valida os banners
   > - **Pillow**: comprime as imagens e gera o backup
   > - **Node.js**: faz o svgo funcionar
   > - **svgo**: comprime os SVGs
   >
   > Eu instalo tudo para você, numa pasta só do banner-html5, sem pedir senha. Você só precisa autorizar.
3. Peça a permissão com AskUserQuestion: "Posso instalar as ferramentas que faltam?" → "Pode instalar" / "Agora não".
4. Com o sim, rode o instalador com `--instalar` (Windows: `-Instalar`), com timeout de 10 minutos. Ele instala tudo o que falta de uma vez.
5. Com "Agora não", explique que o banner não pode ser feito sem as ferramentas e pare. Não siga com instalação parcial.
6. Se falhar, resolva você: leia o erro e tente de novo. Se a causa for bloqueio da rede ou da empresa, diga em uma frase o que o TI precisa liberar (github.com, nodejs.org, pypi.org, registry.npmjs.org). Nunca use `sudo` nem peça senha.
7. Só comece o banner quando a resposta for `ferramentas: completo`.

**Pasta de destino:**
Toda campanha precisa ser salva numa pasta local escolhida pelo usuário. Nunca salve numa pasta temporária ou de sessão.
- Se a ferramenta `request_directory` existir, chame-a **sem path** (ela abre o seletor de pastas) e depois `change_directory` com a pasta devolvida. Até o fim do turno, use o caminho absoluto.
- Se ela não existir, pergunte o caminho da pasta na mesma mensagem em que pedir o link.
- Se a sessão já estiver numa pasta escolhida pelo usuário para esta campanha, use essa pasta e não pergunte de novo.
- A campanha fica em `<pasta>/<nome-curto>/` (por exemplo `cabore`). No Windows, prefira caminhos curtos (limite de 260 caracteres).

## 1. Briefing
1. Se o link ou o card não veio no argumento, peça **só isso**, em uma linha, lembrando o usuário de enviar o link com `node-id` (ver `references/figma.md`).
2. **Formatos**: uma chamada AskUserQuestion com 4 perguntas multiSelect que, juntas, listam os 14 formatos **um a um** (nunca agrupados). Cada opção tem como label o formato e como descrição o peso e a duração. Avise na pergunta 1 que as quatro perguntas formam uma lista só, e que as que não tiverem formato desejado podem ficar em branco ou receber "Other: nenhum".
   - Formatos (1/4): `1248x250` (200KB · 15s), `970x250`, `970x150`, `970x90` (150KB · 30s)
   - Formatos (2/4): `320x480`, `480x320` (150KB · 30s), `320x50` (50KB · 30s), `300x250` (60KB · 30s)
   - Formatos (3/4): `728x90`, `468x60`, `160x600`, `120x600` (60KB · 30s)
   - Formatos (4/4): `120x60`, `90x60` (60KB · 30s)
   **Campo aberto:** todas as perguntas têm o campo "Other". Escreva no texto da pergunta 1: *"Prefere digitar? Use 'Other' em qualquer pergunta e escreva os formatos separados por vírgula (ex.: 300x250, 728x90, 320x50)."*
   Junte os formatos marcados com os digitados, normalize (`300 x 250`, `300X250` e `300×250` viram `300x250`) e tire os repetidos. Se algum formato digitado não estiver na tabela, avise e pergunte o peso e a duração dele antes de seguir; depois passe-o ao `novo` como `WxH:KB:segundos` (ex.: `300x600:150:30`). O script já normaliza texto livre e guarda os formatos novos em `formatos_extra.txt`.
   Essa chamada não depende do Figma: faça-a logo depois do passo 0, antes de ler a campanha.
3. **Formato master (o editor decide)**: o master é o único formato animado primeiro; os outros só são desdobrados depois que ele for aprovado. Se houver só um formato, ele já é o master. Com dois ou mais, pergunte com AskUserQuestion "Qual formato será o master?", listando os formatos pedidos na ordem em que vieram, sem "(Recomendado)". A pergunta aceita até 4 opções: se houver mais formatos, escreva a lista completa no texto da pergunta e avise que os demais podem ser digitados em "Other". Não siga sem a resposta.
4. Leia a campanha da forma mais barata (`references/figma.md`) e faça **uma única** chamada AskUserQuestion com 3 perguntas:
   - **Mood**: 3 opções deduzidas da campanha (presets em `references/timeline.md`).
   - **Animações por frame**: 2 ou 3 propostas concretas baseadas na campanha (ex.: "F1 texto entra-esq out 0.5s · F2 produto pop back · CTA pulso"), com a primeira marcada como (Recomendado).
   - **Observações**: "Nenhuma" / "Tenho observações" (o usuário escreve em Other).

## 2. Master
1. Use como master o formato que o editor escolheu no briefing. Se ele não escolheu, volte e pergunte.
2. `$B novo <campanha> <master>` cria só a pasta do master a partir do template.
3. Coloque os assets do master em `<master>/assets/`, usando os mesmos nomes de arquivo que valerão para todos os formatos. SVG vindo do Figma: rode `$B limpar <campanha> <master>`, que tira o fundo do frame embutido no export e informa left/top/width de cada camada para o `layout.css`.
4. Edite `<master>/index.html`: um `<img class="el">` por linha, com ids que descrevem o elemento (`f1-titulo`, `produto`, `cta`).
5. Edite `<master>/timeline.js` (só o bloco TIMELINE) e `<master>/layout.css`.
6. Rode `$B otimizar <campanha> <master>`, depois `$B check <campanha> <master>`. O `otimizar` só comprime se o formato passar do peso máximo: dentro do limite, os assets ficam originais. Acima, ele comprime do maior asset ao menor e para assim que cabe. Não comprima imagens por conta própria.
7. Rode `$B preview <campanha>` (o index mostra só o master) e peça a aprovação do editor. Não clone nem adapte nenhum outro formato antes do sim dele.

## 3. Adaptação dos outros formatos → subagente `banner-adaptador`
Antes de delegar, rode `$B clonar <campanha> <master> <formatos alvo>`: cada formato recebe a **própria cópia** de `index.html` (com o tamanho certo), `base.css` e `timeline.js` do master. A partir daí cada formato é independente; se um formato precisar de timeline ou elementos diferentes, edite os arquivos dele mesmo.

Delegue **uma única** chamada Agent (`subagent_type: banner-html5:banner-adaptador`) para todos os formatos restantes. Se forem mais de 7 formatos, divida em 2 chamadas paralelas. O subagente já roda em Sonnet com esforço baixo. O prompt deve ser curto e conter só:
- o comando `B` completo, com o caminho absoluto do banner.py;
- caminho da campanha e formato master;
- lista de formatos alvo, cada um com sua fonte de layout (fileKey + node-id do frame, ou caminho do print);
- de onde vêm os assets (pasta exportada pelo usuário ou "baixar via Figma");
- elementos que não existem em algum formato (ele marca `omitir:`).

Não repasse o briefing inteiro: o subagente não mexe na timeline. Confira apenas o resumo que ele devolver.

## 4. Backup (frame do Figma, o editor escolhe)
O backup é a imagem estática de cada formato e vem **sempre do frame exportado do Figma**. Nunca use print, captura de tela nem captura do animado.
**Nome dos arquivos (antes do backup e do zip):** pergunte ao usuário, em uma linha, o `cliente_nomedocard` (ex.: `globoplay_catalogo-novembro`) e a versão, se houver (ex.: `v2`). O formato e o mês/ano você mesmo insere. Padrão final: `cliente_nomedocard_formato_versao-MMAA` (sem versão: `cliente_nomedocard_formato-MMAA`), igual para o .zip e para o backup (.png ou .jpg). Passe no primeiro `$B backup` as opções `--nome <cliente_nomedocard> [--versao v2]` (o `zip` também aceita); o mês/ano é o atual (MMAA, ex.: `1126`) e pode ser forçado com `--data MMAA`. Acentos e espaços são limpos sozinhos, e o padrão fica gravado em `<campanha>/entrega.txt`, então zips seguintes da mesma campanha usam o mesmo nome sem repetir as opções (`--versao ""` remove a versão). Sem `--nome`, vale o nome antigo `<campanha>_<formato>.zip`.

1. Com `get_metadata`, ache todos os frames do Figma no tamanho de cada formato entregue.
2. Exporte cada um com `download_assets` (`defaultFormat: png`, `defaultScale: 1`) e baixe o `export` para `<campanha>/_figma/backup/<formato>/<n>_<nome-do-frame>.png`, com `n` na ordem do Figma.
3. Rode `$B opcoes <campanha>`: sai uma imagem por formato (`_figma/backup/opcoes_<formato>.png`) com os frames numerados.
4. **Mostre as imagens ao editor antes de perguntar**; nunca peça a escolha só pelo nome do frame. Use `SendUserFile` com `display: render`; se não existir, abra os arquivos na tela (`open` no Mac, `start` no Windows).
5. Pergunte o frame de cada formato com AskUserQuestion: uma pergunta por formato (até 4 por chamada), opções com o mesmo número e nome da imagem (`1 | F1 abertura`), sem "(Recomendado)". Com mais de 4 frames, avise que o número pode ser digitado em "Other". Pergunte mesmo que só exista um frame (opções: "Usar este frame" / "Vou indicar outro").
6. Rode `$B backup <campanha> <formato> <arquivo escolhido>`. Se o frame couber no peso do formato, o backup sai **sem compressão** (PNG idêntico ao Figma). Só acima do limite o script comprime, em JPG, com a maior qualidade que couber. Use `--jpg` apenas se o veículo não aceitar PNG.
7. Se um formato não tiver frame no Figma, ou a campanha tiver vindo de prints, peça ao editor o link do frame ou o PNG exportado do Figma. Sem isso, entregue o formato sem backup e avise.

## 5. Entrega
`$B check <campanha>` → `$B zip <campanha>` → `$B validar <campanha>` → `$B preview <campanha>`. O `validar` abre cada .zip de `_entrega/` (qualquer nome, inclusive zip de lote com vários criativos) e aplica as regras do H5 Validator do Campaign Manager 360. Corrija os erros (`x`) antes de entregar e repasse os avisos (`!`) ao usuário. O veredito oficial continua sendo o h5validator.appspot.com/dcm; só envie arquivos para lá com autorização do usuário. O `zip` avisa se algum formato está sem backup. Informe ao usuário a tabela do check, os zips e backups em `_entrega/` e o `index.html` de preview.
Se o usuário informar seções de mídia (ex.: GCOM, UAC, AFILIADOS), grave `secoes.txt` na campanha (`GCOM: 970x250, 970x150, 300x250`, uma seção por linha) antes do preview.

## Economia de tokens (siga sempre)
- Nunca leia `base.css` nem o motor do `timeline.js`, porque eles são fixos. Edite só o bloco TIMELINE.
- Mudou a timeline do master depois de clonar? Rode `$B clonar` de novo para os formatos que devem seguir o master (layout.css e assets/ nunca são sobrescritos).
- Não leia `_originais/`, `_entrega/` nem imagens que você mesmo não precise ver.
- No Figma, use `get_metadata` (barato) para obter posições. Use `get_screenshot` só nos frames do master. Use `get_design_context` só quando faltar algum dado.
- Use Edit pontual em vez de reescrever arquivos. Não mostre código no chat; mostre só o resumo do check.
- Ajustes depois da aprovação: altere só o `layout.css` do formato afetado e rode `check` apenas nele.
