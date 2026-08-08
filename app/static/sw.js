// sw.js - Service Worker for Share-it Web Push

self.addEventListener('install', (event) => {
    console.log('Service Worker: Installed');
    self.skipWaiting();
});

self.addEventListener('activate', (event) => {
    console.log('Service Worker: Activated');
});

// 1. Catch the Push Event from Python
self.addEventListener('push', function(event) {
    if (event.data) {
        const data = event.data.json();
        
        const options = {
            body: data.body || "You have a new update in Share-it.",
            icon: data.icon || '/static/icons/icon-192x192.png',
            badge: data.badge || '/static/icons/icon-192x192.png',
            data: {
                url: data.url || '/' 
            },
            vibrate: [300, 100, 400, 100, 400], // Aggressive vibration pattern
            requireInteraction: true,
            tag: 'shareit-notification', // Groups notifications so it doesn't spam the tray
            renotify: true
        };

        event.waitUntil(
            self.registration.showNotification(data.title || "New Notification", options)
        );
    }
});

// 2. Handle what happens when the user taps the notification
self.addEventListener('notificationclick', function(event) {
    event.notification.close(); // Close the popup

    const urlToOpen = event.notification.data.url;

    event.waitUntil(
        clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function(windowClients) {
            // If the app is already open in the background, just focus it
            for (let i = 0; i < windowClients.length; i++) {
                const client = windowClients[i];
                if (client.url === urlToOpen && 'focus' in client) {
                    return client.focus();
                }
            }
            // If the app is closed, open a new window/tab to the specific chat/page
            if (clients.openWindow) {
                return clients.openWindow(urlToOpen);
            }
        })
    );
});