def validate_transcript(transcript, expected_total=None):
    indexes = sorted({block["index"] for block in transcript if block["index"] >= 0})

    if not indexes:
        print("\n===== VALIDAÇÃO =====")
        print("Nenhum bloco foi coletado.")
        return False

    min_index = min(indexes)
    max_index = max(indexes)

    inferred_total = max_index + 1
    target_total = expected_total if expected_total else inferred_total

    missing = sorted(set(range(target_total)) - set(indexes))
    percentage = (len(indexes) / target_total * 100) if target_total else 0

    print("\n===== VALIDAÇÃO =====")
    print(f"Primeiro índice encontrado: {min_index}")
    print(f"Último índice encontrado: {max_index}")
    print(f"Blocos coletados únicos: {len(indexes)}")
    print(f"Total esperado: {target_total}")
    print(f"Blocos faltantes: {len(missing)}")
    print(f"Progresso: {percentage:.2f}%")

    if missing:
        preview = missing[:30]
        print(f"Índices faltantes (amostra): {preview}")
        if len(missing) > 30:
            print("...")

    complete = len(missing) == 0
    print("Status:", "TRANSCRIÇÃO COMPLETA" if complete else "TRANSCRIÇÃO INCOMPLETA")

    return complete