package main

import (
	"encoding/json"
	"github.com/PuerkitoBio/goquery"
	"io"
	"net/http"
	"os"
	"strings"
)

func read(url string) string {
	client := http.Client{CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	r, err := client.Get(url)
	if err != nil {
		panic(err)
	}
	defer r.Body.Close()
	if r.StatusCode != 200 {
		panic("status")
	}
	data, err := io.ReadAll(r.Body)
	if err != nil {
		panic(err)
	}
	return string(data)
}

func parse(url string) *goquery.Document {
	doc, err := goquery.NewDocumentFromReader(strings.NewReader(read(url)))
	if err != nil {
		panic(err)
	}
	return doc
}

func main() {
	origin := os.Args[1]
	if !strings.HasPrefix(origin, "http://127.0.0.1:") {
		panic("expected loopback")
	}
	if read(origin+"/robots.txt") != "User-agent: *\nAllow: /\n" {
		panic("policy")
	}
	values := []string{}
	parse(origin + "/").Find("a[href]").Each(func(_ int, a *goquery.Selection) {
		path, _ := a.Attr("href")
		page := parse(origin + path)
		page.Find("article.product a.title").Each(func(_ int, el *goquery.Selection) {
			values = append(values, el.Text())
		})
	})
	if err := json.NewEncoder(os.Stdout).Encode(values); err != nil {
		panic(err)
	}
}
