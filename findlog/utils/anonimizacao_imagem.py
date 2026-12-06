"""
Anonimização de imagens com dados pessoais sensíveis (LGPD) — FindLog.

Localiza via OCR (RapidOCR, instalado só com pip) as sequências numéricas na
imagem — CPF, RG, CNH, cartão, CEP, telefone, nº de endereço, datas, MRZ de
passaporte — e aplica pixelização + desfoque sobre essas regiões.

Se o OCR estiver indisponível ou falhar, o comportamento padrão é "fail-safe":
a imagem inteira é borrada, para nunca persistir um documento legível por engano.

Dependência (requirements.txt):
    rapidocr-onnxruntime>=1.4,<2     (Python 3.8 a 3.12)

Configuração opcional (settings.py):
    FINDLOG_OCR_FALHA_BORRAR_TUDO = True
"""

import logging
import re
import threading
from dataclasses import dataclass

from PIL import Image, ImageFilter, ImageOps

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------------------
# Configuração
# ------------------------------------------------------------------------------

def _setting(nome, padrao):
    try:
        from django.conf import settings

        return getattr(settings, nome, padrao)
    except Exception:  # fora do Django (testes isolados)
        return padrao


OCR_LADO_MAXIMO = 2000      # px — reduz imagens grandes antes do OCR (velocidade)
OCR_LADO_MINIMO = 900       # px — amplia imagens pequenas (precisão)
SCORE_BOM = 0.75            # confiança média a partir da qual não testamos rotações
PADDING_RELATIVO = 0.30     # margem em torno de cada região, proporcional à espessura
TAMANHO_PIXEL = 12          # tamanho do "bloco" na pixelização

# Rótulos cujo valor seguinte deve ser ocultado mesmo que o OCR leia mal os dígitos
ROTULOS_SENSIVEIS = {
    "cpf", "rg", "cnh", "registro", "identidade", "nº", "n°", "no", "num",
    "numero", "número", "cep", "tel", "telefone", "cel", "celular",
    "matricula", "matrícula", "validade", "nascimento", "emissao", "emissão",
    "cvv", "cvc", "agencia", "agência", "conta",
}

# Sequência numérica, incluindo separadores internos:
# "123.456.789-00", "4532 1234 5678 9012", "15/03/1990", "60115-170"
RE_SEQUENCIA_NUMERICA = re.compile(r"\d(?:[\d.,/\-\s]*\d)?")
RE_MRZ = re.compile(r"[A-Z0-9<]*<{2,}[A-Z0-9<]*")
RE_TOKEN = re.compile(r"\S+")


# ------------------------------------------------------------------------------
# Motor de OCR (carregado uma única vez por processo)
# ------------------------------------------------------------------------------

_motor = None
_motor_lock = threading.Lock()


def _obter_motor():
    """
    Carrega o RapidOCR sob demanda. O carregamento dos modelos leva ~1 s,
    então é feito uma vez por processo (worker do gunicorn/runserver).
    """
    global _motor
    if _motor is None:
        with _motor_lock:
            if _motor is None:
                from rapidocr_onnxruntime import RapidOCR  # import tardio

                _motor = RapidOCR()
    return _motor


def _executar_ocr(img: Image.Image):
    """
    Roda o RapidOCR e devolve lista de (quadrilátero, texto, score), onde
    quadrilátero = [(x, y) sup-esq, sup-dir, inf-dir, inf-esq].
    """
    import numpy as np

    motor = _obter_motor()
    rgb = img.convert("RGB")
    bgr = np.asarray(rgb)[:, :, ::-1].copy()  # RapidOCR espera BGR (padrão OpenCV)
    resultado, _tempos = motor(bgr)
    linhas = []
    for item in resultado or []:
        quad, texto, score = item[0], item[1], item[2]
        pontos = [(float(p[0]), float(p[1])) for p in quad]
        linhas.append((pontos, str(texto or ""), float(score)))
    return linhas


# ------------------------------------------------------------------------------
# Geometria
# ------------------------------------------------------------------------------

@dataclass
class Caixa:
    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def espessura(self):
        """Altura da linha de texto (menor lado — vale também para texto vertical)."""
        return max(1, min(self.x1 - self.x0, self.y1 - self.y0))

    def expandir(self, margem, largura_max, altura_max):
        return Caixa(
            max(0, self.x0 - margem),
            max(0, self.y0 - margem),
            min(largura_max, self.x1 + margem),
            min(altura_max, self.y1 + margem),
        )


def _interpolar(p, q, t):
    return (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)


