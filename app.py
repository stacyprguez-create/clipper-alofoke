import os
import re
import time
import subprocess
import streamlit as st
from faster_whisper import WhisperModel
from pydantic import BaseModel
from google import genai
from google.genai import types

st.set_page_config(page_title="Clipper IA - Alofoke 3", page_icon="🎬", layout="centered")

CARPETA_SALIDA = "clips_alofoke"
os.makedirs(CARPETA_SALIDA, exist_ok=True)

class MomentoViral(BaseModel):
    hay_momento_viral: bool
    inicio_segundos: float
    fin_segundos: float
    titulo_gancho: str
    motivo: str

@st.cache_resource
def cargar_whisper():
    return WhisperModel("tiny", device="cpu", compute_type="int8")

def formato_tiempo_ass(segundos: float) -> str:
    segundos = max(0.0, segundos)
    horas = int(segundos // 3600)
    minutos = int((segundos % 3600) // 60)
    segs = int(segundos % 60)
    centesimas = min(99, int(round((segundos - int(segundos)) * 100)))
    return f"{horas}:{minutos:02d}:{segs:02d}.{centesimas:02d}"

def crear_subtitulos(segmentos: list, inicio_clip: float, fin_clip: float, archivo_ass: str):
    palabras = []
    for seg in segmentos:
        for w in (seg.words or []):
            if w.end > inicio_clip and w.start < fin_clip:
                palabras.append({
                    "start": max(0.0, w.start - inicio_clip),
                    "end": min(fin_clip - inicio_clip, w.end - inicio_clip),
                    "word": w.word.strip().upper()
                })

    encabezado = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Viral,Arial Black,68,&H0000FFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,60,60,460,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lineas = [encabezado]
    for i in range(0, len(palabras), 3):
        grupo = palabras[i:i + 3]
        if grupo:
            t_ini = formato_tiempo_ass(grupo[0]["start"])
            t_fin = formato_tiempo_ass(grupo[-1]["end"])
            texto = " ".join(p["word"] for p in grupo).replace("\n", " ")
            lineas.append(f"Dialogue: 0,{t_ini},{t_fin},Viral,,0,0,0,,{texto}\n")

    with open(archivo_ass, "w", encoding="utf-8") as f:
        f.writelines(lineas)

st.title("🎬 Clipper IA — La Casa de Alofoke 3")
st.caption("Pega el link del directo y la IA recortará los mejores momentos en vertical con subtítulos.")

api_key = st.text_input("Tu API Key de Gemini (Google AI Studio)", type="password")
url_envivo = st.text_input("Link del en vivo de YouTube", placeholder="https://www.youtube.com/watch?v=...")
minutos_bloque = st.slider("Revisar y sacar clip cada (minutos)", min_value=3, max_value=15, value=8)

with st.expander("Opcional: Subir cookies.txt (si YouTube pide verificación en la nube)"):
    archivo_cookies = st.file_uploader("Archivo cookies.txt", type=["txt"])

col1, col2 = st.columns(2)
iniciar = col1.button("▶ Iniciar automático", type="primary", use_