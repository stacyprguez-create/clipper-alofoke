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
iniciar = col1.button("▶ Iniciar automático", type="primary")
detener = col2.button("⏹ Detener")

estado = st.empty()
st.divider()
st.subheader("Clips generados")
galeria = st.container()

if iniciar:
    if not api_key or not url_envivo:
        st.error("Falta tu API Key de Gemini o el link de YouTube.")
    else:
        if archivo_cookies:
            with open("cookies.txt", "wb") as f:
                f.write(archivo_cookies.getbuffer())

        client = genai.Client(api_key=api_key.strip())
        estado.info("Cargando sistema de voz...")
        modelo_whisper = cargar_whisper()
        segundos_bloque = minutos_bloque * 60
        contador = len([f for f in os.listdir(CARPETA_SALIDA) if f.endswith(".mp4")]) + 1

        while not detener:
            try:
                estado.info(f"🔴 Grabando {minutos_bloque} minutos del en vivo (Bloque {contador})...")
                cmd_yt = ["yt-dlp", "-g", "-f", "b[ext=mp4]/b"]
                if os.path.exists("cookies.txt"):
                    cmd_yt.extend(["--cookies", "cookies.txt"])
                cmd_yt.append(url_envivo.strip())

                stream_url = subprocess.check_output(cmd_yt, text=True).strip().splitlines()[0]

                archivo_temp = "bloque_temp.mp4"
                if os.path.exists(archivo_temp):
                    os.remove(archivo_temp)

                subprocess.run([
                    "ffmpeg", "-y", "-reconnect", "1", "-reconnect_streamed", "1",
                    "-i", stream_url, "-t", str(segundos_bloque), "-c", "copy", archivo_temp
                ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                estado.info("🎧 Escuchando el audio para sincronizar subtítulos...")
                segs_gen, _ = modelo_whisper.transcribe(archivo_temp, language="es", word_timestamps=True)
                segmentos = list(segs_gen)
                texto_tiempo = "\n".join(
                    f"[{s.start:.1f}s - {s.end:.1f}s]: {s.text.strip()}" for s in segmentos
                )

                if len(texto_tiempo.strip()) < 50:
                    estado.warning("Mucho silencio en este tramo. Pasando al siguiente...")
                    continue

                estado.info("🧠 Gemini está buscando el mejor momento viral...")
                prompt = f"""Eres editor viral de reality shows dominicanos (La Casa de Alofoke 3).
Elige EL MEJOR momento (pelea, revelación, chiste o discusión intensa) de 25 a 55 segundos.
Si todo el tramo es relleno aburrido, pon hay_momento_viral en false.

TRANSCRIPCIÓN:
{texto_tiempo}"""

                resp = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=MomentoViral,
                        temperature=0.3
                    )
                )
                decision = resp.parsed

                if not decision or not decision.hay_momento_viral:
                    estado.warning("No hubo momentos fuertes en este tramo. Continuando...")
                    continue

                inicio = max(0.0, decision.inicio_segundos - 1.5)
                duracion = max(20.0, min(60.0, (decision.fin_segundos + 1.5) - inicio))
                fin = inicio + duracion

                estado.info(f"✂️ Creando clip vertical: {decision.titulo_gancho}...")
                crear_subtitulos(segmentos, inicio, fin, "subtitulos_temp.ass")

                nombre_limpio = re.sub(r'[\\/*?:"<>|]', "", decision.titulo_gancho)[:40].strip()
                clip_final = os.path.join(CARPETA_SALIDA, f"clip_{contador:03d}_{nombre_limpio}.mp4")

                subprocess.run([
                    "ffmpeg", "-y", "-ss", str(inicio), "-i", archivo_temp, "-t", str(duracion),
                    "-vf", "crop=ih*9/16:ih,scale=1080:1920,ass=subtitulos_temp.ass",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                    "-c:a", "aac", "-b:a", "128k", clip_final
                ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                with galeria:
                    st.success(f"**Clip #{contador}: {decision.titulo_gancho}** — {decision.motivo}")
                    st.video(clip_final)
                    with open(clip_final, "rb") as vid:
                        st.download_button(
                            "⬇ Descargar clip",
                            vid,
                            file_name=os.path.basename(clip_final),
                            key=f"dl_{contador}_{int(time.time())}"
                        )

                contador += 1

            except Exception as e:
                estado.warning(f"Pausa o bloqueo temporal ({e}). Reintentando en 20 segundos...")
                time.sleep(20)