def _caixa_do_trecho(quad, inicio, fim, total):
    """
    O RapidOCR devolve uma caixa por LINHA. Para ocultar só os números,
    estimamos a posição do trecho [inicio, fim) pela proporção de caracteres,
    interpolando sobre as bordas superior e inferior do quadrilátero
    (funciona também para linhas inclinadas).
    """
    sup_esq, sup_dir, inf_dir, inf_esq = quad
    t0 = max(0.0, inicio / total)
    t1 = min(1.0, fim / total)
    pontos = [
        _interpolar(sup_esq, sup_dir, t0),
        _interpolar(sup_esq, sup_dir, t1),
        _interpolar(inf_esq, inf_dir, t0),
        _interpolar(inf_esq, inf_dir, t1),
    ]
    xs = [p[0] for p in pontos]
    ys = [p[1] for p in pontos]
    caixa = Caixa(int(min(xs)), int(min(ys)), int(max(xs)) + 1, int(max(ys)) + 1)

    # a largura de caractere varia (fonte proporcional); folga de ~1 caractere
    largura_linha = ((sup_dir[0] - sup_esq[0]) ** 2 + (sup_dir[1] - sup_esq[1]) ** 2) ** 0.5
    folga = int(largura_linha / max(total, 1))
    return Caixa(caixa.x0 - folga, caixa.y0, caixa.x1 + folga, caixa.y1)


# ------------------------------------------------------------------------------
# Quais trechos de uma linha são sensíveis
# ------------------------------------------------------------------------------

def _normalizar_rotulo(texto: str) -> str:
    return re.sub(r"[^\wº°]", "", texto.lower())


def _token_quase_numerico(texto: str) -> bool:
    """OCR troca dígitos por letras parecidas (O/0, I/1, S/5, B/8)."""
    if len(texto) < 4:
        return False
    trocados = texto.translate(str.maketrans("OoIlSB", "001158"))
    return sum(c.isdigit() for c in trocados) / len(texto) >= 0.6


def trechos_sensiveis(texto: str):
    """
    Devolve lista de (inicio, fim) — posições de caracteres em `texto`
    que devem ser ocultadas.
    """
    trechos = [m.span() for m in RE_SEQUENCIA_NUMERICA.finditer(texto)]
    trechos += [m.span() for m in RE_MRZ.finditer(texto) if m.end() > m.start()]

    tokens = list(RE_TOKEN.finditer(texto))
    for i, tok in enumerate(tokens):
        # "CPF:" seguido do valor; também "CPF:123..." colado
        rotulo, sep, resto = tok.group().partition(":")
        valor, ini_valor = (resto, tok.start() + len(rotulo) + 1) if sep else (tok.group(), tok.start())
        if _token_quase_numerico(valor):
            trechos.append((ini_valor, ini_valor + len(valor)))
        if _normalizar_rotulo(rotulo) in ROTULOS_SENSIVEIS:
            if resto:
                trechos.append((tok.start() + len(rotulo) + 1, tok.end()))
            elif i + 1 < len(tokens):
                trechos.append(tokens[i + 1].span())

    # une trechos sobrepostos ou separados só por espaço/pontuação
    trechos.sort()
    unidos = []
    for ini, fim in trechos:
        if unidos and not re.search(r"[^\W\d_]", texto[unidos[-1][1]:ini]):
            unidos[-1] = (unidos[-1][0], max(unidos[-1][1], fim))
        else:
            unidos.append((ini, fim))
    return unidos


# ------------------------------------------------------------------------------
# Detecção com tratamento de orientação
# ------------------------------------------------------------------------------

def _preparar_para_ocr(img: Image.Image):
    """Ajusta a escala para o OCR. Retorna (imagem, fator)."""
    lado = max(img.size)
    fator = 1.0
    if lado > OCR_LADO_MAXIMO:
        fator = OCR_LADO_MAXIMO / lado
    elif lado < OCR_LADO_MINIMO:
        fator = OCR_LADO_MINIMO / lado
    if fator != 1.0:
        novo = (max(1, int(img.width * fator)), max(1, int(img.height * fator)))
        img = img.resize(novo, Image.Resampling.LANCZOS)
    return img, fator


def _qualidade(linhas):
    """Quanto texto foi lido com confiança — usado para escolher a orientação."""
    return sum(score * len(texto) for _, texto, score in linhas)


