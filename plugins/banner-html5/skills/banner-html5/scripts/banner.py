#!/usr/bin/env python3
"""banner.py — utilitário da skill banner-html5. Saída curta de propósito (economia de tokens).

Cada formato é independente: tem o próprio index.html, base.css, timeline.js, layout.css e assets/.

  python banner.py novo     <campanha> <formatos...>            cria as pastas dos formatos a partir do template
  python banner.py clonar   <campanha> <master> [formatos...]   copia index.html/base.css/timeline.js do master
                                                               (nunca mexe em layout.css nem assets/)
  python banner.py limpar   <campanha> [formatos...]            tira dos SVGs do Figma o fundo da página e do frame que
                                                               vêm no export e informa left/top/width de cada camada
  python banner.py otimizar <campanha> [formatos...] [--q 85]   só se o formato passar do peso: comprime os assets
                                                               maiores até caber (originais em _originais/)
  python banner.py check    <campanha> [formatos...] [--raw]    valida peso, duração, clickTag e assets
  python banner.py zip      <campanha> [formatos...]            gera _entrega/<campanha>_<formato>.zip (só os OK)
                                                               e avisa quais formatos estão sem backup
            [--nome cliente_card] [--versao v2] [--data MMAA]  nomeia zip e backup com o mesmo nome (vale no zip e no backup):
                                                               cliente_card_<formato>[_versao]-MMAA (.zip / .jpg);
                                                               MMAA = mês e ano atuais se omitido; guardado em entrega.txt
  python banner.py opcoes   <campanha> [formatos...]            junta os frames de _figma/backup/<formato>/*.png numa imagem
                                                               numerada por formato, para o editor escolher o backup olhando
  python banner.py backup   <campanha> <formato> <imagem> [--jpg]gera o backup em _entrega/ a partir do
                                                               frame exportado do Figma que o editor escolheu
  python banner.py validar  <campanha> [formatos...]            valida os zips de _entrega/ (qualquer nome, lote incluso)
                                                               pelas regras do H5 Validator (CM360)
  python banner.py preview  <campanha>                          gera <campanha>/index.html só com os formatos prontos

Ferramentas (Pillow, svgo): instaladas por instalar.sh (Mac) ou instalar.ps1 (Windows) em ~/.banner-html5.
Grupos: todos, g200, g150, g50, g60. Sem formatos = todas as pastas WxH da campanha.
Formatos aceitam texto livre ("300 x 250, 728X90"), variações (480x320v1) e formatos novos
com limites: 300x600:150:30 (KB:segundos).
Preview: se existir <campanha>/secoes.txt ("GCOM: 970x250, 300x250" por linha), agrupa por seção.
Peso: 1 KB = 1000 bytes (conservador). Critério padrão: tamanho do .zip; --raw usa a soma dos arquivos.
"""
import datetime
import io
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
TEMPLATE = AQUI.parent / 'templates'
KB = 1000
# ferramentas instaladas pelo instalar.sh / instalar.ps1 (a máquina tem prioridade para o Node)
CASA = Path(os.environ.get('BANNER_HTML5_HOME') or Path.home() / '.banner-html5')
os.environ['PATH'] = os.pathsep.join([str(CASA / 'node_modules' / '.bin'), os.environ.get('PATH', ''),
                                      str(CASA / 'node' / 'bin'), str(CASA / 'node')])

# formato: (peso máximo em KB, duração máxima em s)
FORMATOS = {
    '1248x250': (200, 15),
    '970x250': (150, 30), '970x150': (150, 30), '970x90': (150, 30), '320x480': (150, 30), '480x320': (150, 30),
    '320x50': (50, 30),
    '160x600': (60, 30), '120x600': (60, 30), '468x60': (60, 30), '120x60': (60, 30),
    '90x60': (60, 30), '728x90': (60, 30), '300x250': (60, 30),
}
GRUPOS = {
    'g200': ['1248x250'],
    'g150': ['970x250', '970x150', '970x90', '320x480', '480x320'],
    'g50': ['320x50'],
    'g60': ['160x600', '120x600', '468x60', '120x60', '90x60', '728x90', '300x250'],
}
GRUPOS['todos'] = [f for g in GRUPOS.values() for f in g]
# ordem do index de preview
ORDEM = ['970x250', '970x150', '970x90', '320x50', '300x250', '1248x250', '480x320', '320x480',
         '728x90', '468x60', '120x60', '90x60', '160x600', '120x600']
CODIGO = {'index.html', 'base.css', 'layout.css', 'timeline.js'}
CDN_OK = ('s0.2mdn.net',)  # bibliotecas servidas pelo ad server (não contam peso)
RE_FMT = re.compile(r'^\d+x\d+(v\d+)?$')
EXTRA = 'formatos_extra.txt'  # formatos fora da tabela, por campanha: "WxH KB segundos"


def sair(msg):
    print('ERRO: ' + msg)
    sys.exit(1)


def base(fmt):
    """'480x320v2' -> '480x320'"""
    return re.match(r'\d+x\d+', fmt).group()


