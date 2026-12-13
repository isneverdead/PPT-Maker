// ppt.stepphanie.com/designs: the ready-made designs, so people can pick one by looking at it.
// Same visual language as the landing page.

export interface DesignInfo {
  name: string;
  label: string;
  mood: string;
  primary: string;
  heading: string;
  body: string;
}

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

export function designsPage(host: string, repo: string, designs: DesignInfo[]): string {
  const cards = designs
    .map(
      (d, k) => `
  <article class="card" id="${esc(d.name)}">
    <a class="shot" href="${host}/designs/${esc(d.name)}.jpg" target="_blank" rel="noopener">
      <img src="${host}/designs/${esc(d.name)}.jpg" alt="Contoh slide desain ${esc(d.label)}" loading="${k < 2 ? "eager" : "lazy"}" width="1328" height="838">
    </a>
    <div class="meta">
      <div class="num">${String(k + 1).padStart(2, "0")}</div>
      <div class="txt">
        <h2><span class="dot" style="background:#${esc(d.primary)}"></span>${esc(d.label)}</h2>
        <p>${esc(d.mood)}</p>
        <p class="fonts">${esc(d.heading)} / ${esc(d.body)}</p>
      </div>
      <button class="copy" data-v="${esc(d.label)} (${esc(d.name)})">Pakai desain ${k + 1}</button>
    </div>
  </article>`,
    )
    .join("");
  return `<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pilih desain · PPT-Maker</title>
<meta name="description" content="Delapan desain siap pakai untuk PPT-Maker. Pilih satu, sebutkan nomornya ke agent AI Anda.">
<meta name="author" content="Fariz Akbar Shalahhuddin">
<meta name="theme-color" content="#f2f4f6">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&family=Outfit:wght@500;600;700&display=swap" rel="stylesheet">
<style>
:root{--paper:#f2f4f6;--ink:#0b1722;--ink-2:#364452;--muted:#5d6a77;--line:#d9dee3;--blue:#1d5fa8;--blue-2:#2873c8;--blue-soft:#e4edf8;
--pad:clamp(18px,4.2vw,64px);--display:"Outfit","Geist",system-ui,sans-serif;--mono:"Geist Mono",ui-monospace,Menlo,monospace}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 "Geist",system-ui,sans-serif;-webkit-font-smoothing:antialiased;overflow-x:clip}
a{color:inherit}
.wrap{max-width:1320px;margin:0 auto;padding:0 var(--pad)}
header{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--paper) 85%,transparent);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
.bar{display:flex;align-items:center;justify-content:space-between;height:68px}
.brand{font:600 19px/1 var(--display);letter-spacing:-.02em;text-decoration:none}.brand em{font-style:normal;color:var(--blue)}
.back{font:500 13px/1 var(--mono);text-decoration:none;color:var(--ink-2)}
.back:hover{color:var(--blue)}
.label{font:500 12.5px/1 var(--mono);letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.label b{color:var(--blue);font-weight:500}
h1{font:600 clamp(42px,6.6vw,92px)/.95 var(--display);letter-spacing:-.045em;margin:22px 0 18px;max-width:14ch}
.lead{font-size:clamp(17px,1.35vw,19px);color:var(--ink-2);max-width:56ch;margin:0}
.lead code{font:500 .9em var(--mono);background:#fff;border:1px solid var(--line);border-radius:6px;padding:2px 6px;white-space:nowrap}
.intro{padding:clamp(40px,6vw,88px) 0 clamp(28px,4vw,48px)}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:22px;padding-bottom:80px}
.card{background:#fff;border:1px solid var(--line);border-radius:22px;overflow:hidden;transition:box-shadow .3s,transform .3s}
.card:hover{box-shadow:0 30px 60px -40px rgba(11,23,34,.4);transform:translateY(-2px)}
.shot{display:block;background:#e9ecef;border-bottom:1px solid var(--line)}
.shot img{display:block;width:100%;height:auto}
.meta{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:18px;align-items:center;padding:20px 22px}
.num{font:600 34px/1 var(--display);color:var(--blue);letter-spacing:-.03em}
.txt h2{font:600 22px/1.1 var(--display);letter-spacing:-.02em;margin:0 0 4px;display:flex;align-items:center;gap:9px}
.dot{width:12px;height:12px;border-radius:50%;flex:none}
.txt p{margin:0;color:var(--ink-2);font-size:14.5px}
.txt .fonts{font:500 12px/1.6 var(--mono);color:var(--muted);margin-top:4px}
.copy{font:600 13px/1 "Geist",sans-serif;border:0;border-radius:999px;background:var(--ink);color:#fff;padding:12px 16px;cursor:pointer;white-space:nowrap;transition:background .2s}
.copy:hover{background:var(--blue)}
.copy.done{background:var(--blue)}
footer{border-top:1px solid var(--line);padding:26px 0 40px;font-size:14px;color:var(--ink-2)}
footer a{color:var(--blue);text-decoration:none}
@media (max-width:900px){.grid{grid-template-columns:minmax(0,1fr)}}
@media (max-width:520px){.meta{grid-template-columns:auto minmax(0,1fr)}.copy{grid-column:1/-1;width:100%}}
</style>
</head>
<body>
<header><div class="wrap bar"><a class="brand" href="${host}/"><em>PPT</em>-Maker</a><a class="back" href="${host}/">← Kembali ke beranda</a></div></header>
<main class="wrap">
  <section class="intro">
    <div class="label"><b>(05)</b> Pilih desain</div>
    <h1>Delapan desain, siap pakai.</h1>
    <p class="lead">Pilih satu dan sebutkan nomor atau namanya ke agent Anda, misalnya <code>pakai desain 2</code>. Semua penataan, ukuran huruf, dan warna sudah diatur otomatis, jadi hasilnya rapi apa pun isinya. Warna brand Anda bisa ditempelkan di atas desain mana pun.</p>
  </section>
  <div class="grid">${cards}
  </div>
</main>
<footer><div class="wrap">PPT-Maker dibuat oleh <a href="https://farizakbar.com" rel="author">Fariz Akbar Shalahhuddin</a> · <a href="https://github.com/${repo}" rel="noopener">GitHub</a></div></footer>
<script>
document.querySelectorAll(".copy").forEach(function(b){b.addEventListener("click",function(){
  var t="Pakai desain "+b.dataset.v;
  var done=function(){var o=b.textContent;b.classList.add("done");b.textContent="Tersalin";setTimeout(function(){b.classList.remove("done");b.textContent=o},1500)};
  if(navigator.clipboard){navigator.clipboard.writeText(t).then(done)}else{done()}
})});
</script>
</body>
</html>`;
}
