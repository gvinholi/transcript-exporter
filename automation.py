
import logging
import time

from pathlib import Path
from threading import Lock
from urllib.parse import urlparse

from playwright.sync_api import (
    sync_playwright,
    Error as PlaywrightError,
    TimeoutError as PlaywrightTimeoutError
)

from collector import collect_transcript
from extractor import export_transcript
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
    LoginCancelledError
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


# Localizar o container da transcrição.

def locate_transcript(page):
    check_session(page)

    container = page.locator(
        "#transcript-container"
    )

    try:
        container.wait_for(
            state="visible",
            timeout=60000
        )

    except PlaywrightTimeoutError:
        # Verificar novamente, pois o site pode
        # ter redirecionado durante o carregamento.

        check_session(page)

        raise TranscriptUnavailableError() from None

    return container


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

def load_meeting(playwright, url):
    update_progress(
        message="Iniciando navegador..."
    )

    context = launch_browser(playwright, headless=False)

    try:
        page = (
            context.pages[0]
            if context.pages
            else context.new_page()
        )

        update_progress(
            message="Carregando reunião..."
        )

        try:
            response = page.goto(
                url,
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

        container = locate_transcript(page)

    except BaseException:
        close_browser(context)
        raise

    return context, page, container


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
                context, page, container = load_meeting(
                    playwright,
                    url
                )

            except SessionExpiredError:
                wait_for_login(playwright, url)

                update_progress(
                    message="Login concluído. Retomando extração..."
                )

                context, page, container = load_meeting(
                    playwright,
                    url
                )

            try:

                # Identificar os índices inicialmente
                # disponíveis no container.

                expected_indexes = set(
                    container.locator(
                        "p[data-index]"
                    ).evaluate_all(
                        "(elements) => elements.map("
                        "e => Number(e.dataset.index))"
                    )
                )

                update_progress(
                    status="running",
                    message="Iniciando coleta das falas...",
                    total_blocks=len(expected_indexes),
                    collected_blocks=0
                )

                # Executar o coletor existente.

                transcript = collect_transcript(page)

                if not transcript:
                    check_session(page)
                    raise EmptyTranscriptError()

                # Validar integridade.

                update_progress(
                    message="Validando integridade..."
                )

                expected_indexes.update(
                    container.locator(
                        "p[data-index]"
                    ).evaluate_all(
                        "(elements) => elements.map("
                        "e => Number(e.dataset.index))"
                    )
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
