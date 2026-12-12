"""Training-data preparation for the LoRA run (ADR 0003)."""

import json

from eval import config
from eval.build_dataset import FILES
from finetune import check_template, prepare_data


def _records(name):
    path = config.DATASET_DIR / FILES[name]
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_chat_format_and_counts():
    built = prepare_data.build()
    assert len(built["train"]) == len(_records("train"))
    assert len(built["valid"]) == len(_records("validation"))
    for example in built["train"] + built["valid"]:
        user, assistant = example["messages"]
        assert user["role"] == "user" and assistant["role"] == "assistant"
        assert "Question:" in user["content"] and assistant["content"]


def test_targets_are_the_gold_sql_and_prompts_hold_the_question():
    by_question = {r["question"]: r["sql"] for r in _records("train")}
    for example in prepare_data.build()["train"]:
        user, assistant = example["messages"]
        question = user["content"].rsplit("Question: ", 1)[1].strip()
        assert by_question[question] == assistant["content"]


def test_test_sets_never_reach_the_training_files():
    forbidden = {r["question"] for n in ("test", "test_unseen") for r in _records(n)}
    built = prepare_data.build()
    for example in built["train"] + built["valid"]:
        question = example["messages"][0]["content"].rsplit("Question: ", 1)[1].strip()
        assert question not in forbidden


def test_today_varies_and_output_is_deterministic():
    first, second = prepare_data.build(), prepare_data.build()
    assert first == second
    dates = {ex["messages"][0]["content"].split("Today is ")[1][:10] for ex in first["train"]}
    assert len(dates) > 100


def test_the_modelfile_template_can_be_read_and_rendered():
    template = check_template.modelfile_template(check_template.MODELFILE.read_text())
    text = check_template.render_ollama(template)
    assert "PROMPT_TEXT" in text and "SELECT 1" in text
    assert text.count("<|eot_id|>") == 3  # system, user, assistant
    assert "{{" not in text
