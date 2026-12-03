# UptimeWatch

UptimeWatch, herkese açık HTTP ve HTTPS adreslerini elle kontrol etmek için yerelde çalışan bir izleme panelidir. Bir servisin son yanıtını ve geçmiş kontrollerini tek yerde görmeyi sağlar.

## Neler yapabilirsin?

- İzlenecek bir adres ekleyebilir ve istediğin anda kontrol başlatabilirsin.
- Son kontrolün durumunu, HTTP yanıt kodunu ve yanıt süresini görebilirsin.
- Geçmiş kontrolleri ve başarılı kontrollerin oranını inceleyebilirsin.

## Nasıl çalışır?

FastAPI kontrol isteklerini alır, HTTPX hedefe istek gönderir ve SQLite sonuçları saklar. Paneldeki yüzde, elle başlatılmış kontroller arasında başarılı olanların oranıdır. Kontrolleri tarayıcıdan sen başlatırsın.

Kurulum ve test adımları için [README](README.md) dosyasına bak.
