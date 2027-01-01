// Serve one local HTML string per line using the pinned Go Readability parser.
package main

import (
	"bufio"
	"encoding/json"
	"io"
	"os"
	"strings"

	readability "codeberg.org/readeck/go-readability/v2"
)

type reply struct {
	OK   bool   `json:"ok"`
	Text string `json:"text"`
}

func serve(input io.Reader, output io.Writer) bool {
	in := bufio.NewScanner(input)
	in.Buffer(nil, 4*1024*1024+1)
	out := json.NewEncoder(output)
	out.SetEscapeHTML(false)
	for in.Scan() {
		var html string
		if json.Unmarshal(in.Bytes(), &html) != nil {
			return false
		}
		article, err := readability.FromReader(strings.NewReader(html), nil)
		if err != nil || article.Node == nil {
			return false
		}
		var text strings.Builder
		if article.RenderText(&text) != nil || out.Encode(reply{true, text.String()}) != nil {
			return false
		}
	}
	return in.Err() == nil
}

func main() {
	if !serve(os.Stdin, os.Stdout) {
		os.Exit(1)
	}
}
