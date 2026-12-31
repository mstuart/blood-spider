# Blood Spider 0.17.0

Use the same approved layouts for an entire stream of saved pages. The article reader also checks a small set of populated layout containers when its usual passes find no story.

## Check more than one approved layout

Record two to eight trusted examples and combine them with `spider learn`. Then run the following command from the repository root with the `layouts.json` file from the [worked example](https://github.com/mstuart/blood-spider/blob/v0.17.0/docs/memory.md).

```sh
python3 -c 'from pathlib import Path
import json
for name in ("second", "changed"):
    print(json.dumps(Path(f"examples/memory/{name}.html").read_text(encoding="utf-8")))' |
  ./spider batch extract --memory layouts.json --recover-at 88
```

The second reply contains price 14 for product A. Omit the threshold to review candidates first. Every page uses the same approved layouts, even if an earlier frame fails. The [client examples](https://github.com/mstuart/blood-spider/blob/v0.17.0/docs/integrations.md#use-several-approved-layouts) show the equivalent Python, JavaScript and Rust options. Use matching client and CLI versions.

## Review the article results

On [330 articles from 320 previously unscored domains](https://github.com/mstuart/blood-spider/tree/v0.17.0/benchmarks/reserved), Spider 0.16 and 0.15 scored 0.9225 mean word F1. Trafilatura 2.4 scored 0.9413. Both Spider builds missed ten articles.

After reviewing the misses, we added a bounded pass for pages where a container still carries a placeholder marker after the story loads. The [regression replay](https://github.com/mstuart/blood-spider/tree/v0.17.0/benchmarks/slots) recovered two stories. It scored 0.9284 with eight misses. The other 328 outputs stayed the same. These pages informed the change. The result cannot establish accuracy on new domains.
