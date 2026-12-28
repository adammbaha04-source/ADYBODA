self.addEventListener("push", (event) => {
  let payload = {};
  try { payload = event.data ? event.data.json() : {}; } catch (_) {}
  event.waitUntil(self.registration.showNotification(payload.title || "Usafiri360", {
    body: payload.body || "Una kumbusho jipya la matengenezo.",
    icon: "/usafiri360-logo.svg",
    badge: "/usafiri360-logo.svg",
    data: { url: payload.url || "/" },
    tag: payload.tag || "usafiri360-maintenance",
    renotify: true,
  }));
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(event.notification.data?.url || "/", self.location.origin).href;
  event.waitUntil((async () => {
    const open = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const client of open) { if ("focus" in client) { await client.focus(); if ("navigate" in client) await client.navigate(target); return; } }
    if (self.clients.openWindow) await self.clients.openWindow(target);
  })());
});
