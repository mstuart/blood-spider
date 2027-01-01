# Blood Spider 0.65.0

## Read a guide or service notice

Use `./spider article examples/pier-walk.html --text` to read a guide with a table between sections. Then run `./spider article examples/harbor-notice.html` to read a notice whose body sits inside a populated placeholder. Spider can recover both from saved HTML without executing scripts.

[Check the walking time and the detour before answering a question](https://github.com/mstuart/blood-spider/blob/v0.65.0/docs/agents.md#verify-a-fact-in-a-guide).

## Check what changed

On 330 previously studied articles, Spider recovered two stories and still missed six. One returned exactly the reference text by token sequence. The other included 65 extra words. The median paired time rose 10.2% against 0.64 on this group. Retained memory fell. Outputs on a separate set of 295 articles stayed the same.

[Compare the three article groups and two mixed-page samples](https://github.com/mstuart/blood-spider/blob/v0.65.0/benchmarks/regions/READERS65.md).
