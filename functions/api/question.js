// Cloudflare Pages Function: POST /api/question
// Receives a mechanics question from the "Ask" dialog and posts it to a private Discord channel
// through a webhook. No account needed for the sender.
//
// Setup (once): Cloudflare dashboard -> Pages project -> Settings -> Variables and secrets ->
// add the secret DISCORD_QUESTION_WEBHOOK with the channel's webhook URL. Local test:
// `npm run build && npx wrangler pages dev dist` with DISCORD_QUESTION_WEBHOOK in .dev.vars.

const MIN_FILL_MS = 3000; // bots post instantly
const json = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
const clean = (value, max) =>
  String(value ?? "").replace(/\r\n?/g, "\n").replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "").trim().slice(0, max);

export async function onRequestPost({ request, env }) {
  if (!env.DISCORD_QUESTION_WEBHOOK) return json({ ok: false, error: "not_configured" }, 503);

  // Same-site posts only (a browser always sends Origin on a cross-site POST).
  const origin = request.headers.get("origin");
  if (origin && new URL(origin).host !== new URL(request.url).host) return json({ ok: false, error: "forbidden" }, 403);

  let form;
  try { form = await request.formData(); } catch { return json({ ok: false, error: "bad_request" }, 400); }

  // Spam traps: a hidden field people never fill, and a minimum time on the page.
  const startedAt = Number(form.get("startedAt"));
  if (clean(form.get("website"), 200) || !Number.isFinite(startedAt) || Date.now() - startedAt < MIN_FILL_MS) {
    return json({ ok: true }); // look successful, send nothing
  }

  const question = clean(form.get("question"), 800);
  const context = clean(form.get("context"), 120);
  const page = clean(form.get("page"), 200);
  const contact = clean(form.get("contact"), 120);
  if (question.length < 10) return json({ ok: false, error: "missing", fields: ["question"] }, 400);

  const embed = {
    title: context ? `Question: ${context}`.slice(0, 256) : "Question",
    description: question,
    color: 0xa855f7,
    fields: [
      ...(page ? [{ name: "Page", value: page, inline: true }] : []),
      ...(contact ? [{ name: "Contact", value: contact, inline: true }] : []),
    ],
    timestamp: new Date().toISOString(),
  };

  const res = await fetch(env.DISCORD_QUESTION_WEBHOOK, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      username: "Questions",
      embeds: [embed],
      allowed_mentions: { parse: [] }, // never ping anyone from user text
    }),
  });
  if (!res.ok) return json({ ok: false, error: "delivery_failed" }, 502);
  return json({ ok: true });
}
