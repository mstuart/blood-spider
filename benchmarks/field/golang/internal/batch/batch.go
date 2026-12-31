package batch

import (
	"bufio"
	"encoding/json"
	"log"
	"os"
	"strings"
)

type reply struct {
	OK     bool     `json:"ok"`
	Values []string `json:"values"`
}

// Run the same UTF-8 input and output framing for both Go readers.
func Run(selectTitles func(string) ([]string, error)) {
	in := bufio.NewScanner(os.Stdin)
	in.Buffer(make([]byte, 64*1024), 4*1024*1024+2)
	out := bufio.NewWriter(os.Stdout)
	enc := json.NewEncoder(out)
	enc.SetEscapeHTML(false)
	for in.Scan() {
		var html string
		if err := json.Unmarshal(in.Bytes(), &html); err != nil {
			log.Fatal(err)
		}
		values, err := selectTitles(html)
		if err != nil {
			log.Fatal(err)
		}
		for i, value := range values {
			values[i] = strings.Join(strings.Fields(value), " ")
		}
		if err := enc.Encode(reply{true, values}); err != nil {
			log.Fatal(err)
		}
	}
	if err := in.Err(); err != nil {
		log.Fatal(err)
	}
	if err := out.Flush(); err != nil {
		log.Fatal(err)
	}
}
