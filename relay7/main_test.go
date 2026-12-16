package main

import (
	"encoding/json"
	"testing"
	"time"
)

func TestFeedback(t *testing.T) {
	r := &room{id: "123456", people: map[string]*peer{}, holds: map[string]string{}}
	a := &peer{name: "host", r: r, live: true, out: make(chan []byte, 10)}
	b := &peer{name: "viewer", r: r, watching: a, out: make(chan []byte, 10)}
	r.people[a.name] = a
	r.people[b.name] = b
	post := func(name, fps string) {
		data, _ := json.Marshal([]string{"viewer", name, fps, "2000", "470", "31"})
		b.command(data)
	}
	post("other", "40")
	post(a.name, "-1")
	if len(a.out) != 0 {
		t.Fatal("wrong target or invalid FPS forwarded")
	}
	post(a.name, "59")
	select {
	case v := <-a.out:
		if string(v) != `["viewer","viewer",59,2000,470,31]` {
			t.Fatal(string(v))
		}
	case <-time.After(time.Second):
		t.Fatal("no metrics")
	}
	post(a.name, "60")
	if len(a.out) != 0 {
		t.Fatal("rate limit")
	}
	b.watching = nil
	b.lastMetrics = time.Time{}
	post(a.name, "60")
	if len(a.out) != 0 {
		t.Fatal("unsubscribed")
	}
}
