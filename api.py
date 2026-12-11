
import base64
import hmac
import logging
import os
import time

from pathlib import Path
from threading import Thread

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel, Field

from service import process_transcript
from automation import (
    run_extraction,
    validate_url,
    browser_lock
)
from progress import (
    get_progress,
    reset_progress,
    update_progress
)
from errors import (
    ExtractionError,
    ExtractionBusyError,
    InternalExtractionError
)


# Configurações.

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "transcricoes"

# Site estático do frontend (gerado com
# "npm run build" na pasta frontend).
FRONTEND_DIR = BASE_DIR / "frontend" / "out"

# Usuários autorizados: um "usuario:senha" por
# linha. Sem o arquivo (ambiente de
# desenvolvimento), o acesso fica livre.
USERS_FILE = BASE_DIR / "usuarios.txt"
MIN_PASSWORD_LENGTH = 12

# Em produção (start-server.ps1 define REQUIRE_AUTH=1),
# a falta do arquivo bloqueia tudo em vez de liberar.
REQUIRE_AUTH = os.environ.get("REQUIRE_AUTH") == "1"

# Bloqueio contra tentativas de senha em massa.
MAX_FAILED_LOGINS = 10
FAILED_LOGIN_WINDOW = 15 * 60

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


# Proteção por usuário e senha (HTTP Basic).
#
# O navegador mostra a janela de login nativa
# e reenvia as credenciais em todas as
# requisições, inclusive as do frontend.
# O arquivo de usuários é relido quando muda,
# sem precisar reiniciar o servidor.

failed_logins = {}

users_cache = {"mtime": None, "users": {}}


def load_users():
    try:
        mtime = USERS_FILE.stat().st_mtime

    except FileNotFoundError:
        users_cache.update(mtime=None, users={})
        return {} if REQUIRE_AUTH else None

    if users_cache["mtime"] == mtime:
        return users_cache["users"]

    users = {}

    for number, line in enumerate(
        USERS_FILE.read_text(encoding="utf-8-sig").splitlines(),
        start=1
    ):
        line = line.strip()

        if not line or line.startswith("#"):
            continue

        user, separator, password = line.partition(":")
        user = user.strip().lower()

        if (
            not separator
            or not user
            or len(password) < MIN_PASSWORD_LENGTH
        ):
            logger.warning(
                "usuarios.txt linha %s ignorada: use "
                "usuario:senha com senha de pelo menos "
                "%s caracteres.",
                number,
                MIN_PASSWORD_LENGTH
            )
            continue

        users[user] = password

    users_cache.update(mtime=mtime, users=users)

    return users


def unauthorized():
    return Response(
        "Acesso restrito.",
        status_code=401,
        headers={
            "WWW-Authenticate": (
                'Basic realm="Extrator de transcricoes", '
                'charset="UTF-8"'
            )
        }
    )


def credentials_match(header, users):
    if not header.startswith("Basic "):
        return False

    try:
        decoded = base64.b64decode(header[6:]).decode("utf-8")

    except ValueError:
        return False

    user, _, password = decoded.partition(":")

    expected = users.get(user.strip().lower())

    # Comparar mesmo com usuário inexistente,
    # para não revelar quais usuários existem
    # pelo tempo de resposta.
    matches = hmac.compare_digest(
        password.encode("utf-8"),
        (expected or "\0" * MIN_PASSWORD_LENGTH).encode("utf-8")
    )

    return expected is not None and matches


@app.middleware("http")
async def require_password(request: Request, call_next):

    users = load_users()

    if users is None or request.url.path == "/health":
        return await call_next(request)

    # Pela Cloudflare, o IP real vem neste cabeçalho.
    ip = (
        request.headers.get("cf-connecting-ip")
        or (request.client.host if request.client else "?")
    )

    now = time.time()

    attempts = [
        moment
        for moment in failed_logins.get(ip, [])
        if now - moment < FAILED_LOGIN_WINDOW
    ]

    failed_logins[ip] = attempts

    if len(attempts) >= MAX_FAILED_LOGINS:
        return Response(
            "Muitas tentativas. Aguarde alguns minutos.",
            status_code=429
        )

    header = request.headers.get("authorization", "")

    if credentials_match(header, users):
        failed_logins.pop(ip, None)
        return await call_next(request)

    if header:
        attempts.append(now)

    return unauthorized()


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

@app.get("/api/info")
def root():
    return {
        "name": "Transcript Extractor",
        "version": "1.6.0",
        "status": "online"
    }


# Verificar disponibilidade do backend.

@app.get("/health")
def health():
    # "busy" é usado pelos scripts do servidor para
    # não reiniciar no meio de uma extração.
    return {
        "status": "ok",
        "busy": browser_lock.locked()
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
#
# A extração roda em segundo plano: a requisição
# responde na hora e o frontend acompanha o
# andamento e o resultado por /api/progress.
# Assim nenhuma requisição fica aberta por
# minutos (a Cloudflare corta após 100 s).

def run_extraction_job(url, title):
    try:
        run_extraction(url=url, title=title)

    except ExtractionError as error:
        # Garantir que o frontend veja a falha,
        # inclusive erros anteriores ao início.
        update_progress(
            status="error",
            message=str(error)
        )

    except Exception:
        logger.exception(
            "Falha inesperada na extração "
            "em segundo plano."
        )

        update_progress(
            status="error",
            message=str(InternalExtractionError())
        )


@app.post("/api/meeting/extract", status_code=202)
def extract_meeting(request: MeetingRequest):

    title = request.title.strip()

    if not title:
        raise HTTPException(
            status_code=400,
            detail="Informe um nome para o arquivo."
        )

    try:
        url = validate_url(request.url)

    except ExtractionError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=str(error)
        ) from error

    if browser_lock.locked():
        error = ExtractionBusyError()

        raise HTTPException(
            status_code=error.status_code,
            detail=str(error)
        )

    # Zerar o progresso antes de responder, para
    # o frontend não ler o estado da extração
    # anterior.

    reset_progress()

    Thread(
        target=run_extraction_job,
        args=(url, title),
        daemon=True
    ).start()

    return {"status": "started"}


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


# Frontend (registrado por último para não
# encobrir as rotas da API).

if FRONTEND_DIR.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=FRONTEND_DIR, html=True),
        name="frontend"
    )
