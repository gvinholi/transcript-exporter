
import logging
import time

from pathlib import Path
from threading import Lock
from urllib.parse import urlparse, parse_qsl, urlencode

from playwright.sync_api import (
    sync_playwright,
    Error as PlaywrightError,
    TimeoutError as PlaywrightTimeoutError
)

from collector import collect_transcript
from extractor import export_transcript, clean_text, format_timestamp
from progress import reset_progress, update_progress

from errors import (
    ExtractionError,
    InvalidMeetingError,
    SessionExpiredError,
    MeetingAccessDeniedError,
    MeetingNotFoundError,
    ExtractionBusyError,
    TranscriptUnavailableError,
    EmptyTranscriptError,
    InternalExtractionError,
    ConnectionFailedError,
    ExtractionTimeoutError,
    LoginTimeoutError,
    LoginCancelledError,
    TranscriptCroppedError
)


# Configurações.

BASE_DIR = Path(__file__).resolve().parent
PROFILE_DIR = BASE_DIR / "browser_profile"

# Tempo máximo (segundos) para o usuário
# concluir o login na janela aberta.
LOGIN_TIMEOUT = 300

# Segundos seguidos fora da tela de login
# para considerar o login concluído.
LOGIN_STABLE_CHECKS = 5

# Tempo máximo (segundos) aguardando a página
# baixar a transcrição completa da API do tl;dv
# antes de recorrer à coleta por rolagem.
API_TRANSCRIPT_TIMEOUT = 20

browser_lock = Lock()

logger = logging.getLogger(__name__)


# Validar URL da reunião.

def validate_url(url):
    url = url.strip()

    try:
        parsed = urlparse(url)

        valid = (
            parsed.scheme == "https"
            and parsed.netloc == "tldv.io"
            and parsed.path.startswith("/app/meetings/")
            and bool(
                parsed.path.removeprefix(
                    "/app/meetings/"
                ).strip("/")
            )
        )

    except ValueError:
        raise InvalidMeetingError() from None

    if not valid:
        raise InvalidMeetingError()

    return url


# Verificar se houve redirecionamento
# para uma página de autenticação.

def check_session(page):
    parsed = urlparse(page.url)

    path_segments = {
        segment.lower()
        for segment in parsed.path.split("/")
        if segment
    }

    authentication_routes = {
        "login",
        "signin",
        "sign-in",
        "authenticate"
    }

    if path_segments.intersection(
        authentication_routes
    ):
        raise SessionExpiredError()

    if parsed.hostname in {
        "accounts.google.com",
        "login.microsoftonline.com"
    }:
        raise SessionExpiredError()

    # Detectar formulário de autenticação
    # quando estiver visível.

    try:
        password_input = page.locator(
            'input[type="password"]'
        ).first

        if password_input.is_visible():
            raise SessionExpiredError()

    except PlaywrightError:
        pass


# Verificar o status HTTP da navegação.

def check_response(response):
    if response is None:
        return

    status = response.status

    if status == 401:
        raise SessionExpiredError()

    if status == 403:
        raise MeetingAccessDeniedError()

    if status == 404:
        raise MeetingNotFoundError()

    if status == 429:
        raise ConnectionFailedError(
            "O tl;dv limitou temporariamente "
            "as solicitações. Tente novamente "
            "mais tarde."
        )

    if status >= 500:
        raise ConnectionFailedError()


# Garantir que o painel da transcrição abra
# (sem "transcript=true" o tl;dv mostra só o vídeo).

def with_transcript_panel(url):
    parsed = urlparse(url)

    query = dict(parse_qsl(parsed.query))
    query["transcript"] = "true"

    return parsed._replace(query=urlencode(query)).geturl()


# Aguardar a transcrição: basta a resposta da API
# (captured) ou o container visível na página.
# Retorna o container, ou None se só a API chegou.

