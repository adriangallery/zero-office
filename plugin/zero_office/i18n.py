"""User-facing labels. English is the default; Spanish is optional."""

LABELS = {
    "en": {
        "working": "Working",
        "waiting": "Waiting",
        "done": "Done",
        "main": "Main session",
        "agents": "agents",
        "agent": "agent",
    },
    "es": {
        "working": "Trabajando",
        "waiting": "Esperando",
        "done": "Terminado",
        "main": "Sesión principal",
        "agents": "agentes",
        "agent": "agente",
    },
}

DEFAULT_LANG = "en"


def labels(lang=None):
    return LABELS.get(lang or DEFAULT_LANG, LABELS[DEFAULT_LANG])


def headline(counts, lang=None):
    """e.g. '7 agents · 4 working · 1 waiting · 2 done'."""
    lab = labels(lang)
    total = sum(counts.values())
    noun = lab["agent"] if total == 1 else lab["agents"]
    parts = [f"{total} {noun}"]
    for status in ("working", "waiting", "done"):
        if counts.get(status):
            parts.append(f"{counts[status]} {lab[status].lower()}")
    return " · ".join(parts)
