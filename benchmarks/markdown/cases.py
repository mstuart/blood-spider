"""Synthetic documentation fragments and intended fence labels in document order."""

CASES = {
    "install": (["bash"], """
<h1>Install the package</h1>
<p>See the <a href="/guide">setup guide</a>.</p>
<pre><code class="language-bash">tool init --name demo
tool check</code></pre>
<table><tr><th>Option</th><th>Default</th></tr><tr><td>name</td><td>demo</td></tr></table>
"""),
    "python": (["python"], """
<h2>Reading <code>records</code></h2>
<pre><code class="hljs language-python">for row in rows:
    if row.count &lt; 3:
        print(row.name)
</code></pre>
<h3>Returns</h3>
<table><thead><tr><th>Field</th><th>Format</th></tr></thead>
<tbody><tr><td>name</td><td><a href="#text" title="Unicode string">text</a></td></tr>
<tr><td>count</td><td>integer</td></tr></tbody></table>
"""),
    "config": (["json"], """
<h2>Configuration &amp; defaults</h2>
<p>Open the <a href="/config?view=all&amp;lang=en">configuration page</a>.</p>
<pre><code class="lang-json">{
  "comment": "A &amp; B",
  "debug": false
}</code></pre>
<table><tr><th>Key</th><th>Type</th></tr><tr><td>debug</td><td>boolean</td></tr></table>
"""),
    "query": (["sql"], """
<h1>Queries</h1><h2>Find a product</h2>
<pre><code class="language-sql"><span class="kw">SELECT</span> product_id
FROM products
WHERE price &gt; 10;</code></pre>
<table><tr><th>Column</th><th>Type</th></tr><tr><td><code>product_id</code></td>
<td><a href="types.html#int">integer</a></td></tr></table>
"""),
    "headers": (["cpp"], """
<h2>C++ headers</h2><p>See <a href="https://example.org/ref/vector">vector</a>.</p>
<pre class="language-cpp"><code>#include &lt;vector&gt;
std::vector&lt;int&gt; items{1, 2};</code></pre>
<table><tr><th>Header</th><th>Required</th></tr><tr><td>&lt;vector&gt;</td><td>yes</td></tr></table>
"""),
    "readme": (["markdown"], """
<h2>Example README</h2>
<p>Follow the <a href="../format">format guide</a>.</p>
<pre><code class="language-markdown"># Usage

```sh
tool --help
```</code></pre>
<table><tr><th>File</th><th>Purpose</th></tr><tr><td>README.md</td><td>Overview</td></tr></table>
"""),
    "validation": (["typescript", "json"], """
<h1>Validation</h1><h2>Request</h2>
<pre><code class="language-typescript">const request = { id: 7 };</code></pre>
<h2>Response</h2>
<pre><code class="language-json">{"ok":true}</code></pre>
<p>Check the <a href="/request">request</a> and <a href="/response">response</a>.</p>
<table><tr><th>Result</th><th>Meaning</th></tr>
<tr><td>true</td><td>Valid</td></tr><tr><td>false</td><td>Invalid</td></tr></table>
"""),
    "patterns": (["javascript"], """
<h3>Matching file extensions</h3>
<pre><code class="language-javascript">const pattern = /html|md/;</code></pre>
<p>Read the <a href="/functions/test(pattern)">test function</a>.</p>
<table><tr><th>Pattern</th><th>Meaning</th></tr>
<tr><td><code>html|md</code></td><td>Match html or md</td></tr></table>
"""),
    "localization": (["yaml"], """
<h2>日本語の設定</h2><p><a href="/ja/guide">ガイド</a></p>
<pre class="language-yaml">locale: ja
title: "ようこそ"</pre>
<table><tr><th>言語</th><th>コード</th></tr><tr><td>日本語</td><td>ja</td></tr></table>
"""),
    "terminal": (["sh", ""], """
<h2>Build status</h2>
<pre><code class="language-sh">tool status</code></pre>
<pre>build    passed
tests    passed</pre>
<p>See <a href="#status">status codes</a>.</p>
<table><tr><th>Code</th><th>Outcome</th></tr><tr><td>0</td><td>Passed</td></tr></table>
"""),
    "guide": (["css"], """
<h2>Style guide</h2><h3>Colors</h3>
<pre><code class="language-css">.note {
  color: #234;
}</code></pre>
<table><tr><th>Selector</th><th>Use</th></tr><tr><td>.note</td><td>Advisories</td></tr></table>
<p>Visit <a href="/examples" title="Example pages">examples</a>.</p>
"""),
    "placeholders": (["ini"], """
<h3>Substitute the final #</h3>
<pre><code class="language-ini">[session]
label = run #</code></pre>
<p>Read <a href="/labels">label syntax</a>.</p>
<table><tr><th>Placeholder</th><th>Value</th></tr><tr><td>#</td><td>counter</td></tr></table>
"""),
}