def locate_transcript(page, captured=None):
    check_session(page)

    container = page.locator(
        "#transcript-container"
    )

    deadline = time.monotonic() + 60
    denied_at = None

    while time.monotonic() < deadline:
        # O tl;dv só redireciona para o login alguns
        # segundos depois de abrir a reunião: conferir
        # a sessão o tempo todo, não só no início.
        check_session(page)

        if captured is not None:
            if "data" in captured:
                return None

            if captured.get("unauthorized"):
                raise SessionExpiredError()

            status = (
                captured.get("meeting_status")
                or captured.get("transcript_status")
            )

            if status in (403, 404, 500):
                # Dar um instante para um eventual 401
                # (sessão expirada) chegar primeiro.
                denied_at = denied_at or time.monotonic()

                if time.monotonic() - denied_at > 1.5:
                    if status == 403:
                        raise MeetingAccessDeniedError()

                    if captured.get("meeting_status") == 404:
                        raise MeetingNotFoundError()

                    raise TranscriptUnavailableError()

        try:
            if container.is_visible():
                return container

        except PlaywrightError:
            pass

        page.wait_for_timeout(250)

    # Verificar novamente, pois o site pode
    # ter redirecionado durante o carregamento.

    check_session(page)

    raise TranscriptUnavailableError()


# Abrir o navegador com o perfil corporativo.

def launch_browser(playwright, headless):
    options = {
        "user_data_dir": str(PROFILE_DIR),
        "headless": headless,
        "channel": "chrome"
    }

    if headless:
        options["viewport"] = {
            "width": 1920,
            "height": 1080
        }

    else:
        options["viewport"] = None
        options["args"] = ["--start-maximized"]

    return playwright.chromium.launch_persistent_context(
        **options
    )


def close_browser(context):
    try:
        context.close()

    except PlaywrightError:
        logger.warning(
            "Não foi possível fechar "
            "o navegador corretamente."
        )


# Carregar a reunião em segundo plano e
# localizar a transcrição. Em caso de erro,
# o navegador é fechado antes de propagar.

def meeting_id_from_url(url):
    return (
        urlparse(url).path
        .removeprefix("/app/meetings/")
        .strip("/")
        .split("/")[0]
    )


# A própria página do tl;dv baixa a transcrição
# completa em uma única requisição
# (GET .../v1/meetings/<id>/transcript). Capturar
# essa resposta evita rolar a tela fala por fala.

def watch_transcript_api(page, meeting_id):
    captured = {}

    def on_response(response):
        if "data" in captured:
            return

        try:
            parsed = urlparse(response.url)
            path = parsed.path

            # Sem login, a API do tl;dv responde 401
            # (com login não aparece nenhum 401).
            if (
                response.status == 401
                and (parsed.hostname or "").endswith("tldv.io")
            ):
                captured["unauthorized"] = True
                return

            if response.request.method != "GET":
                return

            # Dados da reunião: 404 = não existe,
            # 403 = sem permissão.
            if path.rstrip("/").endswith(f"/meetings/{meeting_id}"):
                if response.status in (403, 404):
                    captured["meeting_status"] = response.status
                return

            if not path.endswith(f"/meetings/{meeting_id}/transcript"):
                return

            if response.status != 200:
                captured["transcript_status"] = response.status
                return

            payload = response.json()

            if isinstance(payload, dict) and "data" in payload:
                captured["data"] = payload

        except Exception:
            logger.warning(
                "Não foi possível ler a resposta "
                "da transcrição do tl;dv.",
                exc_info=True
            )

    page.on("response", on_response)

    return captured


def load_meeting(playwright, url):
    update_progress(
        message="Iniciando navegador..."
    )

    # Em segundo plano: se faltar login, a detecção
    # acima percebe em poucos segundos e abre uma
    # janela visível só para o login (wait_for_login).
    context = launch_browser(playwright, headless=True)

    try:
        page = (
            context.pages[0]
            if context.pages
            else context.new_page()
        )

        captured = watch_transcript_api(
            page,
            meeting_id_from_url(url)
        )

        update_progress(
            message="Carregando reunião..."
        )

        try:
            response = page.goto(
                with_transcript_panel(url),
                wait_until="domcontentloaded",
                timeout=60000
            )

        except PlaywrightTimeoutError:
            raise ExtractionTimeoutError() from None

        except PlaywrightError:
            raise ConnectionFailedError() from None

        # Verificar autenticação e resposta.

        check_session(page)
        check_response(response)

        # Localizar transcrição.

        update_progress(
            message="Localizando transcrição..."
        )

        container = locate_transcript(page, captured)

    except BaseException:
        close_browser(context)
        raise

    return context, page, container, captured


