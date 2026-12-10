
import logging

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from pydantic import BaseModel, Field

from service import process_transcript
from automation import run_extraction
from progress import get_progress
from errors import ExtractionError


# Configurações.

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "transcricoes"

logger = logging.getLogger(__name__)


# Aplicação.

app = FastAPI(
    title="Transcript Extractor",
    description="Extrator de transcrições do tl;dv",
    version="1.6.0"
)


# Configuração de CORS.

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000"
    ],
    allow_credentials=False,
    allow_methods=[
        "GET",
        "POST"
    ],
    allow_headers=[
        "Content-Type"
    ]
)


# Modelos.

class TranscriptRequest(BaseModel):
    html: str


class MeetingRequest(BaseModel):
    url: str

    title: str = Field(
        min_length=1,
        max_length=120
    )


# Página inicial da API.

@app.get("/")
def root():
    return {
        "name": "Transcript Extractor",
        "version": "1.6.0",
        "status": "online"
    }


# Verificar disponibilidade do backend.

@app.get("/health")
def health():
    return {
        "status": "ok"
    }


# Consultar progresso da extração.

@app.get("/api/progress")
def extraction_progress():
    return get_progress()


# Extração manual por HTML.

@app.post("/api/extract")
def extract_html(request: TranscriptRequest):

    if not request.html.strip():
        raise HTTPException(
            status_code=400,
            detail="O HTML não pode estar vazio."
        )

    try:
        return process_transcript(
            request.html
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    except Exception as error:

        logger.exception(
            "Falha na extração manual."
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Não foi possível processar "
                "a transcrição."
            )
        ) from error


# Extração automática de reuniões.

@app.post("/api/meeting/extract")
def extract_meeting(request: MeetingRequest):

    title = request.title.strip()

    if not title:
        raise HTTPException(
            status_code=400,
            detail="Informe um nome para o arquivo."
        )

    try:
        return run_extraction(
            url=request.url.strip(),
            title=title
        )

    except ExtractionError as error:

        raise HTTPException(
            status_code=error.status_code,
            detail=str(error)
        ) from error

    except Exception as error:

        logger.exception(
            "Falha inesperada no endpoint "
            "de extração."
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Ocorreu um erro interno durante "
                "a extração. Solicite suporte "
                "ao responsável pela ferramenta."
            )
        ) from error


# Download dos arquivos gerados.

@app.get("/api/download/{filename}")
def download_file(filename: str):

    output_directory = OUTPUT_DIR.resolve()

    try:
        file_path = (
            output_directory / filename
        ).resolve()

    except (ValueError, OSError):
        raise HTTPException(
            status_code=400,
            detail="Nome de arquivo inválido."
        ) from None

    # Impedir acesso a arquivos fora
    # da pasta de transcrições.

    if file_path.parent != output_directory:
        raise HTTPException(
            status_code=400,
            detail="Arquivo inválido."
        )

    # Permitir somente TXT e Markdown.

    if file_path.suffix.lower() not in {
        ".txt",
        ".md"
    }:
        raise HTTPException(
            status_code=400,
            detail="Formato de arquivo não permitido."
        )

    # Verificar existência do arquivo.

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Arquivo não encontrado."
        )

    return FileResponse(
        path=str(file_path),
        filename=file_path.name,
        media_type="text/plain"
    )
