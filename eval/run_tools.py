"""Score Ask Llama's Fixed tools mode on eval/tool_questions.py.

    uv run python -m eval.run_tools --label tools-base

Needs Ollama running with the base model pulled. For each question the model
is asked, exactly as the app asks it, to pick one tool and its arguments. The
tool call is then run on the three seeded databases and compared with the
gold call:

- correct:         same tool, and the same results on all three databases
- wrong_tool:      a different tool from the gold one
- wrong_arguments: the right tool, but different results (wrong dates, title,
                   medium, or count)
- unrunnable:      not JSON, not an object with "tool" and "arguments", an
                   unknown tool, or arguments the tool cannot accept

Results go to eval/results/<label>.json and .md (gitignored).
"""

import argparse
import json
import sqlite3
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

from eval import config, generator
from eval.tool_questions import QUESTIONS
from src import ask_llama_tools

CORRECT, WRONG_TOOL, WRONG_ARGUMENTS, UNRUNNABLE = (
    "correct",
    "wrong_tool",
    "wrong_arguments",
    "unrunnable",
)
HOURS_TOLERANCE = 0.05  # three minutes


def build_connections(directory: Path) -> dict[int, sqlite3.Connection]:
    connections = {}
    for seed in config.SEEDS:
        path = directory / f"seed_{seed}.db"
        generator.build_database(seed, path)
        connections[seed] = sqlite3.connect(path)
    return connections


def results_match(a, b) -> bool:
    """Compare two tool results (numbers, labels, lists, tuples, None)."""
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= HOURS_TOLERANCE
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(results_match(x, y) for x, y in zip(a, b))
    return a == b


def run_tool(connections, tool: str, arguments: dict) -> dict[int, object]:
    return {
        seed: ask_llama_tools.TOOLS[tool](connection, **arguments)
        for seed, connection in connections.items()
    }


def parse_tool_call(raw: str):
    """Return (tool, arguments), or raise ValueError with the reason."""
    try:
        call = json.loads(raw)
    except (TypeError, ValueError) as error:
        raise ValueError(f"not valid JSON ({error})") from error
    if not isinstance(call, dict) or "tool" not in call or "arguments" not in call:
        raise ValueError('JSON is not an object with "tool" and "arguments"')
    if call["tool"] not in ask_llama_tools.TOOLS:
        raise ValueError(f"unknown tool {call['tool']!r}")
    if not isinstance(call["arguments"], dict):
        raise ValueError('"arguments" is not an object')
    return call["tool"], call["arguments"]


def evaluate(entry, raw_reply: str, connections) -> dict:
    number, gold_tool, question, gold_arguments = entry
    result = {
        "number": number,
        "category": gold_tool,
        "question": question,
        "response": raw_reply,
        "gold_tool": gold_tool,
        "gold_arguments": gold_arguments,
    }
    try:
        tool, arguments = parse_tool_call(raw_reply)
        got = run_tool(connections, tool, arguments)
    except (ValueError, TypeError, sqlite3.Error) as error:
        # TypeError: the model gave arguments the tool does not accept.
        result.update(outcome=UNRUNNABLE, detail=str(error), tool=None)
        return result

    result.update(tool=tool, arguments=arguments)
    if tool != gold_tool:
        result["outcome"] = WRONG_TOOL
        return result
    gold = run_tool(connections, gold_tool, gold_arguments)
    same = all(results_match(got[seed], gold[seed]) for seed in connections)
    result["outcome"] = CORRECT if same else WRONG_ARGUMENTS
    if not same:
        result["detail"] = {
            str(seed): {"got": got[seed], "gold": gold[seed]} for seed in connections
        }
    return result


def summarize(results: list[dict]) -> dict:
    total = len(results)
    counts = Counter(r["outcome"] for r in results)
    right_tool = sum(1 for r in results if r.get("tool") == r["gold_tool"])
    by_tool = defaultdict(lambda: [0, 0])
    for r in results:
        by_tool[r["category"]][1] += 1
        by_tool[r["category"]][0] += r["outcome"] == CORRECT
    return {
        "questions": total,
        "accuracy": counts[CORRECT] / total,
        "tool_accuracy": right_tool / total,
        "outcomes": dict(counts),
        "by_tool": {tool: tuple(v) for tool, v in by_tool.items()},
    }


