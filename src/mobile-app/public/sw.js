// Service worker de la version web : notifications seulement, aucun cache (chaque ouverture charge la dernière version).
// Message envoyé par le serveur (push.message_web) : { title, body, lien, categorie, tag? }, sans donnée de personne.

// Chemin de l'app uniquement : jamais une autre adresse (« //exemple.fr » est refusé).
const isLien = lien => typeof lien === 'string' && /^\/(?!\/)[\w\-/?=&]*$/.test(lien);

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));

self.addEventListener('push', event => {
  let m = {};
  try {
    m = event.data ? event.data.json() : {};
  } catch {
    m = {};
  }
  // Safari retire l'abonnement d'un site qui reçoit un push sans afficher de notification : toujours en afficher une.
  const title = typeof m.title === 'string' && m.title ? m.title : 'PingMaster';
  event.waitUntil(
    self.registration.showNotification(title, {
      body: typeof m.body === 'string' ? m.body : '',
      icon: '/icons/icon-192.png',
      tag: typeof m.tag === 'string' && m.tag ? m.tag : undefined,
      // Celle qui remplace la précédente sonne aussi : elle annonce du nouveau.
      renotify: typeof m.tag === 'string' && !!m.tag,
      data: { lien: isLien(m.lien) ? m.lien : '/' },
    }),
  );
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  const lien = isLien(event.notification.data?.lien) ? event.notification.data.lien : '/';
  event.waitUntil(
    (async () => {
      const fenetres = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
      const app = fenetres.find(c => new URL(c.url).origin === self.location.origin);
      if (app) {
        // App déjà ouverte : elle navigue elle-même (usePush), sans recharger la page
        await app.focus();
        app.postMessage({ lien });
        return;
      }
      await self.clients.openWindow(lien);
    })(),
  );
});
