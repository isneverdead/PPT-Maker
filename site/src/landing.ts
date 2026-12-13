// Landing page for ppt.stepphanie.com. Same design language as stepphanie.com:
// paper background, ink text, one blue, Outfit display / Geist text / Geist Mono labels.

export interface LandingData {
  repo: string;
  branch: string;
  host: string;
  prompt: string;
  version: string | null;
  stars: number | null;
}

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

const ARROW = `<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="M7 17 17 7M9 7h8v8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const DOWN = `<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M12 5v14M6 13l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const COPY = `<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>`;
const STAR = `<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="m12 3.6 2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z" fill="currentColor"/></svg>`;
const GH = `<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M12 2a10 10 0 0 0-3.16 19.49c.5.09.68-.22.68-.48v-1.7c-2.78.6-3.37-1.34-3.37-1.34-.45-1.16-1.11-1.47-1.11-1.47-.91-.62.07-.6.07-.6 1 .07 1.53 1.03 1.53 1.03.9 1.52 2.34 1.08 2.91.83.09-.65.35-1.09.63-1.34-2.22-.25-4.55-1.11-4.55-4.94 0-1.09.39-1.98 1.03-2.68-.1-.25-.45-1.27.1-2.64 0 0 .84-.27 2.75 1.02a9.6 9.6 0 0 1 5 0c1.91-1.29 2.75-1.02 2.75-1.02.55 1.37.2 2.39.1 2.64.64.7 1.03 1.59 1.03 2.68 0 3.84-2.34 4.69-4.57 4.94.36.31.68.92.68 1.85v2.75c0 .27.18.58.69.48A10 10 0 0 0 12 2Z"/></svg>`;

// a slide in miniature, drawn in HTML so it stays crisp at any size
function mini(kind: string, label = ""): string {
  const head = `<i class="m-t"></i>`;
  const body: Record<string, string> = {
    cover: `<div class="m-cover"><i class="m-k"></i><i class="m-h"></i><i class="m-h s"></i></div>`,
    chart: `${head}<div class="m-bars"><i style="height:42%"></i><i style="height:58%"></i><i style="height:51%"></i><i style="height:77%"></i><i style="height:66%"></i><i style="height:92%"></i></div>`,
    stats: `${head}<div class="m-stats"><b>+32%</b><b>4,2M</b><b>1.200</b></div>`,
    cards: `${head}<div class="m-cards"><i></i><i></i><i></i></div>`,
    split: `${head}<div class="m-split"><div><i></i><i></i><i class="s"></i></div><span></span></div>`,
    flow: `${head}<div class="m-flow"><i></i><i></i><i></i><i></i></div>`,
  };
  return `<div class="mini mini-${kind}" aria-hidden="true">${body[kind] || head}${label ? `<em>${label}</em>` : ""}</div>`;
}

