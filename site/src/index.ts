// ppt.stepphanie.com: install endpoint for the ppt-maker skill.
// Files are served live from the GitHub repo, so a push to main is all a release needs.

const REPO = "isneverdead/PPT-Maker";
const BRANCH = "main";
const HOST = "https://ppt.stepphanie.com";

const FILES: Record<string, { path: string; type: string }> = {
  "/install.sh": { path: "install.sh", type: "text/x-shellscript; charset=utf-8" },
  "/install.ps1": { path: "install.ps1", type: "text/plain; charset=utf-8" },
  "/uninstall.sh": { path: "uninstall.sh", type: "text/x-shellscript; charset=utf-8" },
  "/install": { path: "INSTALL.md", type: "text/markdown; charset=utf-8" },
  "/install.md": { path: "INSTALL.md", type: "text/markdown; charset=utf-8" },
  "/version": { path: "skills/ppt-maker/VERSION", type: "text/plain; charset=utf-8" },
  "/changelog": { path: "CHANGELOG.md", type: "text/markdown; charset=utf-8" },
};

async function fromGitHub(path: string, type: string): Promise<Response> {
  const url = `https://raw.githubusercontent.com/${REPO}/${BRANCH}/${path}`;
  const res = await fetch(url, { cf: { cacheTtl: 300, cacheEverything: true } });
  if (!res.ok) {
    return new Response(`ppt-maker: ${path} is not available yet (GitHub answered ${res.status}).\n`, {
      status: 502,
      headers: { "content-type": "text/plain; charset=utf-8" },
    });
  }
  return new Response(res.body, {
    headers: { "content-type": type, "cache-control": "public, max-age=300", "access-control-allow-origin": "*" },
  });
}

const PROMPT = `Install skill ppt-maker: baca ${HOST}/install dan ikuti langkahnya.`;

function landing(): Response {
  const html = `<!doctype html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ppt-maker: skill AI pembuat PowerPoint</title>
<style>
  :root{--bg:#0b1020;--card:#161d33;--text:#e5e7eb;--muted:#94a3b8;--accent:#818cf8}
  *{box-sizing:border-box}body{margin:0;font:16px/1.6 system-ui,-apple-system,Segoe UI,sans-serif;background:var(--bg);color:var(--text)}
  main{max-width:760px;margin:0 auto;padding:56px 22px}
  h1{font-size:2.2rem;margin:0 0 .3rem}p.lead{color:var(--muted);margin-top:0}
  .box{background:var(--card);border-radius:14px;padding:18px 20px;margin:18px 0;position:relative}
  .box h2{font-size:.85rem;text-transform:uppercase;letter-spacing:.08em;color:var(--accent);margin:0 0 8px}
  code{font:14px/1.5 ui-monospace,Menlo,Consolas,monospace;white-space:pre-wrap;word-break:break-all;display:block;padding-right:70px}
  button{position:absolute;top:16px;right:16px;background:var(--accent);color:#0b1020;border:0;border-radius:8px;padding:6px 12px;font-weight:600;cursor:pointer}
  ul{color:var(--muted);padding-left:1.2rem}a{color:var(--accent)}
</style></head><body><main>
<h1>ppt-maker</h1>
<p class="lead">Skill AI untuk Claude Code, Codex, dan Antigravity: kirim gambar, dokumen, video, atau link, lalu dapatkan PowerPoint yang sudah didesain. Bisa meniru template dari satu gambar contoh slide.</p>
<div class="box"><h2>1 · Tempel prompt ini ke agent AI Anda</h2><code id="p">${PROMPT}</code><button data-c="p">Salin</button></div>
<div class="box"><h2>Atau jalankan sendiri · macOS / Linux</h2><code id="b">curl -fsSL ${HOST}/install.sh | bash</code><button data-c="b">Salin</button></div>
<div class="box"><h2>Windows · PowerShell</h2><code id="w">irm ${HOST}/install.ps1 | iex</code><button data-c="w">Salin</button></div>
<ul>
  <li>Update otomatis: skill mengecek versi baru sekali sehari.</li>
  <li>Butuh Python 3.9+ dan git. Opsional: LibreOffice, ffmpeg.</li>
  <li>Kode sumber: <a href="https://github.com/${REPO}">github.com/${REPO}</a></li>
</ul>
<div class="box"><h2>⭐ Milik isneverdead</h2><p>PPT-Maker gratis dipakai siapa saja. Kalau Anda memakainya, tolong beri <a href="https://github.com/${REPO}">star ke repo GitHub-nya</a>. Dilarang memperjualbelikan PPT-Maker tanpa izin tertulis dari pemilik (lihat <a href="https://github.com/${REPO}/blob/${BRANCH}/LICENSE">lisensi</a>).</p></div>
</main><script>
document.querySelectorAll("button[data-c]").forEach(b=>b.onclick=()=>{navigator.clipboard.writeText(document.getElementById(b.dataset.c).textContent);b.textContent="Tersalin";setTimeout(()=>b.textContent="Salin",1500)});
</script></body></html>`;
  return new Response(html, { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=300" } });
}

export default {
  async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method not allowed\n", { status: 405 });
    }
    if (path === "/") {
      const ua = (request.headers.get("user-agent") || "").toLowerCase();
      if (ua.includes("powershell")) return fromGitHub("install.ps1", FILES["/install.ps1"].type);
      if (/^(curl|wget)\//.test(ua)) return fromGitHub("install.sh", FILES["/install.sh"].type);
      return landing();
    }
    if (path === "/prompt") return new Response(PROMPT + "\n", { headers: { "content-type": "text/plain; charset=utf-8" } });
    const f = FILES[path];
    if (f) return fromGitHub(f.path, f.type);
    return new Response("Not found. Try /install, /install.sh, /install.ps1, /version\n", { status: 404 });
  },
};
