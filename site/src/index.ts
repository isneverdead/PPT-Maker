// ppt.stepphanie.com: install endpoint for the ppt-maker skill.
// Files are served live from the GitHub repo, so a push to main is all a release needs.

import { designsPage, type DesignInfo } from "./designs";
import { landing } from "./landing";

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

async function cachedText(url: string, ttl: number, init: RequestInit = {}): Promise<string | null> {
  try {
    const res = await fetch(url, { ...init, cf: { cacheTtl: ttl, cacheEverything: true } } as RequestInit);
    return res.ok ? await res.text() : null;
  } catch {
    return null;
  }
}

async function designs(): Promise<Response> {
  const raw = await cachedText(`https://raw.githubusercontent.com/${REPO}/${BRANCH}/skills/ppt-maker/assets/themes.json`, 300);
  let list: DesignInfo[] = [];
  try {
    const data = raw ? (JSON.parse(raw) as Record<string, any>) : {};
    list = Object.entries(data).map(([name, t]) => ({
      name,
      label: String(t.label || name),
      mood: String(t.mood || ""),
      primary: String((t.colors || {}).primary || "1D5FA8").replace("#", ""),
      heading: String((t.fonts || {}).heading || ""),
      body: String((t.fonts || {}).body || ""),
    }));
  } catch {
    list = [];
  }
  if (!list.length) return new Response("Designs are not available right now.\n", { status: 502 });
  return new Response(designsPage(HOST, REPO, list), {
    headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=300" },
  });
}

async function page(): Promise<Response> {
  const [version, repoJson] = await Promise.all([
    cachedText(`https://raw.githubusercontent.com/${REPO}/${BRANCH}/skills/ppt-maker/VERSION`, 300),
    cachedText(`https://api.github.com/repos/${REPO}`, 900, {
      headers: { "user-agent": "ppt-maker-site", accept: "application/vnd.github+json" },
    }),
  ]);
  let stars: number | null = null;
  try {
    const n = repoJson ? JSON.parse(repoJson).stargazers_count : null;
    stars = typeof n === "number" ? n : null;
  } catch {
    stars = null;
  }
  const html = landing({ repo: REPO, branch: BRANCH, host: HOST, prompt: PROMPT, version: version ? version.trim() : null, stars });
  return new Response(html, {
    headers: {
      "content-type": "text/html; charset=utf-8",
      "cache-control": "public, max-age=300",
      "x-content-type-options": "nosniff",
      "referrer-policy": "strict-origin-when-cross-origin",
    },
  });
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
      return page();
    }
    if (path === "/designs") return designs();
    const dm = path.match(/^\/designs\/([a-z0-9-]+)\.jpg$/);
    if (dm) return fromGitHub(`skills/ppt-maker/assets/designs/${dm[1]}.jpg`, "image/jpeg");
    if (path === "/prompt") return new Response(PROMPT + "\n", { headers: { "content-type": "text/plain; charset=utf-8" } });
    const f = FILES[path];
    if (f) return fromGitHub(f.path, f.type);
    return new Response("Not found. Try /install, /install.sh, /install.ps1, /version\n", { status: 404 });
  },
};
