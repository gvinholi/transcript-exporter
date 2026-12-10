from pathlib import Path
from playwright.sync_api import sync_playwright

from collector import collect_transcript
from extractor import export_transcript
from validator import validate_transcript

BASE_DIR = Path(__file__).resolve().parent
PROFILE_DIR = BASE_DIR / "browser_profile"


def get_meeting_title(page):
    selectors = [
        "h1",
        '[data-testid="meeting-title"]',
        "header h1",
    ]

    for selector in selectors:
        locator = page.locator(selector)
        try:
            if locator.count() > 0:
                text = locator.first.inner_text().strip()
                if text:
                    return text
        except Exception:
            pass

    title = page.title().strip()
    if title and title.lower() != "tl;dv - app":
        return title

    return "transcricao_tldv"


def main():
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            channel="chrome",
            viewport=None,
            args=["--start-maximized"]
        )

        try:
            page = context.pages[0] if context.pages else context.new_page()

            page.goto("https://tldv.io/app", wait_until="domcontentloaded", timeout=60000)

            print("\n===== TL;DV TRANSCRIPT EXPORTER =====")
            print("1. Abra a reunião desejada")
            print("2. Abra a aba de transcrição")
            input("\nPressione ENTER quando estiver pronto para iniciar a coleta... ")

            page = context.pages[-1]

            title = input("Informe o título da reunião: ").strip()
            print(f"\nTítulo identificado: {title}")

            container = page.locator("#transcript-container")

            if not title:
                title = "transcricao_tldv"

            container.wait_for(state="visible", timeout=20000)

            expected_total = container.locator("p[data-index]").count()

            print(f"\nTotal esperado de blocos: {expected_total}")

            transcript = collect_transcript(page)

            if not transcript:
                print("\nNenhum bloco foi coletado.")
                return

            complete = validate_transcript(transcript, expected_total)

            txt_path, md_path = export_transcript(transcript, title=title)

            print("\n===== EXPORTAÇÃO =====")
            print(f"TXT: {txt_path}")
            print(f"MD : {md_path}")
            print(f"Blocos exportados: {len(transcript)}")
            print(f"Status final: {'COMPLETA' if complete else 'PARCIAL'}")

        except Exception as error:
            print(f"\nErro durante a execução: {error}")

        finally:
            input("\nPressione ENTER para fechar o navegador...")
            context.close()


if __name__ == "__main__":
    main()