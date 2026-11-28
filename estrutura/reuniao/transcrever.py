"""Transcrição local na placa de vídeo (faster-whisper, modelo turbo, float16, lote 16). Custo zero de token.

Roda no Python isolado que já tem o faster-whisper com CUDA (variável IAOPS_WHISPER_PY).
Usado pela gravação de reunião (duas faixas: VENDEDOR e LEAD) e pelo carteiro (áudios de lead).

Uso:
  python transcrever.py SAIDA.json ROTULO1=arquivo1 [ROTULO2=arquivo2 ...] [--idioma pt]
Saída: lista de trechos [{"ini": s, "fim": s, "quem": ROTULO, "texto": "..."}] em ordem de tempo.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def preparar_cuda() -> None:
    import site
    for base in site.getsitepackages():
        for sub in ("nvidia/cublas/bin", "nvidia/cudnn/bin"):
            d = Path(base) / sub
            if d.exists():
                os.add_dll_directory(str(d))
                os.environ["PATH"] = str(d) + os.pathsep + os.environ["PATH"]


def decodificar(arquivo: str, faixa: int | None = None):
    """Áudio -> float32 16 kHz mono pelo ffmpeg. `faixa` escolhe a faixa de áudio de um MKV com várias."""
    import numpy as np
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", arquivo]
    if faixa is not None:
        cmd += ["-map", f"0:a:{faixa}"]
    cmd += ["-f", "f32le", "-ac", "1", "-ar", "16000", "-"]
    r = subprocess.run(cmd, capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32)


def main(argv: list[str]) -> None:
    idioma = None
    if "--idioma" in argv:
        i = argv.index("--idioma")
        idioma = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    saida, entradas = argv[0], argv[1:]
    dispositivo = os.environ.get("IAOPS_WHISPER_DEVICE", "cuda")   # "cpu" funciona sem placa NVIDIA (mais lento)
    if dispositivo == "cuda":
        preparar_cuda()
    from faster_whisper import BatchedInferencePipeline, WhisperModel
    modelo = BatchedInferencePipeline(model=WhisperModel(
        os.environ.get("IAOPS_WHISPER_MODELO", "turbo"), device=dispositivo,
        compute_type="float16" if dispositivo == "cuda" else "int8"))
    trechos = []
    for e in entradas:
        rotulo, _, alvo = e.partition("=")
        faixa = None
        if "#" in alvo:  # arquivo.mkv#1 = segunda faixa de áudio
            alvo, f = alvo.rsplit("#", 1)
            faixa = int(f)
        audio = decodificar(alvo, faixa)
        if not len(audio):
            continue
        segs, _info = modelo.transcribe(audio, batch_size=16, language=idioma, vad_filter=True)
        for s in segs:
            t = s.text.strip()
            if t:
                trechos.append({"ini": round(s.start, 1), "fim": round(s.end, 1), "quem": rotulo, "texto": t})
    trechos.sort(key=lambda x: x["ini"])
    Path(saida).write_text(json.dumps(trechos, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(trechos)} trechos -> {saida}")


if __name__ == "__main__":
    main(sys.argv[1:])
