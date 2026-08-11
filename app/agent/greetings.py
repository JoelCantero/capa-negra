import unicodedata

SPANISH_GREETING_RESPONSE = (
    "¡Saludos desde algún rincón misterioso del campamento! 👀 "
    "La Capa Negra está escuchando. ¿En qué puedo ayudarte hoy? 🖤✨"
)

CATALAN_GREETING_RESPONSE = (
    "Salutacions des d'algun racó misteriós del campament! 👀 "
    "La Capa Negra t'escolta. Com et puc ajudar avui? 🖤✨"
)

ENGLISH_GREETING_RESPONSE = (
    "Greetings from a mysterious corner of camp! 👀 "
    "La Capa Negra is listening. How can I help today? 🖤✨"
)

_GREETING_RESPONSES = {
    **dict.fromkeys(
        (
            "buen dia",
            "buenas",
            "buenas noches",
            "buenas tardes",
            "buenos dias",
            "como estas",
            "hola",
            "hola capa negra",
            "que tal",
            "saludos",
        ),
        SPANISH_GREETING_RESPONSE,
    ),
    **dict.fromkeys(
        ("bon dia", "bona nit", "bona tarda", "com estas"),
        CATALAN_GREETING_RESPONSE,
    ),
    **dict.fromkeys(
        (
            "good afternoon",
            "good evening",
            "good morning",
            "hello",
            "hello capa negra",
            "hey",
            "hi",
            "hi capa negra",
        ),
        ENGLISH_GREETING_RESPONSE,
    ),
}


def local_greeting_response(message: str) -> str | None:
    normalized = unicodedata.normalize("NFKD", message.casefold())
    without_accents = "".join(
        character for character in normalized if not unicodedata.combining(character)
    )
    greeting = " ".join(
        "".join(character if character.isalnum() else " " for character in without_accents).split()
    )
    return _GREETING_RESPONSES.get(greeting)
