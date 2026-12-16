package main

import (
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"crypto/tls"
	"crypto/x509"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"encoding/pem"
	"flag"
	"fmt"
	"io"
	"log"
	"math/big"
	"net"
	"os"
	"strconv"
	"strings"
	"sync"
	"time"
	"unicode"
)

func check(e error) {
	if e != nil {
		log.Fatal(e)
	}
}
func b64(b []byte) string  { return base64.RawURLEncoding.EncodeToString(b) }
func random(n int64) int64 { x, e := rand.Int(rand.Reader, big.NewInt(n)); check(e); return x.Int64() }

var secret string

func identity(rotate bool) tls.Certificate {
	if _, err := os.Stat("identity.pem"); os.IsNotExist(err) {
		k, e := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
		check(e)
		tmpl := &x509.Certificate{SerialNumber: big.NewInt(1), NotBefore: time.Now().Add(-time.Hour), NotAfter: time.Now().AddDate(10, 0, 0), KeyUsage: x509.KeyUsageDigitalSignature}
		der, e := x509.CreateCertificate(rand.Reader, tmpl, tmpl, &k.PublicKey, k)
		check(e)
		key, e := x509.MarshalECPrivateKey(k)
		check(e)
		check(os.WriteFile("identity.pem", append(pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: der}), pem.EncodeToMemory(&pem.Block{Type: "EC PRIVATE KEY", Bytes: key})...), 0600))
	}
	cert, e := tls.LoadX509KeyPair("identity.pem", "identity.pem")
	check(e)
	digest := sha256.Sum256(cert.Certificate[0])
	pin := b64(digest[:])
	raw, e := os.ReadFile("token.txt")
	if os.IsNotExist(e) || rotate {
		key := make([]byte, 32)
		rand.Read(key)
		raw = []byte(pin + "." + b64(key))
		check(os.WriteFile("token.txt", raw, 0600))
	} else {
		check(e)
	}
	if len(raw) != 87 || !strings.HasPrefix(string(raw), pin+".") {
		log.Fatal("Token mismatch")
	}
	secret = string(raw[44:])
	return cert
}

type room struct {
	id, pass, title string
	holds           map[string]string
	people          map[string]*peer
}
type peer struct {
	net.Conn
	out                 chan []byte
	done                chan struct{}
	name, ticket        string
	lastMetrics         time.Time
	lastSlow            time.Time
	cap                 int
	lagging, voice, mic bool
	r                   *room
	live, ready         bool
	watching            *peer
}

var rooms = map[string]*room{}
var mu sync.Mutex
var budget int

func limits() {
	total, voiceCost := 0, 0
	for _, r := range rooms {
		for _, v := range r.people {
			if v.mic {
				voiceCost += 52 * (len(r.people) - 1)
			}
			if v.watching != nil {
				total++
			}
		}
	}
	limit := 0
	if total > 0 && budget > 0 {
		limit = max(200, (budget-voiceCost)/total-110)
	}
	for _, r := range rooms {
		for _, v := range r.people {
			if v.live && v.cap != limit {
				v.cap = limit
				v.say("limit", limit)
			}
		}
	}
}
func (p *peer) listing() {
	rows := [][]any{}
	for _, r := range rooms {
		if len(r.people) == 0 {
			continue
		}
		n := 0
		for _, v := range r.people {
			if v.live {
				n++
			}
		}
		rows = append(rows, []any{r.id, r.title, len(r.people), n, r.pass != ""})
	}
	p.say("rooms", rows)
}
func (p *peer) enter(r *room, name string) {
	key := make([]byte, 24)
	rand.Read(key)
	p.ticket = b64(key)
	p.r = r
	p.name = name
	r.people[name] = p
	p.say("room", r.id, name, p.ticket, r.title)
	r.update()
}
func (p *peer) lost() {
	if p.r == nil {
		return
	}
	r, name, key := p.r, p.name, p.ticket
	r.holds[name] = key
	time.AfterFunc(75*time.Second, func() {
		mu.Lock()
		defer mu.Unlock()
		if r.holds[name] == key {
			delete(r.holds, name)
		}
		if len(r.people) == 0 && len(r.holds) == 0 && rooms[r.id] == r {
			delete(rooms, r.id)
		}
	})
	p.leave()
}

