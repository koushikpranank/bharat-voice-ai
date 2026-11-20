"""Independent local ASR diagnostic. It does not certify naturalness or speaker identity."""
import argparse
import asyncio
import json
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from apps.api.settings import Settings  # noqa: E402
from services.providers import WhisperSTT  # noqa: E402
from services.speech_input import RecognitionIssue  # noqa: E402


def normalized(text):
    return " ".join("".join(" " if unicodedata.category(char).startswith("P") else char
                            for char in unicodedata.normalize("NFC",text).casefold()).split())


def distance(first,second):
    previous = list(range(len(second)+1))
    for i,left in enumerate(first,1):
        current = [i]
        for j,right in enumerate(second,1):
            current.append(min(current[-1]+1,previous[j]+1,previous[j-1]+(left != right)))
        previous = current
    return previous[-1]


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    provider = WhisperSTT(Settings())
    results = []
    for case in json.loads(args.cases.read_text(encoding="utf-8")):
        expected = normalized(case["expected_text"])
        if not expected:
            raise ValueError("Each evaluation case needs nonempty expected text")
        try:
            prediction = await provider.transcribe(Path(case["audio"]).read_bytes(),case["language_code"])
            observed, status = normalized(prediction.text), "transcribed"
        except RecognitionIssue as issue:
            observed, status = "", issue.code
        chars, actual = expected.replace(" ",""), observed.replace(" ","")
        record = {"name":case["name"],"language_code":case["language_code"],"status":status,
                  "character_error_rate":distance(chars,actual)/len(chars),
                  "word_error_rate":distance(expected.split(),observed.split())/len(expected.split()),
                  "expected_characters":len(chars),"recognized_characters":len(actual)}
        results.append(record)
        print(json.dumps(record),flush=True)
    report = {"kind":"independent_ASR_proxy_not_human_voice_quality","recognizer":"local_faster_whisper",
              "normalization":"NFC_casefold_punctuation_removed_CER_excludes_spaces",
              "cases":results,"human_quality_validated":False,"identity_validated":False,
              "notes":"ASR can hallucinate or miss native spelling. Baseline recordings and native listening remain required."}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    asyncio.run(main())