def _desfazer_rotacao(ponto, angulo, w, h):
    """Converte ponto da imagem girada (sentido horário) para a original (w x h)."""
    x, y = ponto
    if angulo == 90:
        return (y, h - x)
    if angulo == 180:
        return (w - x, h - y)
    if angulo == 270:
        return (w - y, x)
    return (x, y)


def _ler_na_melhor_orientacao(img_ocr):
    """
    O RapidOCR já corrige texto de cabeça para baixo (classificador de ângulo),
    mas não texto de lado. Se a leitura em 0° for fraca, testa 90° e 270°
    e fica com a orientação que produziu mais texto confiável.
    """
    w, h = img_ocr.size
    melhor_linhas = _executar_ocr(img_ocr)
    melhor_angulo = 0

    media = (
        sum(s for _, _, s in melhor_linhas) / len(melhor_linhas) if melhor_linhas else 0
    )
    if media < SCORE_BOM or len(melhor_linhas) < 2:
        for angulo in (90, 270):
            linhas = _executar_ocr(img_ocr.rotate(-angulo, expand=True))
            if _qualidade(linhas) > _qualidade(melhor_linhas) * 1.2:
                melhor_linhas, melhor_angulo = linhas, angulo

    if melhor_angulo:
        melhor_linhas = [
            ([_desfazer_rotacao(p, melhor_angulo, w, h) for p in quad], texto, score)
            for quad, texto, score in melhor_linhas
        ]
        # cada canto é mapeado individualmente, então a ordem
        # [início da linha → fim da linha] se mantém
    return melhor_linhas


def detectar_regioes_numericas(img: Image.Image):
    """
    Retorna a lista de Caixa (no referencial de `img`) que contêm sequências
    numéricas ou dados sensíveis. Lança exceção se o OCR não estiver disponível.
    """
    img_ocr, fator = _preparar_para_ocr(img)
    linhas = _ler_na_melhor_orientacao(img_ocr)

    caixas = []
    for quad, texto, _score in linhas:
        texto_limpo = texto.strip()
        if not texto_limpo:
            continue
        deslocamento = texto.find(texto_limpo)
        for ini, fim in trechos_sensiveis(texto_limpo):
            c = _caixa_do_trecho(quad, ini + deslocamento, fim + deslocamento, len(texto))
            caixas.append(
                Caixa(
                    int(c.x0 / fator), int(c.y0 / fator),
                    int(c.x1 / fator) + 1, int(c.y1 / fator) + 1,
                )
            )
    return caixas


# ------------------------------------------------------------------------------
# Ofuscação
# ------------------------------------------------------------------------------

def _ofuscar_regiao(img: Image.Image, caixa: Caixa):
    """Pixeliza e depois desfoca a região (irreversível na prática)."""
    regiao = img.crop((caixa.x0, caixa.y0, caixa.x1, caixa.y1))
    rw, rh = regiao.size
    if rw < 2 or rh < 2:
        return
    bloco = max(TAMANHO_PIXEL, caixa.espessura * 2 // 3)
    pequena = regiao.resize(
        (max(1, rw // bloco), max(1, rh // bloco)), Image.Resampling.BILINEAR
    )
    pixelizada = pequena.resize((rw, rh), Image.Resampling.NEAREST)
    borrada = pixelizada.filter(
        ImageFilter.GaussianBlur(radius=max(6, caixa.espessura // 2))
    )
    img.paste(borrada, (caixa.x0, caixa.y0))


def borrar_imagem_inteira(img: Image.Image) -> Image.Image:
    raio = max(20, max(img.size) // 40)
    return img.filter(ImageFilter.GaussianBlur(radius=raio))


def anonimizar_numeros_imagem(img: Image.Image) -> Image.Image:
    """
    Recebe uma imagem já sem EXIF e devolve uma cópia com todas as
    sequências numéricas detectadas borradas.
    """
    resultado = img.copy()
    try:
        caixas = detectar_regioes_numericas(resultado)
    except Exception as exc:
        logger.exception(
            "Falha no OCR durante anonimização (%s: %s). Aplicando blur total "
            "(FINDLOG_OCR_FALHA_BORRAR_TUDO).", type(exc).__name__, exc,
        )
        if _setting("FINDLOG_OCR_FALHA_BORRAR_TUDO", True):
            return borrar_imagem_inteira(resultado)
        raise

    largura, altura = resultado.size
    for caixa in caixas:
        margem = max(4, int(caixa.espessura * PADDING_RELATIVO))
        _ofuscar_regiao(resultado, caixa.expandir(margem, largura, altura))

    logger.info("Anonimização LGPD: %d região(ões) ofuscada(s).", len(caixas))
    return resultado
