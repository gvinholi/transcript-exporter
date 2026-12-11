
class ExtractionError(Exception):
    status_code = 500
    message = "Não foi possível realizar a extração."

    def __init__(self, message=None):
        super().__init__(message or self.message)


class InvalidMeetingError(ExtractionError):
    status_code = 400
    message = (
        "Link inválido. Informe um link válido "
        "de reunião do tl;dv."
    )


class SessionExpiredError(ExtractionError):
    status_code = 401
    message = (
        "A sessão corporativa do tl;dv expirou. "
        "Solicite a renovação ao responsável "
        "pela ferramenta."
    )


class MeetingAccessDeniedError(ExtractionError):
    status_code = 403
    message = (
        "A conta corporativa não possui "
        "permissão para acessar esta reunião."
    )


class MeetingNotFoundError(ExtractionError):
    status_code = 404
    message = (
        "Reunião não encontrada. "
        "Verifique o link informado."
    )


class ExtractionBusyError(ExtractionError):
    status_code = 409
    message = (
        "Já existe uma extração em andamento. "
        "Tente novamente após sua conclusão."
    )


class TranscriptUnavailableError(ExtractionError):
    status_code = 422
    message = (
        "Não foi possível localizar a transcrição. "
        "Verifique se a reunião possui uma "
        "transcrição disponível e se a conta "
        "corporativa tem acesso."
    )


class EmptyTranscriptError(ExtractionError):
    status_code = 422
    message = (
        "Nenhuma fala foi encontrada "
        "na transcrição."
    )


class InternalExtractionError(ExtractionError):
    status_code = 500
    message = (
        "Ocorreu um erro interno durante "
        "a extração. Solicite suporte ao "
        "responsável pela ferramenta."
    )


class ConnectionFailedError(ExtractionError):
    status_code = 502
    message = (
        "Não foi possível estabelecer "
        "comunicação com o tl;dv. "
        "Tente novamente."
    )


class ExtractionTimeoutError(ExtractionError):
    status_code = 504
    message = (
        "O tempo limite de carregamento "
        "foi atingido. Tente novamente."
    )


class LoginTimeoutError(ExtractionError):
    status_code = 401
    message = (
        "O tempo para realizar o login no "
        "tl;dv esgotou. Tente novamente."
    )


class LoginCancelledError(ExtractionError):
    status_code = 401
    message = (
        "A janela de login foi fechada antes "
        "da conclusão. Tente novamente e "
        "finalize o login no tl;dv."
    )


class TranscriptCroppedError(ExtractionError):
    status_code = 422
    message = (
        "O tl;dv liberou só parte desta transcrição "
        "(geralmente porque a reunião ainda não foi "
        "compartilhada com a conta corporativa). Abra "
        "a reunião no tl;dv, aceite o aviso de "
        "compartilhamento e tente novamente."
    )
