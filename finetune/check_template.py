"""Check that the Modelfile TEMPLATE renders prompts the way training did.

    uv run --python 3.12 --no-project --with transformers --with jinja2 \
        python finetune/check_template.py

Training text comes from the model's Hugging Face chat template (what
`mlx_lm.lora` applies to our chat-format data). Ollama will use the TEMPLATE in
finetune/Modelfile instead. If the two differ, the tuned model sees prompts it
was not trained on and its accuracy drops without any error message.
"""

import re
import sys
from pathlib import Path

MODEL = "mlx-community/Meta-Llama-3.1-8B-Instruct-4bit"
MODELFILE = Path(__file__).with_name("Modelfile")
PROMPT, RESPONSE = "PROMPT_TEXT", "SELECT 1"


def modelfile_template(text: str) -> str:
    match = re.search(r'TEMPLATE """(.*?)"""', text, re.DOTALL)
    if not match:
        raise SystemExit("no TEMPLATE found in Modelfile")
    return match.group(1)


def render_ollama(template: str) -> str:
    """Fill the Modelfile template the way Ollama does for one finished turn."""
    return template.replace("{{ .Prompt }}", PROMPT).replace("{{ .Response }}", RESPONSE)


def main() -> int:
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(MODEL)
    trained = tokenizer.apply_chat_template(
        [{"role": "user", "content": PROMPT}, {"role": "assistant", "content": RESPONSE}],
        tokenize=False,
    )
    trained = trained.removeprefix("<|begin_of_text|>")  # Ollama adds the BOS token itself
    served = render_ollama(modelfile_template(MODELFILE.read_text()))
    print("--- training text ---\n" + trained + "\n--- Ollama text ---\n" + served)
    if trained.strip() == served.strip():
        print("\nOK: the Modelfile template matches training.")
        return 0
    print("\nMISMATCH: update TEMPLATE in finetune/Modelfile to match the training text.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