export function landing(d: LandingData): string {
  const gh = `https://github.com/${d.repo}`;
  const ver = d.version ? `v${esc(d.version)}` : "";
  // a tiny count reads as social proof against us, so show it only once it says something
  const stars = d.stars !== null && d.stars >= 10 ? d.stars.toLocaleString("id-ID") : null;
  const curl = `curl -fsSL ${d.host}/install.sh | bash`;
  const ps = `irm ${d.host}/install.ps1 | iex`;
  const marquee = ["PDF", "Word", "Excel", "PowerPoint lama", "Gambar", "Screenshot", "Video", "Audio", "YouTube", "Halaman web", "CSV", "Catatan"]
    .map((t) => `<span>${t}</span><span class="dot">/</span>`).join("");

  return `<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PPT-Maker: dari file apa saja jadi presentasi siap tampil</title>
<meta name="description" content="Skill AI untuk Claude Code, Codex, dan Antigravity. Kirim dokumen, gambar, video, atau link, lalu terima file PowerPoint yang sudah didesain. Dibuat oleh Fariz Akbar Shalahhuddin.">
<meta name="author" content="Fariz Akbar Shalahhuddin">
<meta property="og:title" content="PPT-Maker">
<meta property="og:description" content="Dari file apa saja jadi presentasi siap tampil, dengan satu prompt.">
<meta property="og:url" content="${d.host}">
<meta name="theme-color" content="#f2f4f6">
<link rel="icon" href="data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#0b1722"/><rect x="7" y="9" width="18" height="12" rx="2" fill="none" stroke="#fff" stroke-width="2"/><path d="M16 21v4M11 25h10" stroke="#fff" stroke-width="2" stroke-linecap="round"/><rect x="10" y="15" width="3" height="3" fill="#2873c8"/><rect x="15" y="13" width="3" height="5" fill="#2873c8"/><rect x="20" y="12" width="2" height="6" fill="#2873c8"/></svg>')}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&family=Outfit:wght@500;600;700&display=swap" rel="stylesheet">
<style>
:root{--paper:#f2f4f6;--white:#fff;--ink:#0b1722;--ink-2:#364452;--muted:#5d6a77;--line:#d9dee3;--blue:#1d5fa8;--blue-2:#2873c8;--blue-soft:#e4edf8;--navy:#12273a;
--ease:cubic-bezier(.16,1,.3,1);--pad:clamp(18px,4.2vw,64px);--display:"Outfit","Geist",system-ui,sans-serif;--mono:"Geist Mono",ui-monospace,Menlo,monospace}
*{box-sizing:border-box}
html{scroll-behavior:smooth;-webkit-text-size-adjust:100%}
body{margin:0;overflow-x:clip;background:var(--paper);color:var(--ink);font:16px/1.55 "Geist",system-ui,sans-serif;-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
a{color:inherit}
::selection{background:var(--blue);color:#fff}
.wrap{max-width:1320px;margin:0 auto;padding:0 var(--pad)}
.label{font:500 12.5px/1 var(--mono);letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.label b{color:var(--blue);font-weight:500}

/* header */
header{position:sticky;top:0;z-index:20;background:color-mix(in srgb,var(--paper) 82%,transparent);backdrop-filter:saturate(1.4) blur(14px);-webkit-backdrop-filter:saturate(1.4) blur(14px);border-bottom:1px solid transparent;transition:border-color .3s}
header.scrolled{border-bottom-color:var(--line)}
.bar{display:flex;align-items:center;justify-content:space-between;height:76px}
.brand{display:flex;align-items:center;gap:10px;text-decoration:none;font:600 19px/1 var(--display);letter-spacing:-.02em}
.brand .mark{width:30px;height:30px;border-radius:8px;background:var(--ink);display:grid;place-items:center}
.brand .mark svg{display:block}
.brand em{font-style:normal;color:var(--blue)}
nav{display:flex;gap:30px;font-size:14px;font-weight:500;color:var(--ink-2)}
nav a{text-decoration:none;position:relative}
nav a::after{content:"";position:absolute;left:0;right:100%;bottom:-6px;height:1.5px;background:currentColor;transition:right .35s var(--ease)}
nav a:hover::after{right:0}
.pill{display:inline-flex;align-items:center;gap:12px;height:44px;padding:0 6px 0 20px;border-radius:999px;background:var(--blue);color:#fff;text-decoration:none;font:600 14px/1 "Geist",sans-serif;border:0;cursor:pointer;transition:background .25s,transform .25s var(--ease)}
.pill:hover{background:var(--blue-2)}
.pill .ic{width:32px;height:32px;border-radius:50%;background:#fff;color:var(--blue);display:grid;place-items:center;transition:transform .35s var(--ease)}
.pill:hover .ic{transform:rotate(45deg)}
.pill.ink{background:var(--ink)}.pill.ink .ic{color:var(--ink)}.pill.ink:hover{background:var(--navy)}
.pill.light{background:#fff;color:var(--ink)}.pill.light .ic{background:var(--blue);color:#fff}.pill.light:hover{background:#eef3fa}
.pill.big{height:56px;padding-left:24px;font-size:15px}.pill.big .ic{width:42px;height:42px}
.count{font:500 12.5px/1 var(--mono);padding:5px 8px;border-radius:999px;background:rgba(255,255,255,.18)}
.pill.light .count{background:var(--blue-soft);color:var(--blue)}

/* hero */
.hero{padding:clamp(40px,7vw,96px) 0 clamp(48px,6vw,80px);position:relative}
.hero .label{display:flex;align-items:center;gap:10px;margin-bottom:clamp(26px,3.4vw,44px)}
.hero .label::before{content:"";width:7px;height:7px;border-radius:50%;background:var(--blue);box-shadow:0 0 0 4px var(--blue-soft)}
h1{font:600 clamp(48px,9.4vw,132px)/.92 var(--display);letter-spacing:-.045em;margin:0;max-width:13ch}
h1 .line{display:block}
h1 .chip{display:inline-flex;vertical-align:middle;align-items:center;gap:.08em;height:.78em;padding:0 .14em;margin-right:.18em;border-radius:999px;background:var(--white);border:1px solid var(--line);transform:translateY(-.06em);position:relative;overflow:hidden}
h1 .chip .mini{font-size:.062em;width:15.5em;height:8.7em;flex:none;letter-spacing:0}
h1 .chip .mini + .mini{margin-left:-3.2em;transform:rotate(4deg) translateY(.4em);box-shadow:0 0 0 1px rgba(11,23,34,.09),0 10px 18px -10px rgba(11,23,34,.45)}
h1 .chip .mini:first-child{transform:rotate(-3deg)}
.hero-foot{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);gap:clamp(28px,5vw,80px);align-items:end;margin-top:clamp(40px,5vw,72px)}
.lead{font-size:clamp(17px,1.35vw,19px);line-height:1.55;color:var(--ink-2);max-width:46ch;margin:0 0 28px}
.lead strong{color:var(--ink);font-weight:600}
.cta-row{display:flex;flex-wrap:wrap;gap:12px;align-items:center}
.ghost{display:inline-flex;align-items:center;gap:10px;height:56px;padding:0 22px;border-radius:999px;border:1px solid var(--line);background:transparent;text-decoration:none;font:600 15px/1 "Geist",sans-serif;color:var(--ink);transition:border-color .25s,background .25s}
.ghost:hover{border-color:var(--ink);background:#fff}
.ghost .count{background:var(--blue-soft);color:var(--blue)}

/* prompt card */
.prompt{background:var(--white);border:1px solid var(--line);border-radius:22px;padding:8px;box-shadow:0 1px 0 rgba(11,23,34,.04),0 24px 48px -32px rgba(11,23,34,.25)}
.prompt-top{display:flex;flex-wrap:wrap;gap:10px;justify-content:space-between;align-items:center;padding:12px 14px 10px}
.prompt-top .label{white-space:nowrap}
.prompt-top .label{font-size:11.5px}
.tabs{display:flex;gap:2px;background:var(--paper);border-radius:999px;padding:3px}
.tabs button{font:500 12px/1 var(--mono);border:0;background:transparent;color:var(--muted);padding:8px 12px;border-radius:999px;cursor:pointer;letter-spacing:.02em;white-space:nowrap}
.tabs button[aria-selected=true]{background:#fff;color:var(--ink);box-shadow:0 1px 2px rgba(11,23,34,.08)}
.code{display:flex;gap:14px;align-items:flex-start;background:var(--ink);color:#e6edf3;border-radius:16px;padding:18px 18px 18px 20px;font:14px/1.6 var(--mono)}
.code code{flex:1;white-space:pre-wrap;overflow-wrap:anywhere}
#cmd{min-height:4.8em}
.code code .p{color:#6b8bb0;user-select:none}
.copy{flex:none;display:inline-flex;align-items:center;gap:7px;height:32px;padding:0 12px;border-radius:999px;border:1px solid rgba(255,255,255,.16);background:rgba(255,255,255,.06);color:#fff;font:500 12px/1 var(--mono);cursor:pointer;transition:background .2s}
.copy:hover{background:rgba(255,255,255,.14)}
.copy.done{background:#fff;color:var(--ink)}
.prompt-note{padding:12px 14px 8px;font-size:13px;color:var(--muted)}
.prompt-note a{color:var(--blue);text-decoration:none}
.prompt-note a:hover{text-decoration:underline}

.scroll-cue{position:absolute;right:var(--pad);top:clamp(40px,7vw,96px);width:104px;height:104px;display:grid;place-items:center;text-decoration:none}
.scroll-cue svg.ring{position:absolute;inset:0;animation:spin 18s linear infinite}
.scroll-cue .dot{width:44px;height:44px;border-radius:50%;background:var(--blue);color:#fff;display:grid;place-items:center}
@keyframes spin{to{transform:rotate(360deg)}}

/* marquee */
.marquee{border-top:1px solid var(--line);border-bottom:1px solid var(--line);overflow:hidden;padding:20px 0;background:var(--paper)}
.marquee .track{display:flex;gap:28px;width:max-content;animation:slide 38s linear infinite;font:500 clamp(18px,1.7vw,24px)/1 var(--display);letter-spacing:-.01em;color:var(--ink-2)}
.marquee .dot{color:var(--blue)}
@keyframes slide{to{transform:translateX(-50%)}}

section{padding:clamp(72px,9vw,140px) 0}
.statement p{font:500 clamp(28px,3.6vw,52px)/1.12 var(--display);letter-spacing:-.025em;margin:22px 0 0;max-width:24ch}
.statement p span{color:var(--muted)}

/* product shot */
.shot{margin-top:clamp(48px,6vw,88px);background:var(--white);border:1px solid var(--line);border-radius:28px;overflow:hidden;box-shadow:0 40px 80px -48px rgba(11,23,34,.35)}
.shot-top{display:flex;align-items:center;justify-content:space-between;padding:14px 20px;border-bottom:1px solid var(--line)}
.shot-top .dots{display:flex;gap:7px}.shot-top .dots i{width:11px;height:11px;border-radius:50%;background:var(--line)}
.shot-body{display:grid;grid-template-columns:minmax(0,.9fr) minmax(0,1.1fr)}
.chat{padding:clamp(20px,3vw,36px);border-right:1px solid var(--line);display:flex;flex-direction:column;gap:14px;font-size:14.5px}
.msg{max-width:92%;padding:12px 15px;border-radius:16px;line-height:1.5}
.msg.u{align-self:flex-end;background:var(--ink);color:#fff;border-bottom-right-radius:5px}
.msg.a{background:var(--paper);color:var(--ink-2);border-bottom-left-radius:5px}
.msg.a ol{margin:6px 0 0;padding-left:18px}.msg.a li{margin:2px 0}
.msg .file{display:inline-flex;align-items:center;gap:6px;font:500 12.5px/1 var(--mono);background:rgba(255,255,255,.14);padding:5px 8px;border-radius:6px;margin-top:8px}
.msg.done{background:var(--blue-soft);color:var(--ink)}
.msg.done b{font-family:var(--mono);font-weight:500;font-size:13px}
.deck{padding:clamp(20px,3vw,36px);background:linear-gradient(180deg,#fafbfc,#f4f6f8)}
.deck-head{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:16px}
.deck-head strong{font:600 15px/1.2 var(--display)}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.grid .mini{width:100%;aspect-ratio:16/9;font-size:clamp(10px,1.25vw,17px)}

/* the miniature slide */
.mini{position:relative;background:#fff;border-radius:.22em;box-shadow:0 0 0 1px rgba(11,23,34,.09),0 6px 14px -8px rgba(11,23,34,.3);padding:.5em .55em;display:flex;flex-direction:column;gap:.32em;overflow:hidden}
.mini i{display:block;border-radius:.06em}
.mini .m-t{width:46%;height:.3em;background:var(--ink)}
.mini em{position:absolute;left:.55em;bottom:.35em;font:500 .42em/1 var(--mono);font-style:normal;color:var(--muted)}
.mini-cover{background:var(--navy)}
.m-cover{margin:auto 0;display:flex;flex-direction:column;gap:.28em}
.m-cover .m-k{width:22%;height:.18em;background:var(--blue-2)}
.m-cover .m-h{width:70%;height:.42em;background:#fff}.m-cover .m-h.s{width:48%}
.m-bars{flex:1;display:flex;align-items:flex-end;gap:.26em;padding-bottom:.9em;border-bottom:1px solid var(--line)}
.m-bars i{flex:1;background:var(--blue)}.m-bars i:nth-child(2n){background:#9cbfe6}
.m-stats{flex:1;display:grid;grid-template-columns:repeat(3,1fr);gap:.3em;align-items:center}
.m-stats b{font:600 .62em/1 var(--display);color:var(--blue);letter-spacing:-.02em;border-top:.12em solid var(--blue);padding-top:.5em}
.m-stats b:nth-child(2){color:var(--ink);border-color:var(--ink)}
.m-cards{flex:1;display:grid;grid-template-columns:repeat(3,1fr);gap:.28em;padding-bottom:.9em}
.m-cards i{background:var(--blue-soft);border-radius:.12em}
.m-split{flex:1;display:grid;grid-template-columns:1fr 1fr;gap:.4em;padding-bottom:.9em}
.m-split div{display:flex;flex-direction:column;gap:.22em;padding-top:.1em}
.m-split div i{height:.16em;background:var(--ink-2);width:90%}.m-split div i.s{width:60%}
.m-split span{background:linear-gradient(135deg,#9cbfe6,var(--blue));border-radius:.12em}
.m-flow{flex:1;display:flex;gap:.2em;align-items:center;padding-bottom:.9em}
.m-flow i{flex:1;height:.8em;background:var(--blue);clip-path:polygon(0 0,82% 0,100% 50%,82% 100%,0 100%,18% 50%)}
.m-flow i:nth-child(2n){background:#9cbfe6}

/* capabilities list */
.list{margin-top:clamp(36px,4vw,56px);border-top:1px solid var(--line)}
.row{display:grid;grid-template-columns:80px minmax(0,1fr) minmax(0,1fr);gap:clamp(16px,3vw,48px);padding:clamp(26px,3vw,40px) 0;border-bottom:1px solid var(--line);align-items:baseline}
.row .n{font:500 12.5px/1 var(--mono);color:var(--blue);padding-top:.7em}
.row h3{font:600 clamp(30px,4.2vw,60px)/1 var(--display);letter-spacing:-.035em;margin:0}
.row p{margin:0;color:var(--ink-2);max-width:46ch}
.row p + p{margin-top:8px;color:var(--blue);font-size:14.5px}
.tags{display:flex;flex-wrap:wrap;gap:6px;margin-top:14px}
.tags span{font:500 12px/1 var(--mono);padding:7px 10px;border-radius:999px;border:1px solid var(--line);color:var(--ink-2);background:#fff}

/* steps */
.steps{margin-top:clamp(36px,4vw,56px);display:grid;gap:18px}
.step{position:sticky;top:96px;border-radius:28px;padding:clamp(26px,3.4vw,48px);min-height:clamp(240px,26vw,330px);display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:24px;border:1px solid var(--line);background:#fff}
.step:nth-child(2){top:112px;background:var(--blue);color:#fff;border-color:var(--blue)}
.step:nth-child(3){top:128px;background:var(--navy);color:#fff;border-color:var(--navy)}
.step:nth-child(4){top:144px}
.step .big{font:600 clamp(56px,7vw,104px)/.9 var(--display);letter-spacing:-.05em;color:var(--blue)}
.step:nth-child(2) .big,.step:nth-child(3) .big{color:#fff}
.step h3{font:600 clamp(24px,2.4vw,34px)/1.1 var(--display);letter-spacing:-.02em;margin:0 0 12px}
.step p{margin:0;color:var(--ink-2);max-width:40ch}
.step:nth-child(2) p,.step:nth-child(3) p{color:rgba(255,255,255,.78)}
.step .txt{align-self:end}

/* install */
.install{display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.2fr);gap:clamp(28px,5vw,80px);margin-top:clamp(36px,4vw,56px)}
.install h2,.cta h2,.statement h2{margin:0}
.req{margin:0;padding:0;list-style:none;border-top:1px solid var(--line)}
.req li{display:flex;justify-content:space-between;gap:16px;padding:16px 0;border-bottom:1px solid var(--line);font-size:15px}
.req li span:last-child{color:var(--muted);text-align:right}
.ways{display:grid;gap:12px}
.way{background:#fff;border:1px solid var(--line);border-radius:20px;padding:18px 18px 18px 22px}
.way .label{margin-bottom:12px;display:flex;justify-content:space-between}
.way .code{padding:14px 14px 14px 16px;font-size:13.5px}

/* cta */
.cta{padding-bottom:clamp(40px,5vw,72px)}
.cta-card{background:var(--blue);color:#fff;border-radius:32px;padding:clamp(32px,5vw,72px);display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,.7fr);gap:32px;align-items:end;position:relative;overflow:hidden}
.cta-card::after{content:"";position:absolute;right:-12%;top:-30%;width:58%;aspect-ratio:1;border-radius:50%;border:1px solid rgba(255,255,255,.16);box-shadow:0 0 0 60px rgba(255,255,255,.04),0 0 0 120px rgba(255,255,255,.03)}
.cta-card h2{font:600 clamp(40px,6vw,88px)/.95 var(--display);letter-spacing:-.045em}
.cta-card h2 span{color:rgba(255,255,255,.62);display:block}
.cta-card p{margin:22px 0 32px;color:rgba(255,255,255,.82);max-width:44ch;font-size:17px}
.cta-side{position:relative;z-index:1;display:grid;gap:16px;justify-items:start}
.cta-side .stat{font:600 clamp(56px,6vw,88px)/1 var(--display);letter-spacing:-.04em}
.cta-side .stat small{display:block;font:500 12.5px/1.4 var(--mono);letter-spacing:.06em;text-transform:uppercase;color:rgba(255,255,255,.7);margin-top:8px}
.cta-card > div{position:relative;z-index:1}

/* footer */
footer{padding:32px 0 0;overflow:hidden}
.foot{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr) auto;gap:24px;align-items:start;padding-bottom:28px;border-bottom:1px solid var(--line);font-size:14px;color:var(--ink-2)}
.author{display:flex;gap:14px;align-items:center}
.author .av{width:44px;height:44px;border-radius:50%;background:var(--ink);color:#fff;display:grid;place-items:center;font:600 15px/1 var(--display);letter-spacing:-.02em;flex:none}
.author strong{display:block;color:var(--ink);font-weight:600}
.author a{color:var(--blue);text-decoration:none}.author a:hover{text-decoration:underline}
.foot-links{display:flex;gap:22px;flex-wrap:wrap}
.foot-links a{text-decoration:none;border-bottom:1px solid var(--line);padding-bottom:2px}
.foot-links a:hover{border-color:var(--ink)}
.legal{font-size:13px;color:var(--muted);max-width:60ch}
.wordmark{font:700 calc((min(100vw,1320px) - 2 * var(--pad)) / 4.9)/.8 var(--display);letter-spacing:-.06em;margin:28px 0 -0.06em;white-space:nowrap;user-select:none;color:var(--ink)}
.wordmark em{font-style:normal;color:var(--blue)}

/* motion */
.reveal{opacity:0;transform:translateY(18px);transition:opacity .9s var(--ease),transform .9s var(--ease)}
.reveal.in{opacity:1;transform:none}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}.reveal{opacity:1;transform:none}html{scroll-behavior:auto}}

/* responsive */
@media (max-width:980px){
  nav{display:none}
  .hero-foot,.shot-body,.install,.cta-card,.foot{grid-template-columns:minmax(0,1fr)}
  .chat{border-right:0;border-bottom:1px solid var(--line)}
  .row{grid-template-columns:44px minmax(0,1fr)}.row .desc{grid-column:2}
  .step{grid-template-columns:1fr;position:relative;top:auto!important}
  .scroll-cue{display:none}
}
@media (max-width:560px){
  .bar{height:64px}.bar .pill span.t{display:none}.bar .pill{padding-left:6px;gap:0}
  .grid{grid-template-columns:repeat(2,1fr)}
  .tabs button{padding:7px 9px}
  .prompt-top{flex-wrap:wrap;gap:10px}
  h1 .chip{display:none}
  .cta-row .pill,.cta-row .ghost{width:100%;justify-content:space-between}
}
</style>
</head>
<body>
<header id="top">
  <div class="wrap bar">
    <a class="brand" href="#top" aria-label="PPT-Maker, ke atas">
      <span class="mark"><svg viewBox="0 0 32 32" width="18" height="18" aria-hidden="true"><rect x="5" y="7" width="22" height="15" rx="2" fill="none" stroke="#fff" stroke-width="2.4"/><rect x="9" y="14" width="3.4" height="4" fill="#5b9be0"/><rect x="14.3" y="11.5" width="3.4" height="6.5" fill="#5b9be0"/><rect x="19.6" y="10" width="3.4" height="8" fill="#5b9be0"/><path d="M16 22v4" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/></svg></span>
      <span><em>PPT</em>-Maker</span>
    </a>
    <nav aria-label="Navigasi utama">
      <a href="#kemampuan">Kemampuan</a>
      <a href="#cara">Cara kerja</a>
      <a href="${d.host}/designs">Desain</a>
      <a href="#instal">Instal</a>
      <a href="https://farizakbar.com" rel="author">Pembuat</a>
    </nav>
    <a class="pill ink" href="${gh}" rel="noopener"><span class="t">Star di GitHub</span>${stars !== null ? `<span class="count">${STAR.replace('width="14" height="14"', 'width="11" height="11" style="vertical-align:-1px;margin-right:4px"')}${stars}</span>` : ""}<span class="ic">${ARROW}</span></a>
  </div>
</header>

<main>
<section class="hero" style="padding-top:clamp(40px,7vw,96px)">
  <div class="wrap">
    <div class="label reveal">Agent skill${ver ? ` · ${ver}` : ""} · Claude Code · Codex · Antigravity</div>
    <h1 class="reveal">
      <span class="line">From any file</span>
      <span class="line"><span class="chip" aria-hidden="true">${mini("cover")}${mini("chart")}</span>to a finished</span>
      <span class="line">deck.</span>
    </h1>
    <a class="scroll-cue" href="#tentang" aria-label="Scroll ke penjelasan">
      <svg class="ring" viewBox="0 0 104 104" aria-hidden="true"><defs><path id="c" d="M52 52m-40 0a40 40 0 1 1 80 0a40 40 0 1 1-80 0"/></defs><text font-family="Geist Mono, monospace" font-size="10.4" letter-spacing="3.1" fill="#364452"><textPath href="#c">SCROLL TO EXPLORE · SCROLL TO EXPLORE ·</textPath></text></svg>
      <span class="dot">${DOWN}</span>
    </a>
    <div class="hero-foot">
      <div class="reveal">
        <p class="lead">Kirim dokumen, gambar, video, atau link ke agent AI Anda. PPT-Maker bertanya dulu soal tujuan dan audiens, menyusun alurnya, lalu menyerahkan <strong>file .pptx yang sudah didesain dan diperiksa</strong>, bukan sekadar teks di atas slide kosong.</p>
        <div class="cta-row">
          <a class="pill big" href="#instal"><span>Instal sekarang</span><span class="ic">${ARROW}</span></a>
          <a class="ghost" href="${gh}" rel="noopener">${GH}<span>Lihat kode</span>${stars !== null ? `<span class="count">${stars} star</span>` : ""}</a>
        </div>
      </div>
      <div class="prompt reveal" data-tabs>
        <div class="prompt-top">
          <span class="label">Tempel ke agent Anda</span>
          <div class="tabs" role="tablist" aria-label="Cara instal">
            <button role="tab" aria-selected="true" data-k="prompt">Prompt</button>
            <button role="tab" aria-selected="false" data-k="sh">macOS / Linux</button>
            <button role="tab" aria-selected="false" data-k="ps">Windows</button>
          </div>
        </div>
        <div class="code"><code id="cmd" data-prompt="${esc(d.prompt)}" data-sh="${esc(curl)}" data-ps="${esc(ps)}">${esc(d.prompt)}</code><button class="copy" data-copy="cmd">${COPY}<span>Salin</span></button></div>
        <div class="prompt-note">Agent akan meng-clone repo, memasang skill, dan menyiapkan Python sendiri. <a href="${d.host}/install">Lihat langkahnya</a>.</div>
      </div>
    </div>
  </div>
</section>

<div class="marquee" aria-label="Jenis input yang didukung"><div class="track">${marquee}${marquee}</div></div>

<section class="statement" id="tentang">
  <div class="wrap">
    <h2 class="label reveal"><b>(01)</b> Tentang</h2>
    <p class="reveal">Bahan presentasi jarang datang rapi. PPT-Maker membaca semuanya, <span>mengikuti template Anda, dan memeriksa setiap slide sebelum file sampai ke tangan Anda.</span></p>
    <div class="shot reveal" role="img" aria-label="Contoh percakapan: pengguna mengirim laporan dan gambar template, agent bertanya, lalu menyerahkan deck 10 slide">
      <div class="shot-top"><div class="dots"><i></i><i></i><i></i></div><span class="label">Contoh tampilan</span></div>
      <div class="shot-body">
        <div class="chat">
          <div class="msg u">Buatkan presentasi 10 slide dari laporan ini untuk rapat direksi. Desainnya persis seperti gambar contoh ya.<br><span class="file">laporan-q3.pdf</span> <span class="file">template.png</span></div>
          <div class="msg a">Sebelum mulai, tiga hal singkat:<ol><li>Tujuannya melapor atau minta keputusan?</li><li>Durasi bicara sekitar berapa menit?</li><li>Perlu speaker notes?</li></ol></div>
          <div class="msg u">Minta keputusan, 15 menit, pakai notes.</div>
          <div class="msg a">Desain dari gambar: header, logo, dan footer cocok 99,8% per piksel. Alur 10 slide sudah saya kirim untuk Anda setujui.</div>
          <div class="msg done">Selesai: <b>laporan-q3.pptx</b> · 10 slide · 0 peringatan</div>
        </div>
        <div class="deck">
          <div class="deck-head"><strong>laporan-q3.pptx</strong><span class="label">10 slide</span></div>
          <div class="grid">${mini("cover", "01")}${mini("stats", "02")}${mini("chart", "03")}${mini("split", "04")}${mini("cards", "05")}${mini("flow", "06")}</div>
        </div>
      </div>
    </div>
  </div>
</section>

<section id="kemampuan" style="padding-top:0">
  <div class="wrap">
    <h2 class="label reveal"><b>(02)</b> Kemampuan</h2>
    <div class="list">
      <div class="row reveal"><span class="n">01</span><h3>Baca apa saja</h3><div class="desc"><p>Dokumen, spreadsheet, PowerPoint lama, gambar, rekaman video dan audio, video YouTube, halaman web.</p><p>Video dipotong per adegan dan ditranskrip; tabel dan angka diambil apa adanya.</p></div></div>
      <div class="row reveal"><span class="n">02</span><h3>Tanya dulu</h3><div class="desc"><p>Tujuan, audiens, durasi, bahasa, gaya. Alur cerita dikirim untuk disetujui sebelum satu slide pun dibuat.</p><p>Satu ide per slide. Angka yang tidak ada di bahan tidak akan dikarang.</p></div></div>
      <div class="row reveal"><span class="n">03</span><h3>Desain siap pakai</h3><div class="desc"><p>Pilih satu dari <a href="${d.host}/designs" style="color:var(--blue)">delapan desain</a>, hasilnya langsung rapi apa pun isinya. Atau pakai template .pptx, atau cukup screenshot contoh slide: header, footer, border, logo, dan font diukur lalu dipasang di slide master.</p><p>Hasilnya dibandingkan per piksel dengan gambar aslinya.</p><div class="tags"><span>Logo transparan</span><span>Latar foto</span><span>Pencocokan font</span><span>Slide master</span></div></div></div>
      <div class="row reveal"><span class="n">04</span><h3>Periksa sendiri</h3><div class="desc"><p>Setiap deck dirender dan dilihat ulang sebelum diserahkan: teks yang meluap, kontras rendah, slide kosong.</p><p>17 layout: grafik, tabel, timeline, perbandingan, kutipan, dan lainnya.</p></div></div>
      <div class="row reveal"><span class="n">05</span><h3>Selalu terbaru</h3><div class="desc"><p>Skill mengecek versi baru sekali sehari dan memperbarui dirinya sendiri dari GitHub.</p><p>Satu instalasi untuk Claude Code, Codex, Antigravity, dan Gemini CLI.</p></div></div>
    </div>
  </div>
</section>

<section id="cara" style="padding-top:0">
  <div class="wrap">
    <h2 class="label reveal"><b>(03)</b> Cara kerja</h2>
    <div class="steps">
      <div class="step"><div class="big">01</div><div class="txt"><h3>Kirim bahannya</h3><p>Lampirkan file atau tempel link di percakapan dengan agent Anda. Sebanyak apa pun, campur aduk pun boleh.</p></div></div>
      <div class="step"><div class="big">02</div><div class="txt"><h3>Jawab beberapa pertanyaan</h3><p>Hanya yang penting. Sisanya memakai default yang masuk akal, dan agent menyebutkan default apa yang dipakai.</p></div></div>
      <div class="step"><div class="big">03</div><div class="txt"><h3>Setujui alurnya</h3><p>Judul tiap slide dan isinya dalam satu daftar. Ubah urutan atau buang slide sebelum dibuat.</p></div></div>
      <div class="step"><div class="big">04</div><div class="txt"><h3>Terima file .pptx</h3><p>Siap dibuka di PowerPoint, Keynote, atau Google Slides. Ekspor PDF jika perlu.</p></div></div>
    </div>
  </div>
</section>

<section id="instal" style="padding-top:0">
  <div class="wrap">
    <h2 class="label reveal"><b>(04)</b> Instal</h2>
    <div class="install">
      <div class="reveal">
        <p class="lead" style="margin-top:22px">Cara termudah: tempel prompt ke agent Anda dan biarkan ia mengerjakan sisanya. Atau jalankan satu perintah di terminal.</p>
        <ul class="req">
          <li><span>Agent</span><span>Claude Code, Codex, Antigravity, Gemini CLI</span></li>
          <li><span>Wajib</span><span>Python 3.9+ dan git</span></li>
          <li><span>Opsional</span><span>LibreOffice (pratinjau, PDF), ffmpeg (video)</span></li>
          <li><span>Versi terbaru</span><span>${ver || "lihat GitHub"}</span></li>
        </ul>
      </div>
      <div class="ways reveal">
        <div class="way"><div class="label"><span>Prompt untuk agent</span><span>Disarankan</span></div><div class="code"><code id="w1">${esc(d.prompt)}</code><button class="copy" data-copy="w1">${COPY}<span>Salin</span></button></div></div>
        <div class="way"><div class="label"><span>macOS / Linux</span><span>Terminal</span></div><div class="code"><code id="w2"><span class="p">$ </span>${esc(curl)}</code><button class="copy" data-copy="w2">${COPY}<span>Salin</span></button></div></div>
        <div class="way"><div class="label"><span>Windows</span><span>PowerShell</span></div><div class="code"><code id="w3"><span class="p">&gt; </span>${esc(ps)}</code><button class="copy" data-copy="w3">${COPY}<span>Salin</span></button></div></div>
      </div>
    </div>
  </div>
</section>

<section class="cta">
  <div class="wrap">
    <div class="cta-card reveal">
      <div>
        <h2>Gratis dipakai.<span>Star kalau bermanfaat.</span></h2>
        <p>PPT-Maker dibuat dan dirawat oleh satu orang. Satu star di GitHub membantu orang lain menemukannya, dan memberi tahu saya bahwa proyek ini layak terus dikembangkan.</p>
        <a class="pill light big" href="${gh}" rel="noopener">${STAR}<span>Beri star di GitHub</span><span class="ic">${ARROW}</span></a>
      </div>
      <div class="cta-side">
        ${stars !== null ? `<div class="stat">${stars}<small>Star di GitHub</small></div>` : `<div class="stat">4<small>Agent AI didukung</small></div>`}
        <div class="stat">17<small>Layout slide</small></div>
      </div>
    </div>
  </div>
</section>
</main>

<footer>
  <div class="wrap">
    <div class="foot">
      <div class="author">
        <span class="av" aria-hidden="true">FA</span>
        <div><strong>Fariz Akbar Shalahhuddin</strong>Pembuat dan pemilik PPT-Maker. <a href="https://farizakbar.com" rel="author">Kenali saya di farizakbar.com</a></div>
      </div>
      <p class="legal">Gratis untuk dipakai, diubah, dan dibagikan dengan mencantumkan nama pembuat. Dilarang memperjualbelikan atau menjadikannya layanan berbayar tanpa izin tertulis. © 2026 Fariz Akbar Shalahhuddin.</p>
      <div class="foot-links">
        <a href="${gh}" rel="noopener">GitHub</a>
        <a href="${gh}/blob/${d.branch}/LICENSE" rel="noopener">Lisensi</a>
        <a href="${d.host}/changelog">Changelog</a>
      </div>
    </div>
    <div class="wordmark" aria-hidden="true"><em>PPT</em>-Maker</div>
  </div>
</footer>

<script>
(function(){
  var h=document.querySelector("header");
  addEventListener("scroll",function(){h.classList.toggle("scrolled",scrollY>8)},{passive:true});
  var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add("in");io.unobserve(e.target)}})},{rootMargin:"0px 0px -8% 0px"});
  document.querySelectorAll(".reveal").forEach(function(el){io.observe(el)});
  var cmd=document.getElementById("cmd");
  document.querySelectorAll("[data-tabs] [role=tab]").forEach(function(b){
    b.addEventListener("click",function(){
      document.querySelectorAll("[data-tabs] [role=tab]").forEach(function(x){x.setAttribute("aria-selected",x===b?"true":"false")});
      cmd.textContent=cmd.dataset[b.dataset.k];
    });
  });
  document.querySelectorAll("[data-copy]").forEach(function(b){
    b.addEventListener("click",function(){
      var el=document.getElementById(b.dataset.copy);
      var t=Array.prototype.map.call(el.childNodes,function(n){return n.classList&&n.classList.contains("p")?"":n.textContent}).join("");
      var done=function(){var s=b.querySelector("span");b.classList.add("done");s.textContent="Tersalin";setTimeout(function(){b.classList.remove("done");s.textContent="Salin"},1600)};
      if(navigator.clipboard){navigator.clipboard.writeText(t).then(done)}else{var r=document.createRange();r.selectNodeContents(el);var sel=getSelection();sel.removeAllRanges();sel.addRange(r);document.execCommand("copy");done()}
    });
  });
})();
</script>
</body>
</html>`;
}
