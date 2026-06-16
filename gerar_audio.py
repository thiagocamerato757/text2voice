"""
gerar_audio.py
==============
Converte um arquivo de TEXTO em um único arquivo MP3 usando o Piper
(motor de voz neural OPEN SOURCE, licenca MIT) com vozes em PORTUGUES DO BRASIL.

Roda 100% no seu computador, de graca, sem limite de caracteres e sem cota.

------------------------------------------------------------------------------
INSTALACAO (so precisa fazer UMA vez)
------------------------------------------------------------------------------
1) Tenha o Python 3.9+ instalado  ->  https://www.python.org/downloads/
   (No Windows, marque a caixa "Add Python to PATH" durante a instalacao.)

2) Instale os pacotes necessarios. Abra o Prompt de Comando / Terminal:

       pip install piper-tts lameenc num2words

------------------------------------------------------------------------------
COMO USAR
------------------------------------------------------------------------------
Coloque este script na MESMA pasta que o arquivo de texto e rode:

       python gerar_audio.py texto_para_audio.txt

Na primeira vez ele baixa a voz (uns 60 MB) automaticamente. Depois e instantaneo.
O resultado sai como  texto_para_audio.mp3  na mesma pasta.

Antes de gerar o audio, o script NORMALIZA o texto: transforma abreviacoes,
numeros, ordinais, valores, porcentagens e numeros romanos na forma FALADA,
para o Piper nao errar a pronuncia. O texto normalizado e salvo como
  <saida>_normalizado.txt  para voce conferir o que sera lido.

Opcoes (todas opcionais):
       --voz NOME          voz a usar (padrao: pt_BR-faber-medium)
       --velocidade N      1.0 = normal | menor que 1 = mais rapido | maior = mais devagar
       --saida ARQ.mp3     nome do arquivo de saida
       --bitrate N         qualidade do mp3 em kbps (padrao: 128)
       --pausa N           segundos de silencio entre frases (padrao: 0.4)
       --noise-scale N     variacao de ENTONACAO (padrao: 0.7; maior = mais expressivo)
       --noise-w N         variacao de RITMO (padrao: 0.85; maior = mais variado)
       --sem-normalizar    NAO normaliza o texto (usa exatamente como esta no .txt)

Exemplo:
       python gerar_audio.py texto_para_audio.txt --velocidade 1.1 --saida tcc.mp3

------------------------------------------------------------------------------
PALAVRAS FALADAS ERRADO?
------------------------------------------------------------------------------
Se alguma palavra/sigla soar errada, abra este arquivo e adicione no dicionario
SUBSTITUICOES (logo abaixo): a esquerda como ESTA no texto, a direita como deve
SOAR. Exemplo:  "homeoffice": "rom ofice"

------------------------------------------------------------------------------
OUTRAS VOZES pt-BR (troque com --voz)
------------------------------------------------------------------------------
   pt_BR-faber-medium   (padrao, voz masculina, boa qualidade)
   pt_BR-edresson-low   (mais leve/rapida, qualidade menor)
   pt_BR-cadu-medium
   pt_BR-jeff-medium
Lista completa: https://huggingface.co/rhasspy/piper-voices  (pasta pt/pt_BR)
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

# ----------------------------------------------------------------------------
# DICIONARIO DE CORRECOES MANUAIS
# ----------------------------------------------------------------------------
# Palavras ou siglas que o Piper fala errado. A chave e como o texto ESTA
# escrito; o valor e como deve SOAR. A troca respeita maiusculas/minusculas
# (so troca a palavra inteira). Adicione aqui o que voce ouvir errado.
SUBSTITUICOES = {
    # "CLT":        "cê ele tê",
    # "CNJ":        "cê ene jota",
    # "homeoffice": "rôm ófice",
}

MESES = ["", "janeiro", "fevereiro", "março", "abril", "maio", "junho",
         "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def _num2words():
    try:
        from num2words import num2words
    except ImportError:
        sys.exit("ERRO: falta o pacote num2words. Rode:\n\n"
                 "    pip install num2words\n")
    return num2words


def _cardinal(n: int) -> str:
    """123 -> 'cento e vinte e tres' (sem virgulas, pra nao criar pausas)."""
    return _num2words()(n, lang="pt_BR").replace(",", "")


def _num_str_extenso(s: str) -> str:
    """Converte uma string numerica pt-BR ('1.234' ou '21,3') por extenso."""
    s = s.strip()
    if "," in s:
        inteiro, dec = s.split(",", 1)
        valor = float(inteiro.replace(".", "") + "." + dec)
        return _num2words()(valor, lang="pt_BR").replace(",", "")
    return _cardinal(int(s.replace(".", "")))


def _para_feminino(palavra_ordinal: str) -> str:
    """'decimo terceiro' -> 'decima terceira'."""
    return " ".join(w[:-1] + "a" if w.endswith("o") else w
                    for w in palavra_ordinal.split())


def _roman_to_int(s: str) -> int:
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    total, anterior = 0, 0
    for ch in reversed(s):
        v = vals[ch]
        if v < anterior:
            total -= v
        else:
            total += v
            anterior = v
    return total


def normalizar_texto(texto: str) -> str:
    """Transforma o texto na forma FALADA, para o Piper pronunciar certo."""
    num2words = _num2words()

    # 1) Correcoes manuais do usuario (palavra inteira).
    for orig, novo in SUBSTITUICOES.items():
        texto = re.sub(rf"\b{re.escape(orig)}\b", novo, texto)

    # 2) Datas dd/mm/aaaa  ->  "dia de mes de ano".
    def _data(m):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        dia = "primeiro" if d == 1 else _cardinal(d)
        mes = MESES[mo] if 1 <= mo <= 12 else _cardinal(mo)
        return f"{dia} de {mes} de {_cardinal(y)}"

    texto = re.sub(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b", _data, texto)

    # 3) Valores em reais.
    def _moeda(m):
        valor = float(m.group(1).replace(".", "").replace(",", "."))
        return num2words(valor, lang="pt_BR", to="currency").replace(",", "")

    texto = re.sub(r"R\$\s*([\d.]+(?:,\d{1,2})?)", _moeda, texto)

    # 4) Porcentagens.
    texto = re.sub(r"([\d.]+(?:,\d+)?)\s*%",
                   lambda m: _num_str_extenso(m.group(1)) + " por cento", texto)

    # 5) Abreviacoes juridicas.
    texto = re.sub(r"\barts\.", "artigos", texto, flags=re.IGNORECASE)
    texto = re.sub(r"\bart\.", "artigo", texto, flags=re.IGNORECASE)
    texto = re.sub(r"\bn[º°.;](?=\s*\d)", "número ", texto)
    texto = texto.replace("§", "parágrafo ")

    # 6) Ordinais (1ª -> primeira, 13º -> decimo terceiro).
    def _ordinal(m):
        n, genero = int(m.group(1)), m.group(2)
        palavra = num2words(n, lang="pt_BR", to="ordinal").replace(",", "")
        return _para_feminino(palavra) if genero == "ª" else palavra

    texto = re.sub(r"(\d+)\s*([ºª°])", _ordinal, texto)

    # 7) Numeros romanos / incisos (II, XVIII, XXXIII...).
    texto = re.sub(r"\b[IVXLCDM]{2,}\b",
                   lambda m: _cardinal(_roman_to_int(m.group(0))), texto)

    # 8) Barra entre numeros restantes (Lei 9.029/95).
    texto = re.sub(r"(?<=\d)\s*/\s*(?=\d)", " barra ", texto)

    # 9) Numeros que sobraram (anos, quantidades...).
    texto = re.sub(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?",
                   lambda m: _num_str_extenso(m.group(0)), texto)

    # 10) Limpeza: "reais reais" -> "reais"; espacos duplicados.
    texto = re.sub(r"\b(reais|centavos)\s+reais\b", r"\1", texto)
    texto = re.sub(r"[ \t]{2,}", " ", texto)

    return texto


def main():
    ap = argparse.ArgumentParser(
        description="Texto -> MP3 com voz neural pt-BR (Piper, open source)."
    )
    ap.add_argument("texto", help="Arquivo .txt de entrada")
    ap.add_argument("--voz", default="pt_BR-faber-medium",
                    help="Nome da voz Piper (padrao: pt_BR-faber-medium)")
    ap.add_argument("--saida", default=None, help="Arquivo .mp3 de saida")
    ap.add_argument("--velocidade", type=float, default=1.0,
                    help="1.0 = normal; <1 mais rapido; >1 mais devagar")
    ap.add_argument("--bitrate", type=int, default=128, help="Bitrate do mp3 (kbps)")
    ap.add_argument("--pausa", type=float, default=0.4,
                    help="Segundos de silencio entre frases")
    ap.add_argument("--noise-scale", type=float, default=0.7,
                    help="Variacao de entonacao (maior = mais expressivo)")
    ap.add_argument("--noise-w", type=float, default=0.85,
                    help="Variacao de ritmo (maior = mais variado)")
    ap.add_argument("--sem-normalizar", action="store_true",
                    help="Nao normaliza o texto (usa exatamente como esta)")
    ap.add_argument("--pasta-vozes", default="vozes",
                    help="Pasta onde a voz fica guardada")
    args = ap.parse_args()

    # --- checa dependencias ---
    try:
        import lameenc  # noqa: F401
        import piper     # noqa: F401
    except ImportError:
        sys.exit("ERRO: faltam pacotes. Rode primeiro:\n\n"
                 "    pip install piper-tts lameenc num2words\n")

    txt_path = Path(args.texto)
    if not txt_path.exists():
        sys.exit(f"ERRO: arquivo nao encontrado: {txt_path}")

    saida = Path(args.saida) if args.saida else txt_path.with_suffix(".mp3")
    vozes_dir = Path(args.pasta_vozes)
    vozes_dir.mkdir(exist_ok=True)
    modelo = vozes_dir / f"{args.voz}.onnx"

    # --- 1) baixa a voz (so se ainda nao existir) ---
    if modelo.exists():
        print(f"[1/3] Voz ja disponivel: {modelo.name}")
    else:
        print(f"[1/3] Baixando a voz '{args.voz}' (so na primeira vez)...")
        r = subprocess.run([sys.executable, "-m", "piper.download_voices",
                            args.voz, "--download-dir", str(vozes_dir)])
        if r.returncode != 0 or not modelo.exists():
            sys.exit("ERRO ao baixar a voz. Confira o nome da voz (--voz) e a conexao.")

    # --- 2) normaliza o texto (corrige pronuncia) ---
    texto = txt_path.read_text(encoding="utf-8")
    if args.sem_normalizar:
        print("[2/3] Normalizacao desativada (--sem-normalizar).")
        entrada = txt_path
    else:
        print("[2/3] Normalizando o texto (abreviacoes, numeros, siglas...)...")
        texto = normalizar_texto(texto)
        entrada = saida.with_name(saida.stem + "_normalizado.txt")
        entrada.write_text(texto, encoding="utf-8")
        print(f"       Texto que sera lido salvo em: {entrada.name}")

    # --- 3) sintetiza a fala (frase a frase, com barra) e gera o MP3 ---
    from piper import PiperVoice
    from piper.config import SynthesisConfig

    frases = dividir_frases(texto)
    if not frases:
        sys.exit("ERRO: nenhum texto para sintetizar.")

    print(f"[3/3] Gerando a fala ({len(frases)} frases) e convertendo para MP3...")
    voz = PiperVoice.load(str(modelo))
    cfg = SynthesisConfig(length_scale=args.velocidade,
                          noise_scale=args.noise_scale,
                          noise_w_scale=args.noise_w)
    sintetizar_para_mp3(frases, voz, cfg, args.pausa, saida, args.bitrate)

    print(f"\nPronto! Arquivo gerado:\n    {saida.resolve()}")


def dividir_frases(texto: str) -> list:
    """Quebra o texto em frases (uma unidade de progresso/sintese por frase)."""
    frases = []
    for linha in texto.split("\n"):
        linha = linha.strip()
        if not linha:
            continue
        for parte in re.split(r"(?<=[.!?;:])\s+", linha):
            parte = parte.strip()
            if parte:
                frases.append(parte)
    return frases


def _barra_progresso(atual: int, total: int, largura: int = 32) -> None:
    frac = atual / total if total else 1.0
    cheio = int(largura * frac)
    barra = "█" * cheio + "░" * (largura - cheio)
    sys.stdout.write(f"\r       [{barra}] {frac * 100:5.1f}%  ({atual}/{total} frases)")
    sys.stdout.flush()


def sintetizar_para_mp3(frases, voz, cfg, pausa_seg, mp3_path, bitrate):
    """Sintetiza frase a frase, mostra a barra e codifica direto para MP3."""
    import lameenc

    enc = None
    silencio = b""
    mp3 = bytearray()
    total = len(frases)

    for i, frase in enumerate(frases, 1):
        chunks = list(voz.synthesize(frase, syn_config=cfg))
        if chunks and enc is None:
            sr = chunks[0].sample_rate
            ch = chunks[0].sample_channels
            enc = lameenc.Encoder()
            enc.set_bit_rate(bitrate)
            enc.set_in_sample_rate(sr)
            enc.set_channels(ch)
            enc.set_quality(2)  # 0 = melhor/mais lento ... 9 = pior/mais rapido
            silencio = b"\x00" * (2 * ch * int(sr * pausa_seg))  # 16-bit
        if chunks:
            pcm = b"".join(c.audio_int16_bytes for c in chunks) + silencio
            mp3 += enc.encode(pcm)
        _barra_progresso(i, total)

    if enc is not None:
        mp3 += enc.flush()
    Path(mp3_path).write_bytes(bytes(mp3))


if __name__ == "__main__":
    main()