def wh(fmt):
    return base(fmt).split('x')


def limites(fmt):
    return FORMATOS[base(fmt)]


def carregar_extras(camp):
    for linha in (camp / EXTRA).read_text(encoding='utf-8').splitlines() if (camp / EXTRA).exists() else []:
        f, kb, s = linha.split()
        FORMATOS[f] = (int(kb), int(s))


def tokens(nomes):
    """Aceita formatos digitados livremente: '300 x 250, 728X90 320×50' -> ['300x250', '728x90', '320x50']."""
    txt = re.sub(r'(\d)\s*[xX×]\s*(\d)', r'\1x\2', ' '.join(nomes))
    return [t for t in re.split(r'[,;\s]+', txt) if t]


def pastas(camp):
    return sorted(p.name for p in camp.iterdir() if p.is_dir() and RE_FMT.match(p.name))


def formatos(camp, nomes, criar=False):
    if not nomes:
        return pastas(camp) or sair('nenhuma pasta de formato em ' + str(camp))
    lista = []
    for n in tokens(nomes):
        m = re.match(r'^(\d+x\d+):(\d+):(\d+)$', n)  # formato novo com limites: 300x600:150:30
        if m:
            n = m.group(1)
            FORMATOS[n] = (int(m.group(2)), int(m.group(3)))
            with open(camp / EXTRA, 'a', encoding='utf-8') as arq:
                arq.write(f'{n} {m.group(2)} {m.group(3)}\n')
        for f in GRUPOS.get(n, [n]):
            if not RE_FMT.match(f) or base(f) not in FORMATOS:
                sair(f'formato fora da tabela: {f} (informe os limites assim: {base(f) if RE_FMT.match(f) else f}:KB:segundos)')
            if not criar and not (camp / f).is_dir():
                sair(f'pasta inexistente: {f}')
            if f not in lista:
                lista.append(f)
    return lista


# ---------- novo / clonar ----------

def cmd_novo(camp, nomes):
    fmts = formatos(camp, nomes, criar=True)
    criados = []
    for f in fmts:
        pasta = camp / f
        (pasta / 'assets').mkdir(parents=True, exist_ok=True)
        w, h = wh(f)
        for arq in ('index.html', 'base.css', 'timeline.js', 'layout.css'):
            if not (pasta / arq).exists():
                txt = (TEMPLATE / 'formato' / arq).read_text(encoding='utf-8')
                (pasta / arq).write_text(txt.replace('{{W}}', w).replace('{{H}}', h), encoding='utf-8')
        criados.append(f)
    print('criado: ' + ', '.join(criados))


def omitidos(layout):
    m = re.search(r'omitir:([^\n*]*)', layout)
    return [i.lstrip('#') for i in re.split(r'[\s,]+', m.group(1)) if i] if m else []


def cmd_clonar(camp, master, nomes):
    if not (camp / master / 'index.html').exists():
        sair('master sem index.html: ' + master)
    mw, mh = wh(master)
    html_m = (camp / master / 'index.html').read_text(encoding='utf-8')
    alvos = [f for f in formatos(camp, nomes, criar=True) if f != master] if nomes else \
        [f for f in pastas(camp) if f != master]
    saida = []
    for f in alvos:
        pasta = camp / f
        (pasta / 'assets').mkdir(parents=True, exist_ok=True)
        w, h = wh(f)
        html = re.sub(rf'width={mw},height={mh}', f'width={w},height={h}', html_m)
        html = re.sub(rf'(<title>[^<]*?){mw}x{mh}', rf'\g<1>{w}x{h}', html)
        lay = pasta / 'layout.css'
        if not lay.exists():
            lay.write_text((TEMPLATE / 'formato' / 'layout.css').read_text(encoding='utf-8')
                           .replace('{{W}}', w).replace('{{H}}', h), encoding='utf-8')
        omit = omitidos(lay.read_text(encoding='utf-8'))
        for i in omit:
            html = re.sub(r'^[ \t]*<[^\n]*\bid="' + re.escape(i) + r'"[^\n]*\n', '', html, flags=re.M)
        (pasta / 'index.html').write_text(html, encoding='utf-8')
        for arq in ('base.css', 'timeline.js'):
            shutil.copy2(camp / master / arq, pasta / arq)
        saida.append(f + (f' (omitidos: {", ".join(omit)})' if omit else ''))
    print(f'clonado de {master}: ' + (', '.join(saida) or 'nenhum'))


# ---------- limpar ----------