func (p *peer) queue(data []byte) {
	select {
	case p.out <- data:
	default:
		log.Print("control queue full")
		go p.Close()
	}
}
func (p *peer) say(args ...any) { v, _ := json.Marshal(args); p.queue(v) }
func (p *peer) write() {
	defer p.Close()
	for {
		select {
		case <-p.done:
			return
		case b := <-p.out:
			p.SetWriteDeadline(time.Now().Add(18 * time.Second))
			if binary.Write(p, binary.BigEndian, uint32(len(b))) != nil {
				return
			}
			if _, e := p.Write(b); e != nil {
				log.Print("write failed or timed out")
				return
			}
		}
	}
}
func (p *peer) read(limit uint32) ([]byte, error) {
	var n uint32
	e := binary.Read(p, binary.BigEndian, &n)
	if e != nil || n == 0 || n > limit {
		return nil, io.ErrUnexpectedEOF
	}
	buf := make([]byte, n)
	_, e = io.ReadFull(p, buf)
	return buf, e
}
func (r *room) update() {
	defer limits()
	if len(r.people) == 0 {
		if len(r.holds) == 0 {
			delete(rooms, r.id)
		}
		return
	}
	mics := map[string]bool{}
	list := map[string]bool{}
	for name, c := range r.people {
		list[name] = c.live
		mics[name] = c.mic
	}
	for _, c := range r.people {
		if c.watching != nil && !c.watching.live {
			c.watching = nil
			c.say("ended")
		}
		count := 0
		for _, v := range r.people {
			if v.watching == c {
				count++
			}
		}
		c.say("people", list, count, mics)
	}
}
func (p *peer) leave() {
	if r := p.r; r != nil {
		delete(r.people, p.name)
		p.r = nil
		p.mic = false
		p.voice = false
		p.cap = 0
		p.lagging = false
		p.live = false
		p.watching = nil
		r.update()
	}
}
func (p *peer) command(b []byte) {
	mu.Lock()
	defer mu.Unlock()
	if b[0] == 2 {
		if !p.mic || p.r == nil || len(b) < 3 || len(b) > 1024 {
			return
		}
		pkt := append([]byte{2, byte(len(p.name))}, []byte(p.name)...)
		pkt = append(pkt, b[1:]...)
		for _, v := range p.r.people {
			if v != p && v.voice && len(v.out) < 9 {
				v.queue(pkt)
			}
		}
		return
	}
	if b[0] < 2 {
		if !p.live || len(b) < 3 {
			return
		}
		for _, v := range p.r.people {
			if v.watching == p && v.lagging && len(v.out) <= 1 {
				v.lagging = false
				p.say("refresh")
			}
			if v.watching == p && (b[0] == 1 || v.ready) {
				if len(v.out) >= 10 {
					v.ready = false
					v.lagging = true
					if time.Since(p.lastSlow) > 4*time.Second {
						p.lastSlow = time.Now()
						p.say("slow")
						log.Print("slow viewer, requesting lower bitrate")
					}
					continue
				}
				v.ready = true
				v.lagging = false
				v.queue(b)
			}
		}
		return
	}
	var m []string
	if len(b) > 1024 || json.Unmarshal(b, &m) != nil || len(m) == 0 {
		return
	}
	if m[0] == "ping" {
		p.say("pong")
		return
	}
	if p.r == nil {
		if m[0] == "list" {
			p.listing()
			return
		}
		if m[0] == "resume" && len(m) == 4 {
			r := rooms[m[1]]
			name, key := m[2], m[3]
			if r != nil && len(key) == 32 {
				old := r.people[name]
				if old != nil && old.ticket == key {
					old.r = nil
					old.live = false
					old.watching = nil
					go old.Close()
					for _, v := range r.people {
						if v.watching == old {
							v.watching = nil
							v.say("ended")
						}
					}
				} else if r.holds[name] != key {
					p.say("expired")
					return
				}
				delete(r.holds, name)
				p.enter(r, name)
				return
			}
			p.say("expired")
			return
		}
		if (len(m) != 4 && len(m) != 5) || (m[0] != "create" && m[0] != "join") {
			return
		}
		name, id, pass := strings.TrimSpace(m[1]), m[2], m[3]
		if name == "" || len([]rune(name)) > 20 || strings.IndexFunc(name, unicode.IsControl) >= 0 || len(pass) > 128 {
			p.say("error", "请检查昵称或密码长度")
			return
		}
		r := rooms[id]
		if m[0] == "create" {
			for {
				id = fmt.Sprint(100000 + random(900000))
				if rooms[id] == nil {
					break
				}
			}
			title := name + " 的房间"
			if len(m) == 5 && strings.TrimSpace(m[4]) != "" && len([]rune(m[4])) <= 26 && strings.IndexFunc(m[4], unicode.IsControl) < 0 {
				title = strings.TrimSpace(m[4])
			}
			r = &room{id: id, pass: pass, title: title, people: map[string]*peer{}, holds: map[string]string{}}
			rooms[id] = r
		} else if r == nil || subtle.ConstantTimeCompare([]byte(pass), []byte(r.pass)) != 1 {
			p.say("error", "房间号或密码错误")
			return
		}
		if len(r.people)+len(r.holds) >= 8 || r.holds[name] != "" || r.people[name] != nil {
			p.say("error", "房间已满或昵称已被使用")
			return
		}
		p.enter(r, name)
		return
	}
	switch m[0] {
	case "viewer":
		if len(m) != 6 || p.watching == nil || p.watching.name != m[1] || time.Since(p.lastMetrics) < 650*time.Millisecond {
			return
		}
		values := [4]int{}
		for i, upper := range []int{360, 150000, 60000, 120000} {
			val, e := strconv.Atoi(m[i+2])
			if e != nil || val > upper || val < 0 && !(i == 3 && val == -1) {
				return
			}
			values[i] = val
		}
		p.lastMetrics = time.Now()
		if len(p.watching.out) < 8 {
			p.watching.say("viewer", p.name, values[0], values[1], values[2], values[3])
		}
	case "voice":
		p.voice = true
	case "mic":
		if len(m) == 2 && p.voice {
			p.mic = m[1] == "on"
			p.r.update()
		}
	case "leave":
		p.leave()
		p.say("left")
	case "start":
		p.live = true
		p.r.update()
	case "stop":
		p.live = false
		p.r.update()
	case "watch":
		if len(m) != 2 {
			return
		}
		v := p.r.people[m[1]]
		if m[1] != "" && (v == nil || v == p || !v.live) {
			p.say("ended")
			p.watching = nil
			p.r.update()
			return
		}
		p.watching = v
		p.ready = false
		p.lagging = false
		if v != nil {
			v.say("refresh")
		}
		p.r.update()
	}
}
func serve(c net.Conn) {
	if t, ok := c.(*tls.Conn); ok {
		if tcp, ok := t.NetConn().(*net.TCPConn); ok {
			tcp.SetWriteBuffer(160 * 1024)
		}
	}
	p := &peer{Conn: c, out: make(chan []byte, 32), done: make(chan struct{})}
	defer func() { mu.Lock(); p.lost(); mu.Unlock(); close(p.done); c.Close() }()
	c.SetDeadline(time.Now().Add(8 * time.Second))
	key, e := p.read(64)
	if e != nil || subtle.ConstantTimeCompare(key, []byte(secret)) != 1 {
		return
	}
	c.SetDeadline(time.Time{})
	go p.write()
	p.say("ready", "rooms-4")
	var tick int64
	var volume, frames int
	for {
		c.SetReadDeadline(time.Now().Add(48 * time.Second))
		b, e := p.read(2 << 20)
		if e != nil {
			return
		}
		now := time.Now().Unix()
		if now != tick {
			volume = 0
			frames = 0
			tick = now
		}
		volume += len(b)
		frames++
		if volume > 10<<20 || frames > 140 {
			log.Print("input rate limit")
			return
		}
		p.command(b)
	}
}
func main() {
	flag.IntVar(&budget, "budget", 0, "aggregate media budget in kbps, 0 unlimited")
	port := flag.Int("port", 28600, "TCP port")
	rotate := flag.Bool("rotate", false, "replace server token and exit")
	dir := flag.String("data", ".", "private data directory")
	flag.Parse()
	check(os.MkdirAll(*dir, 0700))
	check(os.Chdir(*dir))
	cert := identity(*rotate)
	if *rotate {
		return
	}
	l, e := tls.Listen("tcp", fmt.Sprintf(":%d", *port), &tls.Config{Certificates: []tls.Certificate{cert}, MinVersion: tls.VersionTLS13})
	check(e)
	log.Println("CuCl Live listening on", l.Addr(), "Token: token.txt")
	slots := make(chan struct{}, 64)
	for {
		c, e := l.Accept()
		if e != nil {
			log.Fatal(e)
		}
		select {
		case slots <- struct{}{}:
			go func() { defer func() { <-slots }(); serve(c) }()
		default:
			c.Close()
		}
	}
}
