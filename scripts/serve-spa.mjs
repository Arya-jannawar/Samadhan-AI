import http from "node:http";
import https from "node:https";
import fs from "node:fs";
import path from "node:path";

const PORT = Number(process.env.PORT || 3000);
const DIST_DIR = path.resolve(process.env.DIST_DIR || "dist");
const UPSTREAM = process.env.API_UPSTREAM_URL
  ? new URL(process.env.API_UPSTREAM_URL)
  : null;

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".woff2": "font/woff2",
  ".ico": "image/x-icon",
};

function proxyApi(req, res) {
  const client = UPSTREAM.protocol === "https:" ? https : http;
  const target = new URL(req.url, UPSTREAM);
  const proxyReq = client.request(
    target,
    {
      method: req.method,
      headers: { ...req.headers, host: UPSTREAM.host },
    },
    (proxyRes) => {
      res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
      proxyRes.pipe(res);
    },
  );
  proxyReq.on("error", () => {
    res.writeHead(502, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ detail: "Upstream API unavailable" }));
  });
  req.pipe(proxyReq);
}

const server = http.createServer((req, res) => {
  const reqPath = (req.url || "/").split("?")[0];
  if (UPSTREAM && reqPath.startsWith("/api/")) {
    proxyApi(req, res);
    return;
  }

  const safeRel = path.normalize(reqPath).replace(/^(\.\.[/\\])+/, "");
  let filePath = path.join(DIST_DIR, safeRel === "/" ? "index.html" : safeRel);
  if (!filePath.startsWith(DIST_DIR)) {
    res.writeHead(403);
    res.end("Forbidden");
    return;
  }

  if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
    filePath = path.join(DIST_DIR, "index.html");
  }

  const ext = path.extname(filePath).toLowerCase();
  const headers = {
    "Content-Type": MIME[ext] || "application/octet-stream",
    "X-Content-Type-Options": "nosniff",
  };
  if (reqPath.startsWith("/assets/")) {
    headers["Cache-Control"] = "public, max-age=31536000, immutable";
  } else {
    headers["Cache-Control"] = "no-cache";
  }

  res.writeHead(200, headers);
  fs.createReadStream(filePath).pipe(res);
});

server.listen(PORT, "0.0.0.0", () => {
  console.log(`SPA server listening on 0.0.0.0:${PORT} (dist=${DIST_DIR})`);
});