# Converter a resposta da API em blocos no mesmo
# formato do coletor da página. Retorna None se o
# formato não for o esperado (o chamador recorre
# então à coleta por rolagem).

def parse_api_transcript(payload):
    segments = payload.get("data")

    if not isinstance(segments, list) or not segments:
        return None

    transcript = []

    try:
        for index, words in enumerate(segments):
            if not isinstance(words, list) or not words:
                continue

            first = words[0]
            start = first.get("startTime") or {}

            milliseconds = (
                int(start.get("seconds", 0)) * 1000
                + int(start.get("nanos", 0)) // 1_000_000
            )

            text = clean_text(
                " ".join(
                    str(word.get("word", ""))
                    for word in words
                )
            )

            if not text:
                continue

            transcript.append({
                "index": index,
                "timestamp_ms": milliseconds,
                "timestamp": format_timestamp(milliseconds),
                "speaker": (
                    first.get("speaker")
                    or "Não identificado"
                ),
                "text": text
            })

    except (AttributeError, TypeError, ValueError):
        logger.warning(
            "Formato inesperado na transcrição "
            "da API do tl;dv.",
            exc_info=True
        )
        return None

    return transcript


def wait_for_api_transcript(page, captured):
    deadline = time.monotonic() + API_TRANSCRIPT_TIMEOUT

    while "data" not in captured and time.monotonic() < deadline:
        page.wait_for_timeout(250)

    return captured.get("data")


# Coleta antiga: rolar o container da página e
# ler as falas exibidas. Usada só como reserva.

def collect_from_page(page, container):
    def visible_indexes():
        return set(
            container.locator(
                "p[data-index]"
            ).evaluate_all(
                "(elements) => elements.map("
                "e => Number(e.dataset.index))"
            )
        )

    expected_indexes = visible_indexes()

    update_progress(
        status="running",
        message="Iniciando coleta das falas...",
        total_blocks=len(expected_indexes),
        collected_blocks=0
    )

    transcript = collect_transcript(page)

    if not transcript:
        check_session(page)
        raise EmptyTranscriptError()

    expected_indexes.update(visible_indexes())

    return transcript, expected_indexes


# Verificar se uma página já está logada
# no tl;dv (fora das telas de autenticação).

def is_logged_in(page):
    try:
        parsed = urlparse(page.url)

        if parsed.hostname != "tldv.io":
            return False

        if not parsed.path.startswith("/app"):
            return False

        if page.locator(
            "#transcript-container"
        ).first.is_visible():
            return True

        check_session(page)

    except (SessionExpiredError, PlaywrightError):
        return False

    return True


# Abrir uma janela visível para o login e
# aguardar até que ele seja concluído.

def wait_for_login(playwright, url):
    update_progress(
        message=(
            "Login necessário: entre na sua conta "
            "do tl;dv na janela do Chrome que foi "
            "aberta. A extração continua sozinha "
            "após o login."
        )
    )

    context = launch_browser(playwright, headless=False)

    closed = []
    context.on("close", lambda _: closed.append(True))

    try:
        page = (
            context.pages[0]
            if context.pages
            else context.new_page()
        )

        try:
            page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=60000
            )

        except PlaywrightError:
            # O usuário ainda pode navegar
            # manualmente na janela aberta.
            pass

        deadline = time.monotonic() + LOGIN_TIMEOUT
        stable_checks = 0

        while time.monotonic() < deadline:
            pages = [] if closed else context.pages

            if not pages:
                raise LoginCancelledError()

            # Exigir alguns segundos seguidos fora
            # da tela de login, pois o site pode
            # redirecionar após carregar.

            if any(is_logged_in(p) for p in pages):
                stable_checks += 1

                if stable_checks >= LOGIN_STABLE_CHECKS:
                    return

            else:
                stable_checks = 0

            try:
                pages[0].wait_for_timeout(1000)

            except PlaywrightError:
                time.sleep(1)

        raise LoginTimeoutError()

    finally:
        if not closed:
            close_browser(context)


# Executar extração.

