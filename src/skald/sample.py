"""Kort originaltext så appen kan provas utan en riktig bok. En på svenska och en på engelska."""

SAMPLE_TITLE = "Bryggan"

SAMPLE_TEXT = """Bryggan

Kapitel 1
Natten låg tät över bryggan. Elsa stannade där lyktan hade slocknat.

«Hör du vågorna?» viskade Elsa.

«Jag hör bara att någon väntar», sa Aron.

Kapitel 2
De gick inte hem. Vinden tog i dörren och Aron skrattade till, kort och osäkert.

«Stanna», bad Elsa. «Bara tills ljuset kommer tillbaka.»
"""

SAMPLE_TITLE_EN = "The Jetty"

SAMPLE_TEXT_EN = """The Jetty

Chapter 1
Night lay thick over the jetty. Elsa stopped where the lantern had gone out.

“Can you hear the waves?” whispered Elsa.

“All I can hear is that someone is waiting,” said Aron.

Chapter 2
They did not go home. The wind caught the door and Aron laughed, short and unsure.

“Stay,” begged Elsa. “Just until the light comes back.”
"""

SAMPLES = {
    "sv": {"title": SAMPLE_TITLE, "text": SAMPLE_TEXT, "source": "exempel"},
    "en": {"title": SAMPLE_TITLE_EN, "text": SAMPLE_TEXT_EN, "source": "exempel-en"},
}
