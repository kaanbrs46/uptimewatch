# UptimeWatch

UptimeWatch, herkese açık HTTP ve HTTPS adreslerini periyodik olarak veya elle kontrol etmek için yerelde çalışan bir izleme panelidir. Bir servisin son yanıtını ve geçmiş kontrollerini tek yerde görmeyi sağlar.

## Neler yapabilirsin?

- İzlenecek bir adres ekleyebilir ve istediğin anda kontrol başlatabilirsin.
- Son kontrolün durumunu, HTTP yanıt kodunu ve yanıt süresini görebilirsin.
- Geçmiş kontrolleri ve başarılı kontrollerin oranını inceleyebilirsin.

## Nasıl çalışır?

FastAPI kontrol isteklerini alır, HTTPX hedefe istek gönderir ve SQLite sonuçları saklar. Panel yanıt sürelerini grafikte gösterir ve servis durum değişikliklerini uygulama içinde bildirir.

Kurulum ve test adımları için [README](README.md) dosyasına bak.
