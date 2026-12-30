// Run Readeck's default Readability parser on the numbered local HTML files.
package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"strings"
	"unicode/utf8"

	readability "codeberg.org/readeck/go-readability/v2"
)

const pages = 1018

type issues struct {
	Empty  []int          `json:"empty"`
	Errors map[int]string `json:"errors"`
}

func extract(html []byte) (text string, err error) {
	defer func() {
		if recover() != nil {
			text, err = "", fmt.Errorf("parser panic")
		}
	}()
	article, err := readability.FromReader(bytes.NewReader(html), nil)
	if err != nil || article.Node == nil {
		return "", err
	}
	var body strings.Builder
	if err := article.RenderText(&body); err != nil {
		return "", err
	}
	return body.String(), nil
}

func main() {
	if len(os.Args) != 3 {
		log.Fatal("usage: readability-go INPUT_DIRECTORY ISSUES_JSON > OUTPUT_JSON")
	}
	out := make([]string, pages)
	report := issues{Empty: []int{}, Errors: map[int]string{}}
	for i := range out {
		path := filepath.Join(os.Args[1], fmt.Sprintf("%d.html", i))
		data, err := os.ReadFile(path)
		if err != nil {
			log.Fatal(err)
		}
		if !utf8.Valid(data) {
			log.Fatalf("%s is not UTF-8", path)
		}
		out[i], err = extract(data)
		if err != nil {
			report.Errors[i] = err.Error()
		}
		if strings.TrimSpace(out[i]) == "" {
			report.Empty = append(report.Empty, i)
		}
	}
	data, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		log.Fatal(err)
	}
	if err := os.WriteFile(os.Args[2], append(data, '\n'), 0600); err != nil {
		log.Fatal(err)
	}
	if err := json.NewEncoder(os.Stdout).Encode(out); err != nil {
		log.Fatal(err)
	}
}
