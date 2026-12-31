package main

import (
	"io"
	"net/http"
	"strings"

	"github.com/gocolly/colly/v2"
	"github.com/mstuart/blood-spider/benchmarks/field/golang/internal/batch"
)

// Provide each saved page directly to Colly, without a server or a socket.
type archive struct{ html string }

func (a *archive) RoundTrip(req *http.Request) (*http.Response, error) {
	return &http.Response{
		Request: req, StatusCode: http.StatusOK, Status: "200 OK",
		Header:        http.Header{"Content-Type": {"text/html; charset=utf-8"}},
		ContentLength: int64(len(a.html)),
		Body:          io.NopCloser(strings.NewReader(a.html)),
	}, nil
}

func main() {
	pages := &archive{}
	collector := colly.NewCollector(colly.AllowURLRevisit(), colly.IgnoreRobotsTxt())
	collector.WithTransport(pages)
	collector.Async = false
	var values []string
	collector.OnHTML("title", func(node *colly.HTMLElement) {
		values = append(values, node.Text)
	})
	batch.Run(func(html string) ([]string, error) {
		pages.html = html
		values = []string{}
		err := collector.Visit("https://archive.invalid/")
		return values, err
	})
}
