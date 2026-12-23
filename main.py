from flask import Flask, request, render_template, jsonify, send_file, Response
from datetime import datetime, timezone
import yt_dlp
import qrcode
import socket
import threading
import shutil
import uuid
import sys
import re
import os


app = Flask(__name__)

jobs = {}
jobs_lock = threading.Lock()


def update_job(job_id, **kwargs):
    """Thread-safe update for a download job's state."""
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(kwargs)


def get_local_ip():
    """Return the machine's LAN IPv4 address for mobile access."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def print_mobile_qr(port):
    """Print the LAN URL and an ASCII QR code to the terminal."""
    ip = get_local_ip()
    url = f"http://{ip}:{port}"
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    print("\n" + "=" * 45)
    print("Scan QR code ini dari HP (pastikan 1 Wi-Fi/jaringan):")
    print(f"URL: {url}\n")
    qr.print_ascii(invert=True)
    print("=" * 45 + "\n", flush=True)


def _get_cli_port(default=5000):
    """Extract port from Flask CLI flags or environment."""
    for i, arg in enumerate(sys.argv):
        if arg.startswith("--port="):
            return int(arg.split("=", 1)[1])
        if arg in ("--port", "-p") and i + 1 < len(sys.argv):
            return int(sys.argv[i + 1])
    return int(os.environ.get("FLASK_RUN_PORT") or os.environ.get("PORT") or default)


def sanitize_filename(name):
    """Remove characters that are unsafe for filenames."""
    return re.sub(r'[\\/*?:"<>|]', "_", name).strip() or "video"


@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404


@app.route('/robots.txt')
def robots_txt():
    """Serve robots.txt for search engine crawlers."""
    sitemap_url = request.url_root.rstrip('/') + '/sitemap.xml'
    content = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /api/\n\n"
        f"Sitemap: {sitemap_url}\n"
    )
    return Response(content, mimetype='text/plain')


@app.route('/sitemap.xml')
def sitemap_xml():
    """Serve dynamic XML sitemap for Google Search Console."""
    base_url = request.url_root.rstrip('/') + '/'
    lastmod = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        '  <url>\n'
        f'    <loc>{base_url}</loc>\n'
        f'    <lastmod>{lastmod}</lastmod>\n'
        '    <changefreq>weekly</changefreq>\n'
        '    <priority>1.0</priority>\n'
        '  </url>\n'
        '</urlset>\n'
    )
    return Response(xml, mimetype='application/xml')


def extract_video_qualities(formats):
    """Return available video qualities (144p-1080p) with estimated size in MB."""
    audio_sizes = [
        f.get("filesize") or f.get("filesize_approx") or 0
        for f in formats
        if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")
    ]
    best_audio_size = max(audio_sizes, default=0)

    by_height = {}
    for f in formats:
        height = f.get("height")
        vcodec = f.get("vcodec")
        if not height or not vcodec or vcodec == "none":
            continue
        if height < 144 or height > 1080:
            continue

        size = f.get("filesize") or f.get("filesize_approx") or 0
        if f.get("acodec") in (None, "none") and size:
            size += best_audio_size

        is_mp4 = f.get("ext") == "mp4"
        prev = by_height.get(height)
        if prev is None or (is_mp4 and not prev["is_mp4"]) or (is_mp4 == prev["is_mp4"] and size > 0 and prev["size"] == 0):
            by_height[height] = {"height": height, "size": size, "is_mp4": is_mp4}

    qualities = []
    for h in sorted(by_height.keys(), reverse=True):
        size_bytes = by_height[h]["size"]
        size_mb = round(size_bytes / (1024 * 1024), 1) if size_bytes else None
        label = f"{h}p (~{size_mb} MB)" if size_mb else f"{h}p"
        qualities.append({"height": h, "size_mb": size_mb, "label": label})
    return qualities


@app.route('/api/yt/info')
def yt_info():
    """Rest api for youtube"""
    url = request.args.get('url')
    print(url)
    if not url:
        return jsonify({'status': "error", "error": "missing_url"})
    try:
        with yt_dlp.YoutubeDL({'quiet': True, 'no_warnings': True}) as ydl:
            info = ydl.extract_info(url, download=False)
        return jsonify({
            'status': "ok",
            "title": info.get("title"),
            "views": info.get("view_count"),
            "author": info.get("uploader") or info.get("channel"),
            "length": info.get("duration"),
            "description": info.get("description"),
            "thumbnail": info.get("thumbnail"),
            "publish_date": info.get("upload_date"),
            "url": info.get("webpage_url"),
            "raiting": None,
            "qualities": extract_video_qualities(info.get("formats", []))
        })
    except Exception as e:
        return jsonify({'status': "error", "error": str(e)})


@app.route('/api/yt/download')
def youtube_download():
    """Download the file"""
    name = os.path.basename(request.args.get('name', ''))
    if not name or not os.path.exists(name):
        return jsonify({"status": "error", "error": "file_not_found"}), 404
    response = send_file(os.path.abspath(name), as_attachment=True)
    os.remove(name)

    return response


def get_ffmpeg_location():
    """Return directory containing ffmpeg if found in PATH or ~/bin."""
    found = shutil.which("ffmpeg")
    if found:
        return os.path.dirname(found)
    home_bin = os.path.expanduser("~/bin")
    if os.path.isfile(os.path.join(home_bin, "ffmpeg")):
        return home_bin
    return None


def _run_download_job(job_id, url, filetype, quality=360):
    """Background worker that downloads and converts the video while updating progress."""
    def progress_hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            downloaded = d.get("downloaded_bytes", 0)
            if total:
                pct = min(95, round(downloaded / total * 95, 1))
                update_job(job_id, progress=pct, message=f"Downloading... {int(pct)}%")
            else:
                update_job(job_id, message="Downloading...")
        elif d.get("status") == "finished":
            update_job(job_id, progress=95, message="Processing...")

    def postprocessor_hook(d):
        if d.get("status") == "started":
            update_job(job_id, progress=97, message="Converting...")

    try:
        update_job(job_id, progress=2, message="Fetching video info...")
        with yt_dlp.YoutubeDL({'quiet': True, 'no_warnings': True}) as ydl:
            info = ydl.extract_info(url, download=False)
        name = sanitize_filename(info.get("title", "video"))

        ffmpeg_loc = get_ffmpeg_location()

        if filetype == "mp3":
            ydl_opts = {
                'format': 'bestaudio/best',
                'outtmpl': f"{name}.%(ext)s",
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '192',
                }],
                'progress_hooks': [progress_hook],
                'postprocessor_hooks': [postprocessor_hook],
                'quiet': True,
                'no_warnings': True,
            }
        else:
            filetype = "mp4"
            max_h = max(144, min(1080, int(quality or 360)))
            fmt = (
                f'bestvideo[height<={max_h}][ext=mp4]+bestaudio[ext=m4a]/'
                f'best[height<={max_h}][ext=mp4]/best[height<={max_h}]'
                if ffmpeg_loc
                else f'best[height<={max_h}][ext=mp4]/best[height<={max_h}]'
            )
            ydl_opts = {
                'format': fmt,
                'outtmpl': f"{name}.%(ext)s",
                'progress_hooks': [progress_hook],
                'postprocessor_hooks': [postprocessor_hook],
                'quiet': True,
                'no_warnings': True,
            }
            if ffmpeg_loc:
                ydl_opts['merge_output_format'] = 'mp4'

        if ffmpeg_loc:
            ydl_opts['ffmpeg_location'] = ffmpeg_loc

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        update_job(
            job_id,
            status="done",
            progress=100,
            name=f"{name}.{filetype}",
            message="Files processed successfully."
        )

    except yt_dlp.utils.DownloadError as e:
        err_msg = str(e)
        print(err_msg)
        if "is not a valid URL" in err_msg or "Unsupported URL" in err_msg:
            update_job(job_id, status="error", error="invalid_url")
        else:
            update_job(job_id, status="error", error=err_msg)

    except Exception as e:
        print(str(e))
        update_job(job_id, status="error", error=str(e))


@app.route('/api/yt/process')
def youtube_process():
    """Start background download/conversion job."""
    url = request.args.get("url")
    filetype = request.args.get("format") or "mp4"
    raw_quality = request.args.get("quality", "360")
    try:
        quality = max(144, min(1080, int(raw_quality)))
    except ValueError:
        quality = 360
    print(url)
    print(filetype, quality)
    if not url:
        return jsonify({"status": "error", "error": "invalid_url"})

    job_id = uuid.uuid4().hex
    with jobs_lock:
        jobs[job_id] = {
            "status": "processing",
            "progress": 0,
            "message": "Starting...",
            "name": None,
            "error": None,
        }

    thread = threading.Thread(target=_run_download_job, args=(job_id, url, filetype, quality), daemon=True)
    thread.start()

    return jsonify({"status": "ok", "job_id": job_id})


@app.route('/api/yt/progress/<job_id>')
def youtube_progress(job_id):
    """Return current progress for a download job."""
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return jsonify({"status": "error", "error": "job_not_found"}), 404
        return jsonify(dict(job))



@app.route('/')
def index():
    return render_template("youtube.html")



if os.environ.get("FLASK_RUN_FROM_CLI") == "true":
    _is_debug = "--debug" in sys.argv or os.environ.get("FLASK_DEBUG") == "1"
    if not _is_debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        print_mobile_qr(_get_cli_port())


if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    debug = True
    if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        print_mobile_qr(port)
    # run the app
    app.run(host='0.0.0.0', port=port, debug=debug)
