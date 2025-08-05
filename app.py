import os
import hashlib
import time
from pathlib import Path
import fitz  # PyMuPDF
from dotenv import load_dotenv

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_pinecone import PineconeVectorStore
from langchain.chains import RetrievalQA
from langchain.callbacks import get_openai_callback
from pinecone import Pinecone, ServerlessSpec

# Cargar variables de entorno
load_dotenv()
os.environ["GOOGLE_API_KEY"] = os.getenv("GOOGLE_API_KEY")

# Configuración Pinecone
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
INDEX_NAME = "examen"
AI_MODEL = "gemini-2.5-flash"

# Inicializar Pinecone
pc = Pinecone(api_key=PINECONE_API_KEY)
if INDEX_NAME not in [idx["name"] for idx in pc.list_indexes()]:
    pc.create_index(
        name=INDEX_NAME,
        dimension=768,
        metric="cosine",
        spec=ServerlessSpec(cloud="aws", region="us-east-1")
    )

# Inicializar LLM y embeddings
llm = ChatGoogleGenerativeAI(model=AI_MODEL, convert_system_message_to_human=True)
embedding = GoogleGenerativeAIEmbeddings(model="models/embedding-001")
vectorstore = PineconeVectorStore(index_name=INDEX_NAME, embedding=embedding)

# Inicializar FastAPI
app = FastAPI(title="PDF Gemini QA API")

# Middleware CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- FUNCIONES AUXILIARES ----------

def hash_archivo(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()

def ya_existente(file_hash: str) -> bool:
    if not Path("hashes.txt").exists():
        return False
    return file_hash in Path("hashes.txt").read_text().splitlines()

def guardar_hash(file_hash: str):
    with open("hashes.txt", "a") as f:
        f.write(file_hash + "\n")

def leer_pdf_bytes(content: bytes) -> str:
    texto = ""
    with fitz.open(stream=content, filetype="pdf") as doc:
        for page in doc:
            texto += page.get_text()
    return texto

def fragmentar(texto: str):
    splitter = RecursiveCharacterTextSplitter(chunk_size=1500, chunk_overlap=400)
    return splitter.create_documents([texto])

def vectorizar_documento(texto: str):
    docs = fragmentar(texto)
    PineconeVectorStore.from_documents(docs, index_name=INDEX_NAME, embedding=embedding)

def crear_chain_qa():
    return RetrievalQA.from_chain_type(
        llm=llm,
        chain_type="stuff",
        retriever=vectorstore.as_retriever()
    )

# ---------- CIFRADO/DECIFRADO CÉSAR ----------

def descifrar_cesar(texto: str, desplazamiento: int = 4) -> str:
    descifrado = ""
    for char in texto:
        if char.isalpha():
            base = ord('A') if char.isupper() else ord('a')
            descifrado += chr((ord(char) - base - desplazamiento) % 26 + base)
        else:
            descifrado += char
    return descifrado

def cifrar_cesar(texto: str, desplazamiento: int = 4) -> str:
    cifrado = ""
    for char in texto:
        if char.isalpha():
            base = ord('A') if char.isupper() else ord('a')
            cifrado += chr((ord(char) - base + desplazamiento) % 26 + base)
        else:
            cifrado += char
    return cifrado

# ---------- ENDPOINTS FASTAPI ----------

@app.post("/procesar_pdf/")
async def procesar_pdf(file: UploadFile = File(...)):
    content = await file.read()
    file_hash = hash_archivo(content)

    if ya_existente(file_hash):
        return JSONResponse({"message": "Archivo ya vectorizado anteriormente."})
    
    texto_encriptado = leer_pdf_bytes(content)
    texto = descifrar_cesar(texto_encriptado)
    
    if texto.strip():
        vectorizar_documento(texto)
        guardar_hash(file_hash)
        return JSONResponse({"message": "Documento vectorizado y almacenado correctamente."})
    else:
        return JSONResponse({"error": "No se pudo extraer texto del PDF."}, status_code=400)

@app.post("/preguntar/")
async def preguntar(pregunta: str = Form(...)):
    pregunta += "\nRecuerda que debes responder en español."
    qa_chain = crear_chain_qa()

    try:
        with get_openai_callback() as cb:
            inicio = time.time()
            respuesta = qa_chain.run(pregunta)
            fin = time.time()
            tiempo_respuesta = round(fin - inicio, 2)
            return {
                "respuesta": respuesta,
                "tokens_utilizados": cb.total_tokens,
                "tiempo_segundos": tiempo_respuesta
            }
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)