def render_markdown(label: str, meta: dict, results: list[dict]) -> str:
    s = summarize(results)
    lines = [
        f"### {label}",
        "",
        f"- Model: `{meta['model']}`; temperature 0; pinned today {config.PINNED_TODAY}",
        f"- Correct (right tool and same results): **{sum(r['outcome'] == CORRECT for r in results)}"
        f"/{s['questions']} ({s['accuracy']:.1%})**",
        f"- Right tool: {s['tool_accuracy']:.1%}",
        "- Outcomes: " + ", ".join(f"{k} {v}" for k, v in sorted(s["outcomes"].items())),
        "",
        "| Tool | Correct |",
        "|---|---|",
    ]
    lines += [f"| {tool} | {ok}/{n} |" for tool, (ok, n) in s["by_tool"].items()]
    lines += ["", "| Q | Outcome | Question | Model's call |", "|---|---|---|---|"]
    for r in results:
        call = f"{r.get('tool')}({r.get('arguments')})" if r.get("tool") else r.get("detail", "")
        lines.append(f"| {r['number']} | {r['outcome']} | {r['question']} | {call} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    import dspy

    from src import ask_llama
    from src import prompt_optimization as po

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--label", required=True)
    parser.add_argument("--model", default=po.OLLAMA_MODEL)
    parser.add_argument("--api-base", default=po.OLLAMA_API_BASE)
    parser.add_argument("--only", help="comma-separated question numbers")
    parser.add_argument(
        "--max-tokens", type=int, default=512,
        help="cap on tokens per reply; a tool call is about 60, so this only stops runaway output",
    )
    parser.add_argument("--timeout", type=int, default=120, help="seconds per model call")
    parser.add_argument("--out-dir", default=str(Path(__file__).parent / "results"))
    args = parser.parse_args()

    lm = dspy.LM(
        f"openai/{args.model}",
        api_base=args.api_base,
        api_key="ollama",
        temperature=po.OLLAMA_TEMPERATURE,
        max_tokens=args.max_tokens,
        timeout=args.timeout,
        num_retries=0,
    )
    dspy.configure(lm=lm, adapter=dspy.ChatAdapter())
    selector = ask_llama.AskLlamaToolSelector()

    only = {int(n) for n in args.only.split(",")} if args.only else None
    entries = [e for e in QUESTIONS if only is None or e[0] in only]

    results = []
    with tempfile.TemporaryDirectory() as directory:
        connections = build_connections(Path(directory))
        try:
            for entry in entries:
                started = time.monotonic()
                try:
                    prediction = selector(
                        today=config.PINNED_TODAY.isoformat(), question=entry[2]
                    )
                    reply = prediction.tool_call_json
                except Exception as error:  # noqa: BLE001 - timeout, connection, parse
                    reply = f"(no reply: {type(error).__name__}: {error})"
                result = evaluate(entry, reply, connections)
                results.append(result)
                shown = " ".join(str(reply).split())[:90]
                print(
                    f"Q{entry[0]}: {result['outcome']} "
                    f"({time.monotonic() - started:.0f}s) {shown}",
                    flush=True,
                )
        except KeyboardInterrupt:
            print(f"\nStopped after {len(results)} questions; saving what ran.")
    if not results:
        return

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    meta = {"model": args.model, "label": args.label}
    (out / f"{args.label}.json").write_text(
        json.dumps({"meta": meta, "summary": summarize(results), "results": results},
                   ensure_ascii=False, indent=2, default=str)
    )
    markdown = render_markdown(args.label, meta, results)
    (out / f"{args.label}.md").write_text(markdown)
    print("\n" + markdown)


if __name__ == "__main__":
    main()
