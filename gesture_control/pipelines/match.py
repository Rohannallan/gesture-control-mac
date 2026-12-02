"""Wake-phrase match shared by both pipelines."""


def wake_hit(text, phrases):
    """The wake phrase inside this sentence, or None when it is a refusal."""
    words = [word for word in text.casefold().replace("’", "'").split() if word != "[unk]"]
    if any(word in words for word in ("don't", "not", "yesterday", "if", "told")):
        return None
    cleaned = " ".join(words)
    for phrase in sorted(phrases, key=lambda item: len(item.split()), reverse=True):
        if phrase in cleaned:
            return phrase
    return None
