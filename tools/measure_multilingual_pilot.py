"""Measure the four approved technical fixtures, sequentially, without training labels."""

import argparse
import json
import unicodedata
from pathlib import Path

from pilot_languages import STATEMENTS
from run_native_pilot import execute
from services.api.benchmarks.phase11 import distance


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def speech_errors(reference, hypothesis):
    ref, hyp = normalize(reference), normalize(hypothesis)
    we = distance(ref.split(), hyp.split())
    ce = distance(ref, hyp)
    return dict(
        word_errors=we,
        reference_words=len(ref.split()),
        wer=we / len(ref.split()),
        character_errors=ce,
        reference_characters=len(ref),
        cer=ce / len(ref),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    root = args.output_directory.resolve()
    root.mkdir(exist_ok=False, parents=True)
    for language, text in STATEMENTS.items():
        for task in ("intake", "speech"):
            observation = execute(task, language)
            if task == "speech":
                observation["technical_reference"] = speech_errors(text, observation["transcript"])
            (root / f"{language}-{task}.json").write_text(
                json.dumps(observation, indent=2, ensure_ascii=False), "utf8"
            )
            print(language, task, round(observation["measurement"]["cold_process_ms"]), flush=True)


if __name__ == "__main__":
    main()