def cmd_limpar(camp, nomes):
    """O export SVG de uma camada do Figma traz um retângulo da página e outro do frame. Só remove quando
    o segundo tem o tamanho exato do formato; o translate dele dá a posição da camada no frame."""
    for f in formatos(camp, nomes):
        w, h = wh(f)
        padrao = re.compile(
            r'(<svg\b[^>]*>\s*)<rect width="[\d.]+" height="[\d.]+" fill="[^"]*"/>\s*(<g\b[^>]*>\s*)'
            rf'<rect width="{w}" height="{h}"(?: transform="translate\((-?[\d.]+)[ ,]+(-?[\d.]+)\)")?[^>]*/>\s*')
        for a in sorted((camp / f / 'assets').glob('*.svg')):
            txt = a.read_text(encoding='utf-8')
            m = padrao.match(txt.lstrip())
            if not m:
                extra = ' (ATENÇÃO: há retângulo de fundo fora do padrão, confira)' if re.match(r'\s*<svg\b[^>]*>\s*<rect', txt) else ''
                print(f'{f}/{a.name}: sem fundo de frame para tirar{extra}')
                continue
            a.write_text(m.group(1) + m.group(2) + txt.lstrip()[m.end():], encoding='utf-8')
            x, y = (-float(v or 0) + 0.0 for v in m.group(3, 4))
            larg = re.search(r'\bwidth="([\d.]+)"', m.group(1))[1]
            print(f'{f}/{a.name}: fundo removido | left: {x:g}px; top: {y:g}px; width: {larg}px')


# ---------- otimizar ----------

def minify_svg(txt):
    txt = re.sub(r'<\?xml[^>]*\?>|<!--.*?-->|<metadata.*?</metadata>|<sodipodi:[^>]*?/>', '', txt, flags=re.S)
    txt = re.sub(r'\s(?:inkscape|sodipodi):[\w-]+="[^"]*"|\sxmlns:(?:inkscape|sodipodi)="[^"]*"', '', txt)
    txt = re.sub(r'>\s*\n\s*<', '><', txt)
    return txt.strip()


def otimizar_arquivo(src, dst, q, ferr, forte=False):
    """Comprime src em dst. forte=True é a segunda rodada: PNG em paleta de 256 cores e JPG com q menor."""
    ext = src.suffix.lower()
    tmp = dst.with_name(dst.name + '.tmp')
    try:
        if ext == '.png' and ferr['pngquant']:
            r = subprocess.run([ferr['pngquant'], '--quality=' + ('50-80' if forte else '70-95'), '--speed', '1',
                                '--strip', '--force', '--output', str(tmp), str(src)], capture_output=True)
            if r.returncode != 0:
                shutil.copy2(src, tmp)
            if ferr['oxipng']:
                subprocess.run([ferr['oxipng'], '-o', '4', '--strip', 'safe', '-q', str(tmp)], capture_output=True)
        elif ext == '.png' and ferr['pil'] and forte:
            im = ferr['pil'].open(src).convert('RGBA')
            im.quantize(256, method=2, dither=1).save(tmp, 'PNG', optimize=True)  # FASTOCTREE, Floyd-Steinberg
        elif ext == '.png' and ferr['pil']:
            ferr['pil'].open(src).save(tmp, 'PNG', optimize=True)
        elif ext in ('.jpg', '.jpeg') and ferr['pil']:
            ferr['pil'].open(src).convert('RGB').save(tmp, 'JPEG', quality=q - (15 if forte else 0),
                                                      optimize=True, progressive=True)
        elif ext == '.svg' and ferr['svgo']:
            subprocess.run([ferr['svgo'], '-i', str(src), '-o', str(tmp), '--multipass', '-q'], capture_output=True)
        elif ext == '.svg':
            tmp.write_text(minify_svg(src.read_text(encoding='utf-8')), encoding='utf-8')
        else:
            return
        if tmp.exists() and tmp.stat().st_size < dst.stat().st_size:
            shutil.copy2(tmp, dst)  # só troca se ficou menor que o atual
    finally:
        if tmp.exists():
            tmp.unlink()


def cmd_otimizar(camp, nomes, q):
    """Só comprime formato acima do peso: parte dos originais e comprime do maior asset ao menor,
    parando assim que o zip cabe no limite. Formato dentro do peso fica com os assets originais."""
    try:
        from PIL import Image as pil
    except ImportError:
        pil = None
    ferr = {'pngquant': shutil.which('pngquant'), 'oxipng': shutil.which('oxipng'),
            'svgo': shutil.which('svgo'), 'pil': pil}
    for f in formatos(camp, nomes):
        orig = camp / '_originais' / f
        assets = [a for a in (camp / f / 'assets').glob('*') if a.is_file()]
        for a in assets:
            bkp = orig / a.name
            if not bkp.exists() or bkp.stat().st_mtime < a.stat().st_mtime - 1:
                orig.mkdir(parents=True, exist_ok=True)
                shutil.copy2(a, bkp)  # asset novo ou trocado vira o original
            else:
                shutil.copy2(bkp, a)  # sempre recomeça do original (sem perda acumulada)
        lim = limites(f)[0] * KB
        antes = tamanhos(camp / f)[1]
        if antes <= lim:
            print(f'{f}: {antes / KB:.1f}/{lim / KB:.0f}KB dentro do peso, assets originais (sem compressão)')
            continue
        peso, mexidos = antes, []
        for forte in (False, True):
            for a in sorted(assets, key=lambda a: a.stat().st_size, reverse=True):
                if peso <= lim:
                    break
                tam = a.stat().st_size
                otimizar_arquivo(orig / a.name, a, q, ferr, forte)
                if a.stat().st_size < tam:
                    peso = tamanhos(camp / f)[1]
                    if a.name not in mexidos:
                        mexidos.append(a.name)
        st = 'OK' if peso <= lim else 'AINDA ACIMA'
        print(f'{f}: {antes / KB:.1f} -> {peso / KB:.1f}/{lim / KB:.0f}KB {st} | comprimidos: {", ".join(mexidos) or "nenhum"}')
    falta = [n for n, ok in (('Pillow', pil), ('svgo', ferr['svgo'])) if not ok]
    if falta:
        print(f'aviso: faltam {", ".join(falta)}: compressão incompleta, rode o instalador da skill')


