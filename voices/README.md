# Voices that come with the app

These two voice models are **not** covered by the app's MIT license. Each has its own terms. They are unchanged copies from [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices).

| File | Voice | License | Source and credit |
| --- | --- | --- | --- |
| `sv_SE-nst-medium.onnx` | Nst, Swedish | [CC0](https://creativecommons.org/publicdomain/zero/1.0/) | Trained by KBLab at the National Library of Sweden on NST's Swedish speech data from [Språkbanken, National Library of Norway](https://www.nb.no/sprakbanken/en/resource-catalogue/oai-nb-no-sbr-17/). |
| `en_GB-alba-medium.onnx` | Alba, British English | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | From the Alba speech data, University of Edinburgh, [datashare 10283/3270](https://datashare.ed.ac.uk/handle/10283/3270). Finetuned from a Hi-Fi TTS voice (reader Cori Samuel). |

If you pass Alba or recordings made with her on to others, keep this credit.

More voices: **Download backup voices** in the app's settings, or `python -m skald.cli download-voices`.
