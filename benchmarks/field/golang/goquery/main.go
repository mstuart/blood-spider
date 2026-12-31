package main

import (
	"strings"

	"github.com/PuerkitoBio/goquery"
	"github.com/andybalholm/cascadia"
	"github.com/mstuart/blood-spider/benchmarks/field/golang/internal/batch"
)

func main() {
	selector := cascadia.MustCompile("title")
	batch.Run(func(html string) ([]string, error) {
		doc, err := goquery.NewDocumentFromReader(strings.NewReader(html))
		if err != nil {
			return nil, err
		}
		values := []string{}
		doc.FindMatcher(selector).Each(func(_ int, node *goquery.Selection) {
			values = append(values, node.Text())
		})
		return values, nil
	})
}
