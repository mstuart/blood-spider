package main

import (
	"encoding/json"
	"github.com/PuerkitoBio/goquery"
	"os"
	"strconv"
	"strings"
	"time"
)

func main() {
	input, err := os.ReadFile(os.Args[1])
	if err != nil {
		panic(err)
	}
	html, mode := string(input), os.Args[2]
	count, err := strconv.Atoi(os.Args[3])
	if err != nil {
		panic(err)
	}
	out := json.NewEncoder(os.Stdout)
	for i := 0; i < count; i++ {
		start := time.Now()
		doc, err := goquery.NewDocumentFromReader(strings.NewReader(html))
		if err != nil {
			panic(err)
		}
		values := doc.Find("article.product a.title").Map(func(_ int, el *goquery.Selection) string {
			if mode == "text" {
				return el.Text()
			}
			return el.AttrOr("href", "")
		})
		ns := time.Since(start).Nanoseconds()
		if err := out.Encode([]any{ns, values}); err != nil {
			panic(err)
		}
	}
}
