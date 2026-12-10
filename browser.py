
from pathlib import Path
from playwright.sync_api import sync_playwright


BASE_DIR = Path(__file__).resolve().parent
PROFILE_DIR = BASE_DIR / "browser_profile"


def open_browser():
    with sync_playwright() as playwright:

        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            channel="chrome",
            viewport=None,
            args=["--start-maximized"]
        )

        try:
            page = (
                context.pages[0]
                if context.pages
                else context.new_page()
            )

            try:
                page.goto(
                    "https://tldv.io/app",
                    wait_until="domcontentloaded",
                    timeout=60000
                )
            except Exception as error:
                print(f"\nFalha ao carregar o tl;dv: {error}")
                print("Acesse https://tldv.io/app manualmente.")

            print("\nNavegador iniciado com sucesso!")
            print("Realize o login na plataforma.")
            print("Abra uma reunião no tl;dv.")
            print(
                "\nQuando terminar, FECHE a janela do "
                "Chrome para salvar a sessão."
            )

            # Aguarda sem limite de tempo até o
            # usuário fechar o navegador.
            context.wait_for_event("close", timeout=0)

        finally:
            context.close()


if __name__ == "__main__":
    open_browser()
