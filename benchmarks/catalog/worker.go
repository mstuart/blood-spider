package main

import (
	"encoding/json"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/PuerkitoBio/goquery"
	"github.com/andybalholm/cascadia"
)

func parse(html string) *goquery.Document {
	doc, err := goquery.NewDocumentFromReader(strings.NewReader(html))
	if err != nil {
		panic(err)
	}
	return doc
}

func main() {
	bytes, err := os.ReadFile(os.Args[1])
	if err != nil {
		panic(err)
	}
	html := string(bytes)
	var cached *goquery.Document
	if os.Args[2] == "reuse" {
		cached = parse(html)
	}
	count, err := strconv.Atoi(os.Args[3])
	if err != nil {
		panic(err)
	}
	selectors := []cascadia.Selector{}
	for _, css := range []string{"strong", "em", "div.score", "a", "img"} {
		selectors = append(selectors, cascadia.MustCompile("div.slider-item "+css))
	}
	enc := json.NewEncoder(os.Stdout)
	for i := 0; i < count; i++ {
		start := time.Now()
		doc := cached
		if doc == nil {
			doc = parse(html)
		}
		values := make([][]string, len(selectors))
		for j, selector := range selectors {
			values[j] = doc.FindMatcher(selector).Map(func(_ int, el *goquery.Selection) string {
				switch j {
				case 3:
					return el.AttrOr("href", "")
				case 4:
					return el.AttrOr("src", "")
				default:
					return el.Text()
				}
			})
		}
		ns := time.Since(start).Nanoseconds()
		if err := enc.Encode([]any{ns, values}); err != nil {
			panic(err)
		}
	}
}
