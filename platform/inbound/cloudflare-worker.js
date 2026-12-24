// Cloudflare Email Worker: forward every message for the routed domain to
// TempMail Pro's inbound webhook. Set INBOUND_URL and INBOUND_SECRET as
// Worker variables (INBOUND_SECRET should be a secret, not plain text).
export default {
  async email(message, env, ctx) {
    const raw = await new Response(message.raw).arrayBuffer();
    const response = await fetch(env.INBOUND_URL, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${env.INBOUND_SECRET}`,
        'Content-Type': 'message/rfc822',
      },
      body: raw,
    });
    if (!response.ok) {
      message.setReject('TempMail Pro rejected the message');
    }
  },
};
