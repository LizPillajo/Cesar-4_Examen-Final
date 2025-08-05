import streamlit as st
import requests

API_URL = "http://localhost:7650"

st.set_page_config(page_title="Asistente PDF", layout="centered")
st.title("📄🤖 Asistente Inteligente de PDF")

# Estado de conversación
if "mensajes" not in st.session_state:
    st.session_state.mensajes = []

# Subir PDF
st.header("📤 Subir PDF")
pdf = st.file_uploader("Selecciona un archivo PDF", type="pdf")

if pdf and st.button("🔁 Procesar documento"):
    with st.spinner("Enviando PDF al backend..."):
        files = {"file": (pdf.name, pdf.read(), "application/pdf")}
        res = requests.post(f"{API_URL}/procesar_pdf/", files=files)

        if res.status_code == 200:
            st.success(res.json().get("message", "Documento procesado."))
        else:
            st.error(res.json().get("error", "Error al procesar PDF."))

# Chat interactivo
st.header("💬 Chat con el documento")

pregunta = st.text_input("Escribe tu pregunta:")
if st.button("🧠 Preguntar") and pregunta.strip():
    with st.spinner("Pensando..."):
        res = requests.post(f"{API_URL}/preguntar/", data={"pregunta": pregunta})

        if res.status_code == 200:
            data = res.json()
            respuesta = data["respuesta"]
            tokens = data.get("tokens_utilizados", "N/A")
            tiempo = data.get("tiempo_segundos", "N/A")

            st.session_state.mensajes.append(("Usuario", pregunta))
            st.session_state.mensajes.append(("Asistente", f"{respuesta}\n\n⏱ Tiempo: {tiempo}s | 🔢 Tokens: {tokens}"))
        else:
            st.error(res.json().get("error", "Error al generar respuesta."))

# Mostrar historial de conversación
if st.session_state.mensajes:
    st.subheader("🗂️ Historial de Conversación")
    for autor, texto in reversed(st.session_state.mensajes):
        with st.chat_message(autor):
            st.markdown(texto)