def run_extraction(url, title):
    url = validate_url(url)

    # Impedir duas extrações simultâneas
    # utilizando o mesmo perfil do navegador.

    if not browser_lock.acquire(blocking=False):
        raise ExtractionBusyError()

    try:
        reset_progress()

        update_progress(
            message="Iniciando navegador..."
        )

        with sync_playwright() as playwright:

            # Tentar em segundo plano. Se a sessão
            # não for válida, abrir uma janela para
            # o login e tentar novamente.

            try:
                context, page, container, captured = load_meeting(
                    playwright,
                    url
                )

            except SessionExpiredError:
                wait_for_login(playwright, url)

                update_progress(
                    message="Login concluído. Retomando extração..."
                )

                context, page, container, captured = load_meeting(
                    playwright,
                    url
                )

            try:

                # Ler a transcrição completa capturada
                # da API; se não vier ou mudar de
                # formato, coletar rolando a página.

                update_progress(
                    message="Lendo transcrição..."
                )

                payload = wait_for_api_transcript(
                    page,
                    captured
                )

                transcript = (
                    parse_api_transcript(payload)
                    if payload
                    else None
                )

                if payload and payload.get("isTranscriptCropped"):
                    raise TranscriptCroppedError()

                if transcript:
                    expected_indexes = set(
                        range(len(payload["data"]))
                    )

                    logger.info(
                        "Transcrição obtida pela API "
                        "(%s falas).",
                        len(expected_indexes)
                    )

                else:
                    logger.warning(
                        "Transcrição da API indisponível; "
                        "usando a coleta por rolagem."
                    )

                    if container is None:
                        container = locate_transcript(page)

                    transcript, expected_indexes = collect_from_page(
                        page,
                        container
                    )

                # Validar integridade.

                update_progress(
                    message="Validando integridade..."
                )

                collected_indexes = {
                    block["index"]
                    for block in transcript
                }

                missing = sorted(
                    expected_indexes - collected_indexes
                )

                total = len(expected_indexes)

                collected = len(
                    expected_indexes & collected_indexes
                )

                percentage = (
                    round(
                        collected / total * 100,
                        2
                    )
                    if total > 0
                    else 0
                )

                complete = (
                    total > 0
                    and not missing
                    and expected_indexes == collected_indexes
                    and expected_indexes == set(range(total))
                )

                # Gerar arquivos.

                update_progress(
                    message="Gerando arquivos TXT e Markdown..."
                )

                export_title = (
                    title
                    if complete
                    else f"{title}_PARCIAL"
                )

                txt_path, md_path = export_transcript(
                    transcript,
                    title=export_title
                )

                # Resultado para o frontend.

                result = {
                    "success": complete,
                    "title": title,
                    "total_blocks": total,
                    "collected_blocks": len(
                        collected_indexes
                    ),
                    "missing_blocks": len(missing),
                    "missing_indexes": missing,
                    "progress": percentage,
                    "files": {
                        "txt": txt_path.name,
                        "md": md_path.name
                    }
                }

                # Finalizar progresso (o resultado vai
                # junto, pois o frontend o lê daqui).

                update_progress(
                    status=(
                        "completed"
                        if complete
                        else "partial"
                    ),
                    message=(
                        "Extração concluída!"
                        if complete
                        else "Extração parcial"
                    ),
                    total_blocks=total,
                    collected_blocks=collected,
                    result=result
                )

                return result

            finally:
                # Fechar navegador sem mascarar
                # eventuais erros da extração.

                try:
                    context.close()

                except PlaywrightError:
                    logger.warning(
                        "Não foi possível fechar "
                        "o navegador corretamente."
                    )

    except ExtractionError as error:

        update_progress(
            status="error",
            message=str(error)
        )

        logger.warning(
            "Falha na extração: %s",
            type(error).__name__
        )

        raise

    except PlaywrightTimeoutError as error:

        failure = ExtractionTimeoutError()

        update_progress(
            status="error",
            message=str(failure)
        )

        logger.exception(
            "Tempo limite da automação excedido."
        )

        raise failure from error

    except Exception as error:

        failure = InternalExtractionError()

        update_progress(
            status="error",
            message=str(failure)
        )

        logger.exception(
            "Erro inesperado durante a extração."
        )

        raise failure from error

    finally:
        # Liberar o extrator mesmo em caso de erro.

        browser_lock.release()
