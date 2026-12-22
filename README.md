# YouTube Downloader Website

Project pribadi berbasis web (Flask) yang dibuat oleh **[Kendid29](https://github.com/Kendid29)** untuk mengunduh video YouTube (MP4) dan mengonversi audio (MP3) langsung dari browser PC maupun HP.

![screenshot](images/screenshot.png)

## Fitur Utama

- **Download Video MP4 (144p – 1080p)**: Mendeteksi kualitas yang tersedia secara otomatis saat link ditempel, lengkap dengan estimasi ukuran file (MB) dan default di `360p`.
- **Konversi Audio MP3**: Mengunduh audio dan mengonversinya ke `.mp3` menggunakan `ffmpeg`.
- **Preview Thumbnail Otomatis**: Menampilkan thumbnail, judul video, nama channel, dan durasi begitu link YouTube ditempel.
- **Progress Bar Real-Time**: Menampilkan persentase progres download dan konversi (`0%` – `100%`).
- **Akses Mudah dari HP (QR Code Terminal)**: Saat server dijalankan, terminal otomatis menampilkan URL lokal dan QR code untuk langsung di-scan dari HP dalam satu jaringan Wi-Fi.
- **Siap untuk SEO / Google Search Console**: Dilengkapi endpoint `/robots.txt`, `/sitemap.xml`, dan meta tag SEO.

## Kebutuhan Sistem (Dependencies)

Project ini menggunakan:
- **Python 3**
- **Flask** (`3.0.2`) — Web framework Python
- **yt-dlp** (`2026.12.12`) — Mengambil info dan mengunduh video/audio YouTube
- **qrcode** (`8.3.1`) — Menampilkan QR code di terminal
- **ffmpeg** — Diperlukan untuk menggabungkan stream video/audio MP4 dan konversi MP3

## Cara Install & Menjalankan

1. **Clone repository & buat virtual environment**
   ```bash
   git clone https://github.com/Kendid29/YT-Downloader.git
   cd YT-Downloader
   python3 -m venv venv
   source venv/bin/activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```
   *(Pastikan `ffmpeg` sudah terpasang di sistem operasi kamu, misal di Ubuntu/Debian: `sudo apt install ffmpeg`.)*

3. **Jalankan server**
   ```bash
   python main.py
   ```
   Atau menggunakan Flask CLI:
   ```bash
   flask --app main run --host=0.0.0.0 --port=5000 --debug
   ```

4. **Buka di browser / HP**
   - Di PC: buka `http://localhost:5000`
   - Di HP: pastikan terhubung ke Wi-Fi yang sama, lalu scan QR code yang muncul di terminal.

## REST API

Aplikasi ini juga menyediakan endpoint API:

- `GET /api/yt/info?url=<URL_YOUTUBE>` — Mengambil metadata video (judul, channel, durasi, thumbnail, dan daftar kualitas yang tersedia).
- `GET /api/yt/process?url=<URL_YOUTUBE>&format=<mp4|mp3>&quality=<360|720|1080>` — Memulai proses download/konversi di background dan mengembalikan `job_id`.
- `GET /api/yt/progress/<job_id>` — Mengecek status dan persentase progres (`0` – `100`).
- `GET /api/yt/download?name=<NAMA_FILE>` — Mengunduh file hasil proses.

## Pembuat

Project pribadi ini dibuat dan dikembangkan oleh **Kendid29** ([github.com/Kendid29](https://github.com/Kendid29)).