# ---------- check ----------

def tamanhos(pasta):
    arqs = [p for p in pasta.rglob('*') if p.is_file()]
    raw = sum(p.stat().st_size for p in arqs)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in arqs:
            z.write(p, p.relative_to(pasta).as_posix())
    return raw, len(buf.getvalue())


def ler(p):
    return p.read_text(encoding='utf-8') if p.exists() else ''


def checar(camp, f, usar_raw):
    peso_max, dur_max = limites(f)
    pasta = camp / f
    erros, avisos = [], []
    html = ler(pasta / 'index.html')
    if not html:
        return False, f'ERRO {f}: sem index.html', []
    css = ler(pasta / 'base.css') + ler(pasta / 'layout.css')
    js = ler(pasta / 'timeline.js')
    w, h = wh(f)

    if not re.search(rf'name="ad\.size"\s+content="width={w},height={h}"', html):
        erros.append('meta ad.size ausente ou diferente do formato')
    if not re.search(r'clickTag\s*=', html):
        erros.append('clickTag não definido')
    if re.search(r'<svg[\s>]', html):
        avisos.append('SVG inline no HTML (regra: assets em assets/, só inline se estourar peso)')

    refs = re.findall(r'(?:src|href)="([^"]+)"', html) + re.findall(r'url\(\s*[\'"]?([^\'")]+)', css)
    usados = set()
    for r in refs:
        if r.startswith('data:'):
            avisos.append('data: URI embutido (regra: assets em assets/)')
        elif r.startswith(('http:', 'https:', '//')):
            if not any(c in r for c in CDN_OK):
                erros.append(f'requisição externa: {r}')
        elif not r.startswith(('javascript:', '#')):
            alvo = (pasta / r).resolve()
            usados.add(alvo)
            if not alvo.exists():
                erros.append(f'arquivo não encontrado: {r}')
            elif pasta.resolve() not in alvo.parents:
                erros.append(f'arquivo fora da pasta do formato: {r}')
    for a in (pasta / 'assets').glob('*'):
        if a.is_file() and a.resolve() not in usados:
            avisos.append(f'asset não usado (pesa à toa): {a.name}')
    for a in pasta.iterdir():
        if a.is_file() and a.name not in CODIGO:
            avisos.append(f'arquivo extra na raiz: {a.name}')
    if not pronto(pasta):
        avisos.append('layout.css com width 0px (posições não preenchidas?)')

    dur = re.search(r'duracao:\s*([\d.]+)', js)
    loops = re.search(r'loops:\s*(\d+)', js)
    tempo = '?'
    if not dur:
        erros.append('timeline.js sem "duracao"')
    else:
        d = float(dur.group(1))
        n = max(1, min(int(loops.group(1)) if loops else 1, int(dur_max // d) if d else 1))
        tempo = f'{d:g}s x{n}={d * n:g}s/{dur_max}s'
        if d > dur_max:
            erros.append(f'ciclo de {d:g}s passa do máximo de {dur_max}s')
        ids = set(re.findall(r'\bid="([^"]+)"', html))
        for passo in re.findall(r'\{[^{}]*\bt:[^{}]*\}', js):
            num = lambda k, pad: float((re.search(k + r':\s*([\d.]+)', passo) or [None, pad])[1])
            el = re.search(r"el:\s*'([^']+)'", passo)
            fim = num('t', 0) + num('dur', 0) * num('rep', 1)
            if fim > d + 0.01:
                erros.append(f'passo termina em {fim:g}s, depois da duracao ({d:g}s)')
            if el and el.group(1) not in ids and el.group(1) not in omitidos(ler(pasta / 'layout.css')):
                avisos.append(f'passo aponta para #{el.group(1)} inexistente')

    raw, zp = tamanhos(pasta)
    peso = raw if usar_raw else zp
    if peso > peso_max * KB:
        erros.append(f'peso {peso / KB:.1f}KB acima de {peso_max}KB')
    elif peso > peso_max * KB * 0.95:
        avisos.append('peso acima de 95% do limite')
    status = 'OK  ' if not erros else 'ERRO'
    linha = (f'{status} {f:<9} {peso / KB:6.1f}/{peso_max}KB {"raw" if usar_raw else "zip"} '
             f'(raw {raw / KB:.1f})  {tempo}')
    return not erros, linha, ['  x ' + e for e in erros] + ['  ! ' + a for a in dict.fromkeys(avisos)]


def cmd_check(camp, nomes, usar_raw):
    fmts = formatos(camp, nomes)
    ok_total = 0
    for f in fmts:
        ok, linha, det = checar(camp, f, usar_raw)
        ok_total += ok
        print(linha)
        for d in det:
            print(d)
    print(f'{ok_total}/{len(fmts)} OK')
    return ok_total == len(fmts)


# ---------- zip / preview ----------

def limpar_nome(t):
    """Nome de arquivo seguro para o CM360: sem acento, espaço vira hífen, só [A-Za-z0-9_-]."""
    t = unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode()
    t = re.sub(r'\s+', '-', t.strip())
    return re.sub(r'[^A-Za-z0-9_-]', '', t).strip('_-')


def nomes_entrega(camp, nome=None, versao=None, data=None):
    """Padrão de nome da entrega (cliente_card + versão + MMAA). Lido/gravado em <campanha>/entrega.txt."""
    arq = camp / 'entrega.txt'
    cfg = {}
    if arq.is_file():
        for linha in arq.read_text(encoding='utf-8').splitlines():
            if ':' in linha:
                k, v = linha.split(':', 1)
                cfg[k.strip()] = v.strip()
    for k, v in (('nome', nome), ('versao', versao), ('data', data)):
        if v is not None:
            cfg[k] = v
    if not cfg.get('nome'):
        return None
    cfg['nome'] = limpar_nome(cfg['nome'])
    cfg['versao'] = limpar_nome(cfg.get('versao', ''))
    if not cfg.get('data'):
        cfg['data'] = datetime.date.today().strftime('%m%y')
    if not re.fullmatch(r'\d{4}', cfg['data']):
        sair('--data deve ser MMAA (ex.: 1126)')
    arq.write_text(''.join(f'{k}: {cfg[k]}\n' for k in ('nome', 'versao', 'data')), encoding='utf-8')
    return cfg


def nome_arquivo(camp, f, cfg):
    if not cfg:
        return f'{camp.name}_{f}', f'{camp.name}_{f}_backup'
    base = f"{cfg['nome']}_{f}" + (f"_{cfg['versao']}" if cfg['versao'] else '') + f"-{cfg['data']}"
    return base, base


def cmd_zip(camp, nomes, nome=None, versao=None, data=None):
    dest = camp / '_entrega'
    dest.mkdir(exist_ok=True)
    cfg = nomes_entrega(camp, nome, versao, data)
    for f in formatos(camp, nomes):
        ok, _, _ = checar(camp, f, False)
        if not ok:
            print(f'{f}: pulado (rode check)')
            continue
        base, bk = nome_arquivo(camp, f, cfg)
        z = dest / f'{base}.zip'
        with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for p in sorted((camp / f).rglob('*')):
                if p.is_file():
                    zf.write(p, p.relative_to(camp / f).as_posix())
        print(f'{f}: {z.name} {z.stat().st_size / KB:.1f}KB | {situacao_backup(dest, bk)}')


def situacao_backup(dest, nome):
    arq = next((a for a in (dest / f'{nome}.jpg', dest / f'{nome}.png') if a.exists()), None)
    return f'{arq.name} {arq.stat().st_size / KB:.1f}KB' if arq else 'SEM BACKUP (o editor escolhe o frame no Figma)'


def fonte_rotulo(ImageFont, tam):
    """Arial do sistema (tem acentos); a fonte embutida do Pillow não tem."""
    for f in ('arial.ttf', '/System/Library/Fonts/Supplemental/Arial.ttf', '/System/Library/Fonts/Helvetica.ttc', 'DejaVuSans.ttf'):
        try:
            return ImageFont.truetype(f, tam)
        except OSError:
            pass
    return ImageFont.load_default(tam)


def cmd_opcoes(camp, nomes):
    """Uma imagem por formato com os frames candidatos, numerados e em tamanho real."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        sair('Pillow não instalado (rode o instalador da skill)')
    raiz = camp / '_figma' / 'backup'
    m, rot = 24, 34  # margem e altura do rótulo
    fonte = fonte_rotulo(ImageFont, 18)
    for f in formatos(camp, nomes):
        arqs = sorted((raiz / f).glob('*.png'), key=lambda p: [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', p.name)])
        if not arqs:
            print(f'{f}: nenhum frame em {raiz / f}')
            continue
        w, h = map(int, wh(f))
        cel = max(w, 220)
        cols = min(len(arqs), max(1, 1300 // (cel + m)))
        lins = -(-len(arqs) // cols)
        folha = Image.new('RGB', (m + cols * (cel + m), m + lins * (rot + h + m)), '#e9e9e9')
        d = ImageDraw.Draw(folha)
        for i, p in enumerate(arqs):
            x, y = m + (i % cols) * (cel + m), m + (i // cols) * (rot + h + m)
            nome = unicodedata.normalize('NFC', re.sub(r'^\d+[_-]', '', p.stem))  # o Mac separa os acentos
            txt = f'{i + 1} | {nome}'
            while d.textlength(txt, fonte) > cel and len(txt) > 4:
                txt = txt[:-1]
            d.text((x, y), txt, fill='#111111', font=fonte)
            im = Image.open(p).convert('RGBA')
            im.thumbnail((w, h), Image.LANCZOS)
            y += rot
            d.rectangle((x - 1, y - 1, x + im.width, y + im.height), fill='white', outline='#999999')
            folha.paste(im, (x, y), im)
        saida = raiz / f'opcoes_{f}.png'
        folha.save(saida, optimize=True)
        print(f'{f}: {saida} | ' + ' | '.join(f'{i + 1}={p.name}' for i, p in enumerate(arqs)))


def cmd_backup(camp, fmt, imagem, nome=None, versao=None, data=None, so_jpg=False):
    """Backup a partir do frame exportado do Figma. Se couber no peso, sai sem compressão (PNG igual ao Figma);
    só acima do limite vira JPG, com a maior qualidade que couber. so_jpg: para veículo que não aceita PNG."""
    f = formatos(camp, [fmt])[0]
    src = Path(imagem).expanduser()
    if not src.is_file():
        sair(f'imagem não encontrada: {src}')
    try:
        from PIL import Image, ImageFile
    except ImportError:
        sair('Pillow não instalado (rode o instalador da skill)')
    w, h = map(int, wh(f))
    im = Image.open(src)
    if im.width < w or im.width * h != im.height * w:
        sair(f'imagem {im.width}x{im.height} não corresponde ao formato {f}: exporte o frame do Figma em 1x ou maior, sem corte')
    rgba = im.convert('RGBA')
    intacta = im.format == 'PNG' and im.size == (w, h) and rgba.getextrema()[3][0] == 255
    im = Image.alpha_composite(Image.new('RGBA', rgba.size, 'white'), rgba).convert('RGB')
    if im.size != (w, h):
        im = im.resize((w, h), Image.LANCZOS)
    dest = camp / '_entrega'
    dest.mkdir(exist_ok=True)
    base_nome = nome_arquivo(camp, f, nomes_entrega(camp, nome, versao, data))[1]
    png, jpg = dest / f'{base_nome}.png', dest / f'{base_nome}.jpg'
    lim = limites(f)[0] * KB
    if not so_jpg:
        if intacta:
            shutil.copy2(src, png)
        else:
            im.save(png, optimize=True)
        if png.stat().st_size > lim:
            im.save(png, optimize=True)  # ainda sem perda
        tam = png.stat().st_size
        if tam <= lim:
            jpg.unlink(missing_ok=True)  # um backup só por formato
            print(f'{f}: {png.name} {tam / KB:.1f}/{lim / KB:.0f}KB sem compressão OK')
            return
    png.unlink(missing_ok=True)
    ImageFile.MAXBLOCK = max(ImageFile.MAXBLOCK, w * h * 6)  # imagem detalhada em q100 estoura o buffer padrão
    # cor em resolução total (4:4:4), senão texto e bordas de cores vivas borram; só cede se passar do peso
    for q, croma in [(q, 0) for q in range(100, 79, -2)] + [(q, 2) for q in range(80, 49, -5)]:
        im.save(jpg, quality=q, subsampling=croma, optimize=True, progressive=True)
        if jpg.stat().st_size <= lim:
            break
    tam = jpg.stat().st_size
    print(f'{f}: {jpg.name} {tam / KB:.1f}/{lim / KB:.0f}KB '
          + ('JPG pedido' if so_jpg else 'comprimido (sem compressão passava do limite)') + f', q{q}'
          + (', cor reduzida' if croma else '') + (' OK' if tam <= lim else ' ACIMA DO PESO'))


# ---------- validar (regras do H5 Validator / Campaign Manager 360, aplicadas ao .zip final) ----------
# Fonte: support.google.com/campaignmanager/answer/3145300
DCM_TIPOS = {'.html', '.htm', '.js', '.css', '.jpg', '.jpeg', '.gif', '.png', '.json', '.xml', '.svg',
             '.eot', '.otf', '.ttf', '.woff', '.woff2'}
DCM_MAX_ARQ, DCM_MAX_MB = 100, 10
DCM_STORAGE = re.compile(r'\b(localStorage|sessionStorage|indexedDB|openDatabase)\b')
TEXTO = ('.html', '.htm', '.css', '.js', '.json', '.xml', '.svg')


def validar_zip(z, tam, f):
    """z: caminho ou BytesIO do zip de um criativo; f: formato (WxH) ou None se o nome não indicar."""
    erros, avisos = [], []
    with zipfile.ZipFile(z) as zf:
        nomes = [n for n in zf.namelist() if not n.endswith('/')]
        txt = {n: zf.read(n).decode('utf-8', 'replace') for n in nomes if Path(n).suffix.lower() in TEXTO}
    if 'index.html' not in nomes:
        erros.append('index.html não está na raiz do zip')
    if len([n for n in nomes if Path(n).suffix.lower() in ('.html', '.htm')]) > 1:
        avisos.append('mais de um HTML no zip (o CM360 usa só o principal)')
    if len(nomes) > DCM_MAX_ARQ:
        erros.append(f'{len(nomes)} arquivos (máximo {DCM_MAX_ARQ})')
    if tam > DCM_MAX_MB * 1000 * KB:
        erros.append(f'zip acima de {DCM_MAX_MB}MB')
    for n in nomes:
        ext = Path(n).suffix.lower()
        if ext == '.zip':
            erros.append(f'zip dentro do zip: {n}')
        elif ext not in DCM_TIPOS:
            erros.append(f'tipo de arquivo não aceito: {n}')
        if '%' in n:
            erros.append(f'"%" no nome do arquivo: {n}')
        elif not re.fullmatch(r'[\w./-]+', n, re.A):
            avisos.append(f'nome com espaço, acento ou caractere especial: {n}')
        if 'backup' in n.lower() and ext in ('.jpg', '.jpeg', '.png', '.gif'):
            avisos.append(f'backup dentro do zip (no CM360 o backup vai à parte): {n}')

    html = txt.get('index.html', '')
    if not re.search(r'clickTag\s*=', html):
        erros.append('clickTag não declarado no index.html')
    elif not re.search(r'(window\.open|location(\.href)?\s*=|href=)[^;]*clickTag', html):
        erros.append('clickTag declarado mas não usado como destino do clique')
    decl = re.search(r'clickTag\s*=\s*["\']([^"\']*)', html)
    if decl and '#' in decl.group(1):
        avisos.append('URL do clickTag com "#" (precisa do padrão de string dividida do CM360)')
    meta = re.search(r'name="ad\.size"\s+content="width=(\d+),\s*height=(\d+)"', html)
    if not meta:
        avisos.append('meta ad.size ausente')
    elif f and list(meta.groups()) != wh(f):
        erros.append(f'ad.size {meta[1]}x{meta[2]} diferente do formato {f}')

    usados = set()
    for n, t in txt.items():
        api = DCM_STORAGE.search(t)
        if api:
            erros.append(f'API de armazenamento proibida ({api[1]}) em {n}')
        sem_click = re.sub(r'clickTag\s*=\s*["\'][^"\']*["\']', '', t)
        for u in sorted(set(re.findall(r'https?://[^\s"\'()<>]+', sem_click))):
            if 'w3.org/' in u or any(c in u for c in CDN_OK):
                continue  # namespace de SVG/XHTML e bibliotecas do ad server não são problema
            (erros if u.startswith('http:') else avisos).append(f'URL fixa em {n}: {u}')
        pai = Path(n).parent
        refs = re.findall(r'(?:src|href)\s*=\s*["\']([^"\']+)', t) + re.findall(r'url\(\s*[\'"]?([^\'")]+)', t)
        for r in refs:
            if r.startswith(('data:', 'javascript:', '#', 'http:', 'https:', '//')):
                continue
            alvo = re.sub(r'(^|/)\./', r'\1', (pai / r.split('?')[0].split('#')[0]).as_posix())
            usados.add(alvo)
            if alvo not in nomes:
                erros.append(f'arquivo referenciado não está no zip: {r} ({n})')
    for n in nomes:
        if n not in usados and n != 'index.html' and Path(n).suffix.lower() not in ('.html', '.htm', '.js', '.css'):
            avisos.append(f'arquivo não referenciado (o CM360 pede só o que o HTML usa): {n}')

    if f and base(f) in FORMATOS and tam > limites(f)[0] * KB:
        erros.append(f'peso {tam / KB:.1f}KB acima de {limites(f)[0]}KB do formato')
    return erros, list(dict.fromkeys(avisos)), len(nomes)


def cmd_validar(camp, nomes):
    """Valida todo .zip de _entrega/, com qualquer nome. O formato vem do WxH no nome do arquivo.
    Zip de lote (com outros .zip dentro, como aceita o CM360) tem cada criativo validado."""
    dest = camp / '_entrega'
    alvo = set(formatos(camp, nomes)) if nomes else None
    criativos = []
    for z in sorted(dest.glob('*.zip')) if dest.is_dir() else []:
        with zipfile.ZipFile(z) as zf:
            internos = [n for n in zf.namelist() if n.lower().endswith('.zip')]
            if internos and 'index.html' not in zf.namelist():
                criativos += [(f'{z.name} > {n}', io.BytesIO(zf.read(n)), zf.getinfo(n).file_size) for n in internos]
                continue
        criativos.append((z.name, z, z.stat().st_size))
    total = ok = 0
    for nome, z, tam in criativos:
        m = re.findall(r'(?<!\d)(\d+x\d+(?:v\d+)?)(?!\d)', nome.rsplit('>', 1)[-1])
        f = m[-1] if m else None
        if alvo is not None and f not in alvo:
            continue
        total += 1
        erros, avisos, n = validar_zip(z, tam, f)
        ok += not erros
        print(f'{"OK  " if not erros else "ERRO"} {nome}  {tam / KB:.1f}KB, {n} arquivos'
              + (f' | {len(avisos)} aviso(s)' if avisos else ''))
        for e in erros:
            print('  x ' + e)
        for a in avisos:
            print('  ! ' + a)
    if not total:
        sair('nenhum zip em _entrega/ (rode zip antes)')
    print(f'{ok}/{total} OK pelas regras do H5 Validator/CM360 (veredito oficial: h5validator.appspot.com/dcm)')
    return ok == total


def pronto(pasta):
    """Formato construído: tem index.html, layout preenchido e assets."""
    return ((pasta / 'index.html').exists() and any((pasta / 'assets').glob('*'))
            and not re.search(r':\s*0px;\s*}', ler(pasta / 'layout.css')))


def ordenar(fmts):
    chave = lambda f: (ORDEM.index(base(f)) if base(f) in ORDEM else len(ORDEM), f)
    return sorted(fmts, key=chave)


def cmd_preview(camp):
    prontos = [f for f in pastas(camp) if pronto(camp / f)]
    secoes = []
    if (camp / 'secoes.txt').exists():
        for linha in ler(camp / 'secoes.txt').splitlines():
            if ':' in linha:
                nome, fs = linha.split(':', 1)
                secoes.append((nome.strip(), [f for f in tokens([fs]) if f in prontos]))
    else:
        secoes.append((camp.name.upper(), ordenar(prontos)))
    modelo = ler(TEMPLATE / 'preview.html')
    secao_tpl = re.search(r'<!--SECAO-->(.*?)<!--/SECAO-->', modelo, re.S).group(1)
    fmt_tpl = re.search(r'<!--FORMATO-->(.*?)<!--/FORMATO-->', modelo, re.S).group(1)
    blocos = []
    for nome, fs in secoes:
        for i, f in enumerate(fs):
            w, h = wh(f)
            titulo = secao_tpl.replace('{{SECAO}}', nome) if i == 0 else ''
            blocos.append(fmt_tpl.replace('{{TITULO_SECAO}}', titulo)
                          .replace('{{F}}', f).replace('{{W}}', w).replace('{{H}}', h))
    html = re.sub(r'<!--SECAO-->.*?<!--/SECAO-->\s*', '', modelo, flags=re.S)
    html = re.sub(r'<!--FORMATO-->.*?<!--/FORMATO-->', lambda m: ''.join(blocos), html, flags=re.S)
    (camp / 'index.html').write_text(html.replace('{{CAMPANHA}}', camp.name.upper()), encoding='utf-8')
    total = sum(len(fs) for _, fs in secoes)
    print(f'preview: index.html com {total} formato(s) pronto(s): ' + ', '.join(dict.fromkeys(f for _, fs in secoes for f in fs)))


def main(argv):
    if len(argv) < 2 or argv[0] not in ('novo', 'clonar', 'limpar', 'otimizar', 'check', 'zip', 'opcoes', 'backup', 'validar', 'preview'):
        print(__doc__)
        sys.exit(1)
    cmd, camp, resto = argv[0], Path(argv[1]).expanduser().resolve(), argv[2:]
    usar_raw = '--raw' in resto
    opc = {}
    for k in ('--nome', '--versao', '--data'):
        if k in resto:
            i = resto.index(k)
            if i + 1 >= len(resto):
                sair(f'{k} precisa de um valor')
            opc[k[2:]] = resto[i + 1]
            del resto[i:i + 2]
    q = 85
    if '--q' in resto:
        i = resto.index('--q')
        q = int(resto[i + 1])
        del resto[i:i + 2]
    nomes = [r for r in resto if not r.startswith('--')]
    if camp.is_dir():
        carregar_extras(camp)
    if cmd == 'novo':
        camp.mkdir(parents=True, exist_ok=True)
        cmd_novo(camp, nomes)
    elif not camp.is_dir():
        sair('campanha inexistente: ' + str(camp))
    elif cmd == 'clonar':
        if not nomes:
            sair('informe o master: clonar <campanha> <master> [formatos...]')
        cmd_clonar(camp, tokens(nomes[:1])[0], nomes[1:])
    elif cmd == 'limpar':
        cmd_limpar(camp, nomes)
    elif cmd == 'otimizar':
        cmd_otimizar(camp, nomes, q)
    elif cmd == 'check':
        sys.exit(0 if cmd_check(camp, nomes, usar_raw) else 1)
    elif cmd == 'zip':
        cmd_zip(camp, nomes, **opc)
    elif cmd == 'opcoes':
        cmd_opcoes(camp, nomes)
    elif cmd == 'backup':
        if len(nomes) != 2:
            sair('use: backup <campanha> <formato> <imagem exportada do Figma>')
        cmd_backup(camp, nomes[0], nomes[1], so_jpg='--jpg' in resto, **opc)
    elif cmd == 'validar':
        sys.exit(0 if cmd_validar(camp, nomes) else 1)
    elif cmd == 'preview':
        cmd_preview(camp)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main(sys.argv[1:])
