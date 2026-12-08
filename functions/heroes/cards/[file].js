// Same-origin proxy for hero card images. The Roster Check page reads card pixels on a
// canvas, which the browser blocks for cross-origin images without CORS headers (R2 public
// URL sends none). public/heroes is not deployed, so this function serves the files.
const R2_BASE = "https://pub-e35e94828bf347ca93c3d2c6a50d06f6.r2.dev";

export async function onRequestGet({ params, request, waitUntil }) {
  const file = String(params.file || "");
  if (!/^[a-z0-9_-]+(-\d+)?\.webp$/i.test(file)) return new Response("Not found", { status: 404 });

  const cache = caches.default;
  const hit = await cache.match(request);
  if (hit) return hit;

  const upstream = await fetch(`${R2_BASE}/heroes/cards/${file}`);
  if (!upstream.ok) return new Response("Not found", { status: upstream.status === 404 ? 404 : 502 });

  const res = new Response(upstream.body, {
    status: 200,
    headers: { "Content-Type": "image/webp", "Cache-Control": "public, max-age=86400" },
  });
  if (waitUntil) waitUntil(cache.put(request, res.clone()));
  return res;
}
