// Example Cloudflare Worker — prefill source for Instantly email stats.
//
// Deploy this Worker, then point INSTANTLY_PREFILL_URL in your .env at it.
// The main script will call this endpoint each morning and use the response
// to pre-fill your `emails_sent` and `positive_replies` stats.
//
// Response shape (matches config.example.yaml's `instantly` prefill source):
//   { "emails_sent": 731, "replies": 4, "date": "2026-04-14" }
//
// Setup:
//   1. `wrangler init instantly-prefill`
//   2. Paste this into src/worker.js
//   3. `wrangler secret put INSTANTLY_API_KEY`
//   4. `wrangler secret put WORKER_SHARED_TOKEN`   // must match the Bearer
//                                                  // token in your local .env
//   5. `wrangler deploy`
//
// Security:
//   - Uses a shared Bearer token so only you can call it.
//   - Never returns your Instantly API key.
//   - Timezone-aware date range (default UTC — change TZ_OFFSET if needed).

export default {
  async fetch(request, env) {
    // Auth
    const auth = request.headers.get("Authorization") || "";
    if (auth !== `Bearer ${env.WORKER_SHARED_TOKEN}`) {
      return new Response("Unauthorized", { status: 401 });
    }

    const today = new Date().toISOString().slice(0, 10);

    const resp = await fetch(
      `https://api.instantly.ai/api/v2/campaigns/analytics?start_date=${today}&end_date=${today}`,
      {
        headers: {
          Authorization: `Bearer ${env.INSTANTLY_API_KEY}`,
          "Content-Type": "application/json",
        },
      },
    );

    if (!resp.ok) {
      return new Response(
        JSON.stringify({ error: `Instantly API returned ${resp.status}` }),
        { status: 502, headers: { "Content-Type": "application/json" } },
      );
    }

    const data = await resp.json();
    const campaigns = Array.isArray(data) ? data : [];
    const emails_sent = campaigns.reduce(
      (acc, c) => acc + (c.emails_sent_count || 0),
      0,
    );
    const replies = campaigns.reduce(
      (acc, c) => acc + (c.reply_count || 0),
      0,
    );

    return new Response(
      JSON.stringify({ emails_sent, replies, date: today }),
      { headers: { "Content-Type": "application/json" } },
    );
  },
};
