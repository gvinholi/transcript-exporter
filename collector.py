
import time
from extractor import extract_transcript
from progress import update_progress


def get_container(page):
    container = page.locator("#transcript-container")
    container.wait_for(state="visible", timeout=20000)
    return container


def get_container_html(container):
    return container.evaluate("(element) => element.outerHTML")


def get_scroll_metrics(container):
    return container.evaluate("""
        (element) => ({
            scrollTop: element.scrollTop,
            scrollHeight: element.scrollHeight,
            clientHeight: element.clientHeight
        })
    """)


def scroll_container(container, amount):
    container.evaluate(
        "(element, delta) => { element.scrollTop = element.scrollTop + delta; }",
        amount
    )


def scroll_to_top(container):
    container.evaluate(
        "(element) => { element.scrollTop = 0; }"
    )


def scroll_to_bottom(container):
    container.evaluate(
        "(element) => { element.scrollTop = element.scrollHeight; }"
    )


def collect_current_blocks(container, collected):
    html = get_container_html(container)
    blocks = extract_transcript(html)

    new_items = 0

    for block in blocks:
        idx = block["index"]

        if idx not in collected:
            new_items += 1

        collected[idx] = block

    return new_items, len(blocks)


def infer_expected_total(collected):
    if not collected:
        return None

    return max(collected.keys()) + 1


def collect_transcript(
    page,
    max_rounds=10000,
    idle_limit=30,
    wait_seconds=0.8
):
    container = get_container(page)

    collected = {}
    seen_counts = []
    idle_rounds = 0

    print("\n===== INÍCIO DA COLETA =====")

    scroll_to_top(container)
    time.sleep(2.0)

    last_scroll_top = -1

    for round_number in range(1, max_rounds + 1):

        new_items, loaded_now = collect_current_blocks(
            container,
            collected
        )

        metrics = get_scroll_metrics(container)

        current_total = len(collected)
        expected_total = infer_expected_total(collected)

        update_progress(
            status="running",
            message="Coletando transcrição...",
            collected_blocks=current_total
        )

        print(
            f"[{round_number:03}] "
            f"carregados_na_tela={loaded_now} | "
            f"novos={new_items} | "
            f"coletados_unicos={current_total} | "
            f"scrollTop={metrics['scrollTop']} | "
            f"scrollHeight={metrics['scrollHeight']} | "
            f"clientHeight={metrics['clientHeight']} | "
            f"estimado_total={expected_total if expected_total is not None else '?'}"
        )

        seen_counts.append(current_total)

        if new_items == 0:
            idle_rounds += 1
        else:
            idle_rounds = 0

        at_bottom = (
            metrics["scrollTop"]
            + metrics["clientHeight"]
            >= metrics["scrollHeight"] - 5
        )

        if at_bottom and idle_rounds >= 3:
            print("\nFim do container detectado.")
            break

        if idle_rounds >= idle_limit:
            print("\nLimite de iterações sem novos blocos atingido.")
            break

        step = max(
            int(metrics["clientHeight"] * 0.50),
            1
        )

        scroll_container(container, step)
        time.sleep(wait_seconds)

        new_metrics = get_scroll_metrics(container)

        if (
            new_metrics["scrollTop"] == last_scroll_top
            and idle_rounds >= 3
        ):
            print("\nRolagem sem progresso detectada.")
            break

        last_scroll_top = new_metrics["scrollTop"]

    print("===== FIM DA COLETA =====\n")

    ordered = sorted(
        collected.values(),
        key=lambda block: block["index"]
    )

    return ordered
