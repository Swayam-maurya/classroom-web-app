// sw.js - Service Worker for Share-it

self.addEventListener('install', (event) => {
    console.log('Service Worker: Installed');
    self.skipWaiting();
});

self.addEventListener('activate', (event) => {
    console.log('Service Worker: Activated');
});

// Listen for background push events (Foundation for future backend pushes)
self.addEventListener('push', (event) => {
    const data = event.data ? event.data.json() : {};
    event.waitUntil(
        self.registration.showNotification(data.title || "New Notification", {
            body: data.body || "You have a new update in Share-it.",
            icon: '/static/icons/icon-192x192.png',
            badge: '/static/icons/icon-192x192.png'
        })
    );
});