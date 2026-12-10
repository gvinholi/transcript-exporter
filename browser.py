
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

            page.goto(
                "https://tldv.io/app",
                wait_until="domcontentloaded",
                timeout=60000
            )

            print("\nNavegador iniciado com sucesso!")
            print("Realize o login na plataforma.")
            print("Abra uma reunião no tl;dv.")

            input("\nPressione ENTER para finalizar...")

        finally:
            context.close()


if __name__ == "__main__":
    open_browser()
